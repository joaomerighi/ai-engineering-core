"""Testes unitários de propagação de contexto e isolamento de escopo."""

import pytest

from ai_core.contracts import (
    ExecutionContext,
    MissingExecutionContextError,
    TenantIsolationError,
)
from ai_core.governance_engine import (
    assert_tenant_scope,
    execution_context_scope,
    get_execution_context,
    get_optional_execution_context,
)


def test_get_execution_context_raises_when_unbound() -> None:
    assert get_optional_execution_context() is None
    with pytest.raises(MissingExecutionContextError):
        get_execution_context()


def test_execution_context_scope_binds_and_resets_even_on_error() -> None:
    ctx_outer = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-outer",
        trace_id="trc-outer-01",
    )
    ctx_inner = ExecutionContext(
        app_id="healthcare_ai_lab",
        tenant_id="tenant-inner",
        trace_id="trc-inner-02",
    )

    with execution_context_scope(ctx_outer):
        assert get_execution_context() == ctx_outer
        with pytest.raises(RuntimeError, match="boom"):
            with execution_context_scope(ctx_inner):
                assert get_execution_context() == ctx_inner
                raise RuntimeError("boom")
        assert get_execution_context() == ctx_outer

    assert get_optional_execution_context() is None


def test_assert_tenant_scope_blocks_cross_app_and_cross_tenant() -> None:
    ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-a",
        trace_id="trc-scope-01",
    )

    with execution_context_scope(ctx):
        assert assert_tenant_scope("financial_ai_lab", "tenant-a") == ctx

        with pytest.raises(TenantIsolationError):
            assert_tenant_scope("financial_ai_lab", "tenant-b")

        with pytest.raises(TenantIsolationError):
            assert_tenant_scope("healthcare_ai_lab", "tenant-a")
