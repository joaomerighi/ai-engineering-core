"""Testes unitários e Red-Team (RT-CC-TENANT) do control_center."""

import pytest

from ai_core.contracts import (
    AuditEvent,
    AuditOutcome,
    ControlCenterError,
    ExecutionContext,
    QuotaBudget,
    QuotaResource,
    QuotaScope,
    QuotaWindow,
)
from ai_core.control_center import ControlCenterService
from ai_core.governance_engine import QuotaGuard, execution_context_scope


def test_control_center_reads_manifest_quotas_and_isolates_traces_rt_cc_tenant() -> None:
    ctx_a = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-a",
        trace_id="trc-cc-a",
    )
    ctx_b = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-b",
        trace_id="trc-cc-b",
    )
    guard = QuotaGuard(
        [
            QuotaBudget(
                scope=QuotaScope(
                    app_id="financial_ai_lab",
                    tenant_id="tenant-a",
                    resource=res,
                    window=QuotaWindow.DAY,
                ),
                limit=100,
            )
            for res in (
                QuotaResource.LLM_REQUESTS,
                QuotaResource.LLM_TOKENS,
                QuotaResource.DATASTORE_OPS,
            )
        ]
    )
    audit_store = [
        AuditEvent(
            event_type="workflow_executed",
            app_id="financial_ai_lab",
            tenant_id="tenant-a",
            trace_id="trc-secret-a-001",
            component="orchestration_engine.runner",
            outcome=AuditOutcome.ALLOWED,
            reason="Execucao do tenant A.",
        )
    ]

    cc = ControlCenterService(quota_guard=guard, audit_store=audit_store)

    with execution_context_scope(ctx_a):
        snap_a = cc.get_snapshot()
        trace_a = cc.get_trace_audit("trc-secret-a-001")

    assert snap_a.project_id == "project-0-ai-eng-core"
    assert snap_a.monthly_budget_usd == 0.0
    assert len(snap_a.components) == 11
    assert snap_a.recent_traces_count == 1
    assert len(trace_a.events) == 1

    # RT-CC-TENANT: tenant B não vê contagem de traces nem acessa trace_id do tenant A.
    with execution_context_scope(ctx_b):
        snap_b = cc.get_snapshot()
        assert snap_b.recent_traces_count == 0
        with pytest.raises(ControlCenterError):
            cc.get_trace_audit("trc-secret-a-001")
