"""Testes unitários dos contratos imutáveis em ai_core.contracts."""

import pytest
from pydantic import ValidationError

from ai_core.contracts import (
    AuditEvent,
    AuditOutcome,
    Environment,
    ExecutionContext,
    LLMMode,
    QuotaBudget,
    QuotaCheckRequest,
    QuotaResource,
    QuotaScope,
    QuotaWindow,
    generate_trace_id,
)


def test_execution_context_is_immutable_and_validates_fields() -> None:
    trace_id = generate_trace_id()
    ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-001",
        trace_id=trace_id,
        environment=Environment.TEST,
        llm_mode=LLMMode.MOCK,
        actor_id="svc-worker",
    )
    assert ctx.app_id == "financial_ai_lab"
    assert ctx.tenant_id == "tenant-001"
    assert ctx.trace_id == trace_id
    assert ctx.llm_mode == LLMMode.MOCK

    with pytest.raises(ValidationError):
        ctx.tenant_id = "other"  # type: ignore[misc]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"app_id": "", "tenant_id": "t1", "trace_id": "trc-1234"},
        {"app_id": "   ", "tenant_id": "t1", "trace_id": "trc-1234"},
        {"app_id": "FinancialLab", "tenant_id": "t1", "trace_id": "trc-1234"},
        {"app_id": "financial_ai_lab", "tenant_id": "", "trace_id": "trc-1234"},
        {"app_id": "financial_ai_lab", "tenant_id": "t1", "trace_id": "abc"},
        {
            "app_id": "financial_ai_lab",
            "tenant_id": "t1",
            "trace_id": "trc-1234",
            "actor_id": "user\nforged",
        },
        {
            "app_id": "financial_ai_lab",
            "tenant_id": "t1",
            "trace_id": "trc-1234",
            "actor_id": "   ",
        },
    ],
)
def test_execution_context_rejects_invalid_or_control_char_inputs(kwargs: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        ExecutionContext(**kwargs)


def test_execution_context_forbids_extra_fields() -> None:
    with pytest.raises(ValidationError):
        ExecutionContext(
            app_id="financial_ai_lab",
            tenant_id="tenant-a",
            trace_id="trc-12345",
            unexpected="boom",  # type: ignore[call-arg]
        )


def test_quota_contracts_key_and_constraints() -> None:
    scope = QuotaScope(
        app_id="healthcare_ai_lab",
        tenant_id="clinic_alpha",
        resource=QuotaResource.LLM_TOKENS,
        window=QuotaWindow.MINUTE,
    )
    assert scope.key == "healthcare_ai_lab:clinic_alpha:llm_tokens:minute"

    budget = QuotaBudget(scope=scope, limit=1000)
    assert budget.limit == 1000

    with pytest.raises(ValidationError):
        QuotaBudget(scope=scope, limit=-1)

    with pytest.raises(ValidationError):
        QuotaCheckRequest(resource=QuotaResource.LLM_TOKENS, units=0, operation="summarize")


def test_audit_event_contract() -> None:
    event = AuditEvent(
        event_type="quota_check",
        app_id="financial_ai_lab",
        tenant_id="tenant-a",
        trace_id="trc-0001",
        component="governance_engine.quota",
        outcome=AuditOutcome.ALLOWED,
        reason="Within budget",
    )
    assert event.outcome == AuditOutcome.ALLOWED
    assert event.metadata == {}
