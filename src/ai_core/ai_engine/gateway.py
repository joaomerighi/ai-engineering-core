"""Model Gateway centralizado do ai_engine (ADR-002 e ADR-004)."""

import hashlib
import json
import time
from collections.abc import Callable, Mapping
from typing import Any

from pydantic import BaseModel, ValidationError

from ai_core.ai_engine.providers import (
    GeminiFreeModelProvider,
    MockModelProvider,
    ModelProvider,
    RawModelResponse,
)
from ai_core.contracts import (
    AuditEvent,
    AuditOutcome,
    ExecutionContext,
    GovernanceErrorCode,
    LLMMode,
    ModelGatewayError,
    ModelInferenceCandidate,
    ModelInferenceRequest,
    ModelUsageMetrics,
    QuotaCheckRequest,
    QuotaResource,
    QuotaWindow,
    StructuredOutputValidationError,
)
from ai_core.governance_engine import (
    QuotaGuard,
    assert_tenant_scope,
    emit_audit_event,
    get_execution_context,
    get_logger,
)


class ModelGateway:
    """Egress único para LLMs com QuotaGuard obrigatório, retries limitados e saída tipada."""

    def __init__(
        self,
        quota_guard: QuotaGuard,
        *,
        providers: Mapping[LLMMode, ModelProvider] | None = None,
        quota_window: QuotaWindow = QuotaWindow.DAY,
        max_retries: int = 2,
        backoff_seconds: float = 0.0,
        sleep_fn: Callable[[float], None] | None = None,
        logger: Any | None = None,
        audit_sink: list[AuditEvent] | None = None,
    ) -> None:
        if max_retries < 0 or max_retries > 2:
            raise ValueError("max_retries deve estar entre 0 e 2 para proteger cotas gratuitas.")
        self._quota_guard = quota_guard
        self._providers: dict[LLMMode, ModelProvider] = (
            dict(providers)
            if providers is not None
            else {
                LLMMode.MOCK: MockModelProvider(),
                LLMMode.GEMINI_FREE: GeminiFreeModelProvider(),
            }
        )
        self._quota_window = quota_window
        self._max_retries = max_retries
        self._backoff_seconds = max(0.0, backoff_seconds)
        self._sleep_fn = sleep_fn if sleep_fn is not None else time.sleep
        self._logger = logger if logger is not None else get_logger("ai_engine.gateway")
        self._audit_sink = audit_sink

    def _record_audit(self, event: AuditEvent) -> None:
        if self._audit_sink is not None:
            self._audit_sink.append(event)
        emit_audit_event(self._logger, event)

    def _consume_attempt_quota(
        self,
        request: ModelInferenceRequest,
        ctx: ExecutionContext,
    ) -> None:
        self._quota_guard.check_and_consume(
            QuotaCheckRequest(
                resource=QuotaResource.LLM_REQUESTS,
                units=1,
                window=self._quota_window,
                operation=f"ai_gateway.{request.prompt.prompt_id}",
            ),
            context=ctx,
        )
        self._quota_guard.check_and_consume(
            QuotaCheckRequest(
                resource=QuotaResource.LLM_TOKENS,
                units=request.estimated_tokens,
                window=self._quota_window,
                operation=f"ai_gateway.{request.prompt.prompt_id}",
            ),
            context=ctx,
        )

    def invoke(
        self,
        request: ModelInferenceRequest,
        output_schema: type[BaseModel],
        *,
        context: ExecutionContext | None = None,
    ) -> ModelInferenceCandidate:
        """Invoca o provedor do modo ativo validando cota, escopo e schema Pydantic v2."""
        ctx = context if context is not None else get_execution_context()
        assert_tenant_scope(
            request.sanitized_payload.app_id,
            request.sanitized_payload.tenant_id,
            context=ctx,
        )

        provider = self._providers.get(ctx.llm_mode)
        if provider is None:
            raise ModelGatewayError(
                f"Nenhum provedor configurado para llm_mode={ctx.llm_mode.value}.",
                code=GovernanceErrorCode.MODEL_PROVIDER_UNAVAILABLE,
                transient=False,
                details={"trace_id": ctx.trace_id},
            )

        raw_response: RawModelResponse | None = None
        attempts = 0
        for attempt in range(1, self._max_retries + 2):
            attempts = attempt
            # Revalida e consome cota antes de CADA tentativa (inclusive retries).
            self._consume_attempt_quota(request, ctx)
            try:
                raw_response = provider.generate_structured(request, ctx)
                break
            except ModelGatewayError as exc:
                should_retry = exc.transient and attempt <= self._max_retries
                if not should_retry:
                    self._record_audit(
                        AuditEvent(
                            event_type="ai_gateway_invoke",
                            app_id=ctx.app_id,
                            tenant_id=ctx.tenant_id,
                            trace_id=ctx.trace_id,
                            component="ai_engine.gateway",
                            outcome=AuditOutcome.ERROR,
                            reason=exc.message[:512],
                            metadata={
                                "prompt_id": request.prompt.prompt_id,
                                "prompt_version": request.prompt.prompt_version,
                                "llm_mode": ctx.llm_mode.value,
                                "attempts": attempts,
                                "error_code": exc.code.value,
                            },
                        )
                    )
                    raise
                if self._backoff_seconds > 0.0:
                    self._sleep_fn(self._backoff_seconds * attempt)

        assert raw_response is not None  # pragma: no cover - garantido pelo loop acima

        try:
            parsed_json = json.loads(raw_response.raw_text)
            validated = output_schema.model_validate(parsed_json)
        except (json.JSONDecodeError, ValidationError, TypeError) as exc:
            err = StructuredOutputValidationError(
                f"Saída do modelo falhou na validação Pydantic ({output_schema.__name__}): {exc}",
                details={
                    "trace_id": ctx.trace_id,
                    "prompt_id": request.prompt.prompt_id,
                    "schema": output_schema.__name__,
                },
            )
            self._record_audit(
                AuditEvent(
                    event_type="ai_gateway_invoke",
                    app_id=ctx.app_id,
                    tenant_id=ctx.tenant_id,
                    trace_id=ctx.trace_id,
                    component="ai_engine.gateway",
                    outcome=AuditOutcome.ERROR,
                    reason=err.message[:512],
                    metadata={
                        "prompt_id": request.prompt.prompt_id,
                        "prompt_version": request.prompt.prompt_version,
                        "schema": output_schema.__name__,
                        "attempts": attempts,
                    },
                )
            )
            raise err from exc

        validated_dict = validated.model_dump(mode="json")
        confidence_raw = validated_dict.get("confidence", raw_response.confidence)
        confidence = 1.0 if confidence_raw is None else float(confidence_raw)
        if confidence < 0.0 or confidence > 1.0:
            raise StructuredOutputValidationError(
                f"Confidence fora do intervalo [0.0, 1.0]: {confidence}",
                details={"trace_id": ctx.trace_id},
            )

        raw_sha256 = hashlib.sha256(raw_response.raw_text.encode("utf-8")).hexdigest()
        simulated = ctx.llm_mode == LLMMode.MOCK
        usage = ModelUsageMetrics(
            provider=raw_response.provider,
            model_name=raw_response.model_name,
            tokens_in=raw_response.tokens_in,
            tokens_out=raw_response.tokens_out,
            latency_ms=raw_response.latency_ms,
            simulated=simulated,
            attempts=attempts,
        )
        candidate = ModelInferenceCandidate(
            app_id=ctx.app_id,
            tenant_id=ctx.tenant_id,
            trace_id=ctx.trace_id,
            parsed_output=validated_dict,
            confidence=confidence,
            prompt_id=request.prompt.prompt_id,
            prompt_version=request.prompt.prompt_version,
            usage=usage,
            raw_response_sha256=raw_sha256,
        )

        self._record_audit(
            AuditEvent(
                event_type="ai_gateway_invoke",
                app_id=ctx.app_id,
                tenant_id=ctx.tenant_id,
                trace_id=ctx.trace_id,
                component="ai_engine.gateway",
                outcome=AuditOutcome.ALLOWED,
                reason=(
                    f"Inferência estruturada concluída via {usage.provider} "
                    f"(simulated={simulated}, attempts={attempts})."
                ),
                metadata={
                    "prompt_id": request.prompt.prompt_id,
                    "prompt_version": request.prompt.prompt_version,
                    "provider": usage.provider,
                    "model_name": usage.model_name,
                    "tokens_in": usage.tokens_in,
                    "tokens_out": usage.tokens_out,
                    "latency_ms": usage.latency_ms,
                    "simulated": simulated,
                    "attempts": attempts,
                },
            )
        )
        return candidate


__all__ = ["ModelGateway"]
