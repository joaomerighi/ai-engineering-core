"""Testes unitários e Red-Team (RT-AI-QUOTA e RT-AI-FAULT) do ai_engine."""

import io
import json

import pytest
from pydantic import BaseModel, Field

from ai_core.ai_engine import (
    GeminiFreeModelProvider,
    MockModelProvider,
    ModelGateway,
    RawModelResponse,
)
from ai_core.contracts import (
    AuditEvent,
    AuditOutcome,
    DataPayloadContract,
    ExecutionContext,
    GovernanceErrorCode,
    LLMMode,
    ModelGatewayError,
    ModelInferenceRequest,
    PromptSpec,
    QuotaBudget,
    QuotaExceededError,
    QuotaResource,
    QuotaScope,
    QuotaWindow,
    StructuredOutputValidationError,
    TenantIsolationError,
)
from ai_core.data_engine import DataEngine
from ai_core.governance_engine import QuotaGuard, execution_context_scope, get_logger


class _ClassificationOutput(BaseModel):
    category: str = Field(..., min_length=2)
    summary: str = Field(..., min_length=2)
    confidence: float = Field(..., ge=0.0, le=1.0)


def _make_sanitized_payload(ctx: ExecutionContext):
    with execution_context_scope(ctx):
        return DataEngine().process(
            DataPayloadContract(records=[{"category_hint": "invoice", "amount": "100.00"}])
        )


def _make_prompt(prompt_id: str = "classify.invoice") -> PromptSpec:
    return PromptSpec(
        prompt_id=prompt_id,
        prompt_version="1.0.0",
        system_instruction="Classifique deterministicamente em JSON.",
        user_template="Classifique o registro sanitizado.",
    )


def _make_guard(
    ctx: ExecutionContext,
    *,
    req_limit: int = 10,
    tok_limit: int = 5000,
) -> QuotaGuard:
    return QuotaGuard(
        [
            QuotaBudget(
                scope=QuotaScope(
                    app_id=ctx.app_id,
                    tenant_id=ctx.tenant_id,
                    resource=QuotaResource.LLM_REQUESTS,
                    window=QuotaWindow.DAY,
                ),
                limit=req_limit,
            ),
            QuotaBudget(
                scope=QuotaScope(
                    app_id=ctx.app_id,
                    tenant_id=ctx.tenant_id,
                    resource=QuotaResource.LLM_TOKENS,
                    window=QuotaWindow.DAY,
                ),
                limit=tok_limit,
            ),
        ]
    )


def test_ai_engine_mock_returns_validated_structured_candidate() -> None:
    stream = io.StringIO()
    logger = get_logger("ai_engine.test", stream=stream)
    audit_sink: list[AuditEvent] = []
    ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-a",
        trace_id="trc-ai-mock-01",
        llm_mode=LLMMode.MOCK,
    )
    sanitized = _make_sanitized_payload(ctx)
    gateway = ModelGateway(_make_guard(ctx), logger=logger, audit_sink=audit_sink)

    req = ModelInferenceRequest(
        prompt=_make_prompt(),
        sanitized_payload=sanitized,
        output_schema_name="_ClassificationOutput",
        estimated_tokens=128,
    )
    with execution_context_scope(ctx):
        candidate = gateway.invoke(req, _ClassificationOutput)

    assert candidate.usage.simulated is True
    assert candidate.usage.provider == "mock"
    assert candidate.usage.attempts == 1
    assert candidate.parsed_output["category"] == "standard"
    assert candidate.confidence == 0.95
    assert audit_sink[-1].outcome == AuditOutcome.ALLOWED
    assert json.loads(stream.getvalue().splitlines()[-1])["trace_id"] == "trc-ai-mock-01"


def test_rt_ai_quota_blocks_before_calling_provider() -> None:
    calls = {"count": 0}

    def _counting_handler(req: ModelInferenceRequest, ctx: ExecutionContext) -> RawModelResponse:
        calls["count"] += 1
        return RawModelResponse(
            raw_text='{"category":"ok","summary":"ok","confidence":0.9}',
            provider="mock",
            model_name="mock-v1",
            tokens_in=10,
            tokens_out=10,
            latency_ms=1.0,
        )

    ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-q",
        trace_id="trc-rt-ai-quota-01",
        llm_mode=LLMMode.MOCK,
    )
    sanitized = _make_sanitized_payload(ctx)
    guard = _make_guard(ctx, req_limit=1, tok_limit=100)
    gateway = ModelGateway(
        guard,
        providers={LLMMode.MOCK: MockModelProvider(default_handler=_counting_handler)},
    )
    req = ModelInferenceRequest(
        prompt=_make_prompt(),
        sanitized_payload=sanitized,
        output_schema_name="_ClassificationOutput",
        estimated_tokens=50,
    )

    with execution_context_scope(ctx):
        gateway.invoke(req, _ClassificationOutput)
        assert calls["count"] == 1

        with pytest.raises(QuotaExceededError):
            gateway.invoke(req, _ClassificationOutput)
        # Provider nunca deve ser chamado quando a cota bloqueia.
        assert calls["count"] == 1


