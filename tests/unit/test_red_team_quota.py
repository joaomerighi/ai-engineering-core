"""Testes Red-Team do QuotaGuard fail-closed (RT-QUOTA)."""

import io
import json
from datetime import UTC, datetime, timedelta

import pytest

from ai_core.contracts import (
    AuditEvent,
    AuditOutcome,
    ExecutionContext,
    GovernanceErrorCode,
    LLMMode,
    MissingExecutionContextError,
    QuotaBudget,
    QuotaCheckRequest,
    QuotaExceededError,
    QuotaResource,
    QuotaScope,
    QuotaWindow,
)
from ai_core.governance_engine import (
    InMemoryQuotaStore,
    QuotaGuard,
    execution_context_scope,
    get_logger,
)


class _BrokenQuotaStore:
    def get_usage(self, scope: QuotaScope, bucket_key: str) -> int:
        raise ConnectionError("Firestore Spark indisponível")

    def increment_usage(self, scope: QuotaScope, bucket_key: str, units: int) -> int:
        raise ConnectionError("Firestore Spark indisponível")


class _CorruptedQuotaStore:
    def get_usage(self, scope: QuotaScope, bucket_key: str) -> int:
        return -5

    def increment_usage(self, scope: QuotaScope, bucket_key: str, units: int) -> int:
        return -5


def test_rt_quota_enforces_exact_cap_and_marks_mock_simulated() -> None:
    stream = io.StringIO()
    logger = get_logger("governance_engine.quota", stream=stream)
    audit_sink: list[AuditEvent] = []
    ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-a",
        trace_id="trc-quota-01",
        llm_mode=LLMMode.MOCK,
    )
    scope = QuotaScope(
        app_id="financial_ai_lab",
        tenant_id="tenant-a",
        resource=QuotaResource.LLM_TOKENS,
        window=QuotaWindow.DAY,
    )
    guard = QuotaGuard(
        [QuotaBudget(scope=scope, limit=100)],
        logger=logger,
        audit_sink=audit_sink,
    )

    with execution_context_scope(ctx):
        ok_res = guard.check_and_consume(
            QuotaCheckRequest(
                resource=QuotaResource.LLM_TOKENS,
                units=60,
                window=QuotaWindow.DAY,
                operation="extract_invoice",
            )
        )
        assert ok_res.allowed is True
        assert ok_res.simulated is True
        assert ok_res.remaining == 40

        ok_edge = guard.check_and_consume(
            QuotaCheckRequest(
                resource=QuotaResource.LLM_TOKENS,
                units=40,
                window=QuotaWindow.DAY,
                operation="extract_invoice_2",
            )
        )
        assert ok_edge.allowed is True
        assert ok_edge.remaining == 0

        with pytest.raises(QuotaExceededError) as exc_info:
            guard.check_and_consume(
                QuotaCheckRequest(
                    resource=QuotaResource.LLM_TOKENS,
                    units=1,
                    window=QuotaWindow.DAY,
                    operation="extract_invoice_overflow",
                )
            )
        assert exc_info.value.code == GovernanceErrorCode.QUOTA_EXCEEDED

        denied_res = guard.check_and_consume(
            QuotaCheckRequest(
                resource=QuotaResource.LLM_TOKENS,
                units=1,
                window=QuotaWindow.DAY,
                operation="extract_invoice_overflow_no_raise",
            ),
            raise_on_deny=False,
        )
        assert denied_res.allowed is False
        assert denied_res.error_code == GovernanceErrorCode.QUOTA_EXCEEDED
        assert denied_res.remaining == 0

    assert [e.outcome for e in audit_sink] == [
        AuditOutcome.ALLOWED,
        AuditOutcome.ALLOWED,
        AuditOutcome.DENIED,
        AuditOutcome.DENIED,
    ]
    log_lines = stream.getvalue().splitlines()
    assert len(log_lines) == 4
    assert json.loads(log_lines[-1])["outcome"] == "denied"


def test_rt_quota_fail_closed_on_missing_budget_context_and_store_failures() -> None:
    ctx = ExecutionContext(
        app_id="healthcare_ai_lab",
        tenant_id="clinic-01",
        trace_id="trc-fail-closed-01",
    )
    req = QuotaCheckRequest(
        resource=QuotaResource.LLM_REQUESTS,
        units=1,
        window=QuotaWindow.MINUTE,
        operation="triage",
    )

    guard_no_budget = QuotaGuard([])
    with pytest.raises(MissingExecutionContextError):
        guard_no_budget.check_and_consume(req)

    with execution_context_scope(ctx):
        with pytest.raises(QuotaExceededError) as missing_exc:
            guard_no_budget.check_and_consume(req)
        assert missing_exc.value.code == GovernanceErrorCode.QUOTA_BUDGET_NOT_CONFIGURED

    scope = QuotaScope(
        app_id="healthcare_ai_lab",
        tenant_id="clinic-01",
        resource=QuotaResource.LLM_REQUESTS,
        window=QuotaWindow.MINUTE,
    )
    broken_guard = QuotaGuard([QuotaBudget(scope=scope, limit=10)], store=_BrokenQuotaStore())
    with execution_context_scope(ctx):
        with pytest.raises(QuotaExceededError) as broken_exc:
            broken_guard.check_and_consume(req)
        assert broken_exc.value.code == GovernanceErrorCode.QUOTA_STORE_UNAVAILABLE

    corrupted_guard = QuotaGuard([QuotaBudget(scope=scope, limit=10)], store=_CorruptedQuotaStore())
    with execution_context_scope(ctx):
        denied = corrupted_guard.check_and_consume(req, raise_on_deny=False)
        assert denied.allowed is False
        assert denied.error_code == GovernanceErrorCode.QUOTA_STORE_UNAVAILABLE


def test_rt_quota_window_rollover_with_deterministic_clock() -> None:
    now = datetime(2026, 11, 28, 12, 0, 0, tzinfo=UTC)
    clock_state = {"now": now}

    ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-clock",
        trace_id="trc-clock-01",
    )
    scope = QuotaScope(
        app_id="financial_ai_lab",
        tenant_id="tenant-clock",
        resource=QuotaResource.LLM_REQUESTS,
        window=QuotaWindow.MINUTE,
    )
    guard = QuotaGuard(
        [QuotaBudget(scope=scope, limit=1)],
        store=InMemoryQuotaStore(),
        clock=lambda: clock_state["now"],
    )
    req = QuotaCheckRequest(
        resource=QuotaResource.LLM_REQUESTS,
        units=1,
        window=QuotaWindow.MINUTE,
        operation="ping",
    )

    with execution_context_scope(ctx):
        assert guard.check_and_consume(req).allowed is True
        assert guard.get_remaining(QuotaResource.LLM_REQUESTS, QuotaWindow.MINUTE) == 0

        clock_state["now"] = now + timedelta(minutes=1)
        assert guard.get_remaining(QuotaResource.LLM_REQUESTS, QuotaWindow.MINUTE) == 1
        assert guard.check_and_consume(req).allowed is True
