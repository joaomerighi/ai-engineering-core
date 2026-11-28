"""Testes de integração Red-Team de isolamento multi-app e multi-tenant (RT-TENANT)."""

import asyncio
import io
import json

import pytest

from ai_core.contracts import (
    AuditEvent,
    ExecutionContext,
    QuotaBudget,
    QuotaCheckRequest,
    QuotaExceededError,
    QuotaResource,
    QuotaScope,
    QuotaWindow,
    TenantIsolationError,
)
from ai_core.governance_engine import (
    QuotaGuard,
    assert_tenant_scope,
    execution_context_scope,
    get_execution_context,
    get_logger,
)


def test_rt_tenant_quota_exhaustion_is_strictly_isolated() -> None:
    ctx_fin_a = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-a",
        trace_id="trc-fin-a",
    )
    ctx_fin_b = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-b",
        trace_id="trc-fin-b",
    )
    ctx_health_a = ExecutionContext(
        app_id="healthcare_ai_lab",
        tenant_id="tenant-a",
        trace_id="trc-health-a",
    )

    guard = QuotaGuard(
        [
            QuotaBudget(
                scope=QuotaScope(
                    app_id="financial_ai_lab",
                    tenant_id="tenant-a",
                    resource=QuotaResource.LLM_REQUESTS,
                    window=QuotaWindow.DAY,
                ),
                limit=1,
            ),
            QuotaBudget(
                scope=QuotaScope(
                    app_id="financial_ai_lab",
                    tenant_id="tenant-b",
                    resource=QuotaResource.LLM_REQUESTS,
                    window=QuotaWindow.DAY,
                ),
                limit=2,
            ),
            QuotaBudget(
                scope=QuotaScope(
                    app_id="healthcare_ai_lab",
                    tenant_id="tenant-a",
                    resource=QuotaResource.LLM_REQUESTS,
                    window=QuotaWindow.DAY,
                ),
                limit=2,
            ),
        ]
    )
    req = QuotaCheckRequest(
        resource=QuotaResource.LLM_REQUESTS,
        units=1,
        window=QuotaWindow.DAY,
        operation="run_flow",
    )

    with execution_context_scope(ctx_fin_a):
        assert guard.check_and_consume(req).allowed is True
        with pytest.raises(QuotaExceededError):
            guard.check_and_consume(req)

    # Esgotar tenant-a no financial_ai_lab não afeta tenant-b nem healthcare_ai_lab/tenant-a.
    with execution_context_scope(ctx_fin_b):
        res_b = guard.check_and_consume(req)
        assert res_b.allowed is True
        assert res_b.remaining == 1

    with execution_context_scope(ctx_health_a):
        res_h = guard.check_and_consume(req)
        assert res_h.allowed is True
        assert res_h.remaining == 1


def test_rt_tenant_async_concurrency_zero_context_bleeding() -> None:
    stream = io.StringIO()
    logger = get_logger("governance_engine.integration", stream=stream)
    audit_sink: list[AuditEvent] = []

    contexts = [
        ExecutionContext(
            app_id="financial_ai_lab",
            tenant_id="tenant-a",
            trace_id="trc-async-fin-a",
        ),
        ExecutionContext(
            app_id="financial_ai_lab",
            tenant_id="tenant-b",
            trace_id="trc-async-fin-b",
        ),
        ExecutionContext(
            app_id="healthcare_ai_lab",
            tenant_id="clinic-x",
            trace_id="trc-async-hlth-x",
        ),
    ]
    guard = QuotaGuard(
        [
            QuotaBudget(
                scope=QuotaScope(
                    app_id=c.app_id,
                    tenant_id=c.tenant_id,
                    resource=QuotaResource.DATASTORE_OPS,
                    window=QuotaWindow.DAY,
                ),
                limit=5,
            )
            for c in contexts
        ],
        logger=logger,
        audit_sink=audit_sink,
    )

    async def worker(ctx: ExecutionContext) -> tuple[str, str, str]:
        with execution_context_scope(ctx):
            await asyncio.sleep(0.01)
            active = get_execution_context()
            assert_tenant_scope(ctx.app_id, ctx.tenant_id)
            with pytest.raises(TenantIsolationError):
                assert_tenant_scope(ctx.app_id, "intruder-tenant")
            guard.check_and_consume(
                QuotaCheckRequest(
                    resource=QuotaResource.DATASTORE_OPS,
                    units=1,
                    window=QuotaWindow.DAY,
                    operation="read_records",
                )
            )
            logger.info("concurrent_step_done", worker_tenant=active.tenant_id)
            return active.app_id, active.tenant_id, active.trace_id

    async def _run_all() -> list[tuple[str, str, str]]:
        return await asyncio.gather(*(worker(c) for c in contexts))

    results = asyncio.run(_run_all())
    assert results == [(c.app_id, c.tenant_id, c.trace_id) for c in contexts]

    parsed_logs = [json.loads(line) for line in stream.getvalue().splitlines()]
    step_logs = [entry for entry in parsed_logs if entry["event"] == "concurrent_step_done"]
    assert len(step_logs) == 3
    for entry in step_logs:
        assert entry["tenant_id"] == entry["worker_tenant"]