def test_rt_ai_fault_malformed_json_and_transient_retries_with_quota_check() -> None:
    ctx = ExecutionContext(
        app_id="healthcare_ai_lab",
        tenant_id="clinic-01",
        trace_id="trc-rt-ai-fault-01",
        llm_mode=LLMMode.MOCK,
    )
    sanitized = _make_sanitized_payload(ctx)
    audit_sink: list[AuditEvent] = []

    # 1) Resposta JSON malformada -> StructuredOutputValidationError + AuditOutcome.ERROR
    bad_provider = MockModelProvider(
        default_handler=lambda _r, _c: RawModelResponse(
            raw_text="{not-valid-json",
            provider="mock",
            model_name="mock-v1",
            tokens_in=5,
            tokens_out=5,
            latency_ms=1.0,
        )
    )
    gw_bad = ModelGateway(
        _make_guard(ctx),
        providers={LLMMode.MOCK: bad_provider},
        audit_sink=audit_sink,
    )
    req = ModelInferenceRequest(
        prompt=_make_prompt(),
        sanitized_payload=sanitized,
        output_schema_name="_ClassificationOutput",
        estimated_tokens=50,
    )
    with execution_context_scope(ctx):
        with pytest.raises(StructuredOutputValidationError):
            gw_bad.invoke(req, _ClassificationOutput)
    assert audit_sink[-1].outcome == AuditOutcome.ERROR

    # 2) Falha transitória na 1ª tentativa, sucesso na 2ª tentativa -> consome 2x cota.
    state = {"attempt": 0}

    def _flaky_handler(_r: ModelInferenceRequest, _c: ExecutionContext) -> RawModelResponse:
        state["attempt"] += 1
        if state["attempt"] == 1:
            raise ModelGatewayError("HTTP 429 simulado", transient=True)
        return RawModelResponse(
            raw_text='{"category":"triage","summary":"ok","confidence":0.88}',
            provider="mock",
            model_name="mock-v1",
            tokens_in=20,
            tokens_out=15,
            latency_ms=2.0,
        )

    guard_retry = _make_guard(ctx, req_limit=3, tok_limit=300)
    gw_retry = ModelGateway(
        guard_retry,
        providers={LLMMode.MOCK: MockModelProvider(default_handler=_flaky_handler)},
        max_retries=2,
    )
    with execution_context_scope(ctx):
        res = gw_retry.invoke(req, _ClassificationOutput)
        assert res.usage.attempts == 2
        assert guard_retry.get_remaining(QuotaResource.LLM_REQUESTS) == 1
        assert guard_retry.get_remaining(QuotaResource.LLM_TOKENS) == 200


def test_rt_ai_gemini_free_fails_closed_without_key_and_works_with_stub_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-g",
        trace_id="trc-gemini-01",
        llm_mode=LLMMode.GEMINI_FREE,
    )
    sanitized = _make_sanitized_payload(ctx)
    req = ModelInferenceRequest(
        prompt=_make_prompt(),
        sanitized_payload=sanitized,
        output_schema_name="_ClassificationOutput",
        estimated_tokens=100,
    )

    gw_no_key = ModelGateway(
        _make_guard(ctx),
        providers={LLMMode.GEMINI_FREE: GeminiFreeModelProvider()},
    )
    with execution_context_scope(ctx):
        with pytest.raises(ModelGatewayError) as exc_info:
            gw_no_key.invoke(req, _ClassificationOutput)
        assert exc_info.value.code == GovernanceErrorCode.MODEL_PROVIDER_UNAVAILABLE

    def _stub_transport(url: str, headers: dict[str, str], body: dict, timeout: float) -> dict:
        assert "generateContent" in url
        assert headers["x-goog-api-key"] == "dummy-free-key"
        return {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": (
                                    '{"category":"reconciliation","summary":"ok","confidence":0.91}'
                                )
                            }
                        ]
                    }
                }
            ],
            "usageMetadata": {"promptTokenCount": 40, "candidatesTokenCount": 18},
        }

    gw_stub = ModelGateway(
        _make_guard(ctx),
        providers={
            LLMMode.GEMINI_FREE: GeminiFreeModelProvider(
                api_key="dummy-free-key",
                transport=_stub_transport,
            )
        },
    )
    with execution_context_scope(ctx):
        candidate = gw_stub.invoke(req, _ClassificationOutput)
        assert candidate.usage.provider == "gemini_free"
        assert candidate.usage.simulated is False
        assert candidate.parsed_output["category"] == "reconciliation"


def test_ai_engine_rejects_cross_tenant_sanitized_payload() -> None:
    ctx_a = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-a",
        trace_id="trc-a",
    )
    ctx_b = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-b",
        trace_id="trc-b",
    )
    sanitized_a = _make_sanitized_payload(ctx_a)
    gateway = ModelGateway(_make_guard(ctx_b))
    req = ModelInferenceRequest(
        prompt=_make_prompt(),
        sanitized_payload=sanitized_a,
        output_schema_name="_ClassificationOutput",
    )
    with execution_context_scope(ctx_b):
        with pytest.raises(TenantIsolationError):
            gateway.invoke(req, _ClassificationOutput)
