"""Guarda determinística e fail-closed de cotas gratuitas (ADR-004)."""

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from threading import RLock
from typing import Any, Protocol

from ai_core.contracts.audit import AuditEvent, AuditOutcome
from ai_core.contracts.context import ExecutionContext, LLMMode
from ai_core.contracts.errors import GovernanceErrorCode, QuotaExceededError
from ai_core.contracts.quota import (
    QuotaBudget,
    QuotaCheckRequest,
    QuotaCheckResult,
    QuotaResource,
    QuotaScope,
    QuotaWindow,
)
from ai_core.governance_engine.context import get_execution_context
from ai_core.governance_engine.logging import emit_audit_event


class QuotaStore(Protocol):
    """Interface abstrata de persistência para contadores de cota por janela."""

    def get_usage(self, scope: QuotaScope, bucket_key: str) -> int:
        """Retorna o consumo acumulado na janela atual."""

    def increment_usage(self, scope: QuotaScope, bucket_key: str, units: int) -> int:
        """Incrementa o consumo de forma atômica e retorna o novo total."""


class InMemoryQuotaStore:
    """Armazenamento thread-safe em memória para contadores de cota (dev, testes e MOCK)."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._counters: dict[tuple[str, str], int] = {}

    def get_usage(self, scope: QuotaScope, bucket_key: str) -> int:
        with self._lock:
            return self._counters.get((scope.key, bucket_key), 0)

    def increment_usage(self, scope: QuotaScope, bucket_key: str, units: int) -> int:
        if units < 0:
            raise ValueError("units não pode ser negativo.")
        with self._lock:
            key = (scope.key, bucket_key)
            updated = self._counters.get(key, 0) + units
            self._counters[key] = updated
            return updated

    def reset(self) -> None:
        """Limpa todos os contadores em memória."""
        with self._lock:
            self._counters.clear()


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _format_bucket_key(window: QuotaWindow, now: datetime) -> str:
    utc_now = now.astimezone(UTC)
    if window == QuotaWindow.MINUTE:
        return utc_now.strftime("%Y-%m-%dT%H:%M")
    return utc_now.strftime("%Y-%m-%d")


class QuotaGuard:
    """Enforcer fail-closed de tetos FinOps por (app_id, tenant_id, resource, window)."""

    def __init__(
        self,
        budgets: Sequence[QuotaBudget],
        *,
        store: QuotaStore | None = None,
        clock: Callable[[], datetime] | None = None,
        logger: Any | None = None,
        audit_sink: list[AuditEvent] | None = None,
    ) -> None:
        self._lock = RLock()
        self._budgets: dict[str, QuotaBudget] = {budget.scope.key: budget for budget in budgets}
        self._store: QuotaStore = store if store is not None else InMemoryQuotaStore()
        self._clock: Callable[[], datetime] = clock if clock is not None else _utc_now
        self._logger = logger
        self._audit_sink = audit_sink

    def _record_audit(
        self,
        *,
        ctx: ExecutionContext,
        outcome: AuditOutcome,
        reason: str,
        metadata: dict[str, Any],
    ) -> None:
        event = AuditEvent(
            event_type="quota_check",
            app_id=ctx.app_id,
            tenant_id=ctx.tenant_id,
            trace_id=ctx.trace_id,
            component="governance_engine.quota",
            outcome=outcome,
            reason=reason,
            metadata=metadata,
            timestamp=self._clock().astimezone(UTC),
        )
        if self._audit_sink is not None:
            self._audit_sink.append(event)
        if self._logger is not None:
            emit_audit_event(self._logger, event)

    def check_and_consume(
        self,
        request: QuotaCheckRequest,
        *,
        context: ExecutionContext | None = None,
        raise_on_deny: bool = True,
    ) -> QuotaCheckResult:
        """Verifica saldo e consome cota atomicamente. Opera estritamente em modo fail-closed."""
        ctx = context if context is not None else get_execution_context()
        scope = QuotaScope(
            app_id=ctx.app_id,
            tenant_id=ctx.tenant_id,
            resource=request.resource,
            window=request.window,
        )
        is_llm_resource = request.resource in (
            QuotaResource.LLM_REQUESTS,
            QuotaResource.LLM_TOKENS,
        )
        simulated = is_llm_resource and ctx.llm_mode == LLMMode.MOCK
        now = self._clock().astimezone(UTC)
        bucket_key = _format_bucket_key(request.window, now)

        with self._lock:
            budget = self._budgets.get(scope.key)
            if budget is None:
                reason = f"Orçamento não configurado para escopo '{scope.key}' (fail-closed)."
                result = QuotaCheckResult(
                    allowed=False,
                    scope=scope,
                    units_requested=request.units,
                    units_consumed=0,
                    limit=0,
                    remaining=0,
                    llm_mode=ctx.llm_mode,
                    simulated=simulated,
                    reason=reason,
                    error_code=GovernanceErrorCode.QUOTA_BUDGET_NOT_CONFIGURED,
                    checked_at=now,
                )
                self._record_audit(
                    ctx=ctx,
                    outcome=AuditOutcome.DENIED,
                    reason=reason,
                    metadata={"scope": scope.key, "operation": request.operation},
                )
                if raise_on_deny:
                    raise QuotaExceededError(
                        reason,
                        code=GovernanceErrorCode.QUOTA_BUDGET_NOT_CONFIGURED,
                        details={"scope": scope.key, "trace_id": ctx.trace_id},
                    )
                return result

            try:
                current_usage = self._store.get_usage(scope, bucket_key)
                if not isinstance(current_usage, int) or current_usage < 0:
                    raise ValueError(f"Valor inválido retornado pelo QuotaStore: {current_usage!r}")
            except Exception as exc:
                reason = f"QuotaStore indisponível para '{scope.key}' (fail-closed): {exc}"
                result = QuotaCheckResult(
                    allowed=False,
                    scope=scope,
                    units_requested=request.units,
                    units_consumed=0,
                    limit=budget.limit,
                    remaining=0,
                    llm_mode=ctx.llm_mode,
                    simulated=simulated,
                    reason=reason[:256],
                    error_code=GovernanceErrorCode.QUOTA_STORE_UNAVAILABLE,
                    checked_at=now,
                )
                self._record_audit(
                    ctx=ctx,
                    outcome=AuditOutcome.ERROR,
                    reason=reason[:512],
                    metadata={"scope": scope.key, "operation": request.operation},
                )
                if raise_on_deny:
                    raise QuotaExceededError(
                        reason,
                        code=GovernanceErrorCode.QUOTA_STORE_UNAVAILABLE,
                        details={"scope": scope.key, "trace_id": ctx.trace_id},
                    ) from exc
                return result

            projected = current_usage + request.units
            if projected > budget.limit:
                remaining_now = max(0, budget.limit - current_usage)
                reason = (
                    f"Cota excedida para '{scope.key}': uso={current_usage}, "
                    f"solicitado={request.units}, teto={budget.limit}."
                )
                result = QuotaCheckResult(
                    allowed=False,
                    scope=scope,
                    units_requested=request.units,
                    units_consumed=current_usage,
                    limit=budget.limit,
                    remaining=remaining_now,
                    llm_mode=ctx.llm_mode,
                    simulated=simulated,
                    reason=reason,
                    error_code=GovernanceErrorCode.QUOTA_EXCEEDED,
                    checked_at=now,
                )
                self._record_audit(
                    ctx=ctx,
                    outcome=AuditOutcome.DENIED,
                    reason=reason,
                    metadata={
                        "scope": scope.key,
                        "operation": request.operation,
                        "units_requested": request.units,
                        "units_consumed": current_usage,
                        "limit": budget.limit,
                    },
                )
                if raise_on_deny:
                    raise QuotaExceededError(
                        reason,
                        code=GovernanceErrorCode.QUOTA_EXCEEDED,
                        details={
                            "scope": scope.key,
                            "units_requested": request.units,
                            "units_consumed": current_usage,
                            "limit": budget.limit,
                            "trace_id": ctx.trace_id,
                        },
                    )
                return result

            try:
                updated_usage = self._store.increment_usage(scope, bucket_key, request.units)
            except Exception as exc:
                reason = f"Falha ao persistir consumo no QuotaStore (fail-closed): {exc}"
                result = QuotaCheckResult(
                    allowed=False,
                    scope=scope,
                    units_requested=request.units,
                    units_consumed=current_usage,
                    limit=budget.limit,
                    remaining=max(0, budget.limit - current_usage),
                    llm_mode=ctx.llm_mode,
                    simulated=simulated,
                    reason=reason[:256],
                    error_code=GovernanceErrorCode.QUOTA_STORE_UNAVAILABLE,
                    checked_at=now,
                )
                self._record_audit(
                    ctx=ctx,
                    outcome=AuditOutcome.ERROR,
                    reason=reason[:512],
                    metadata={"scope": scope.key, "operation": request.operation},
                )
                if raise_on_deny:
                    raise QuotaExceededError(
                        reason,
                        code=GovernanceErrorCode.QUOTA_STORE_UNAVAILABLE,
                        details={"scope": scope.key, "trace_id": ctx.trace_id},
                    ) from exc
                return result

            remaining = max(0, budget.limit - updated_usage)
            reason = (
                f"Cota autorizada para '{scope.key}' "
                f"(simulated={simulated}, remaining={remaining})."
            )
            result = QuotaCheckResult(
                allowed=True,
                scope=scope,
                units_requested=request.units,
                units_consumed=updated_usage,
                limit=budget.limit,
                remaining=remaining,
                llm_mode=ctx.llm_mode,
                simulated=simulated,
                reason=reason,
                error_code=None,
                checked_at=now,
            )
            self._record_audit(
                ctx=ctx,
                outcome=AuditOutcome.ALLOWED,
                reason=reason,
                metadata={
                    "scope": scope.key,
                    "operation": request.operation,
                    "units_requested": request.units,
                    "units_consumed": updated_usage,
                    "remaining": remaining,
                    "simulated": simulated,
                },
            )
            return result

    def get_remaining(
        self,
        resource: QuotaResource,
        window: QuotaWindow = QuotaWindow.DAY,
        *,
        context: ExecutionContext | None = None,
    ) -> int:
        """Consulta o saldo restante no escopo atual (retorna 0 se ausente ou indisponível)."""
        ctx = context if context is not None else get_execution_context()
        scope = QuotaScope(
            app_id=ctx.app_id,
            tenant_id=ctx.tenant_id,
            resource=resource,
            window=window,
        )
        budget = self._budgets.get(scope.key)
        if budget is None:
            return 0
        bucket_key = _format_bucket_key(window, self._clock().astimezone(UTC))
        try:
            current = self._store.get_usage(scope, bucket_key)
        except Exception:
            return 0
        if not isinstance(current, int) or current < 0:
            return 0
        return max(0, budget.limit - current)


__all__ = [
    "InMemoryQuotaStore",
    "QuotaGuard",
    "QuotaStore",
]
