"""Propagação e isolamento de ExecutionContext via contextvars."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar, Token

from ai_core.contracts.context import ExecutionContext
from ai_core.contracts.errors import MissingExecutionContextError, TenantIsolationError

_EXECUTION_CONTEXT_VAR: ContextVar[ExecutionContext | None] = ContextVar(
    "ai_core_execution_context",
    default=None,
)


def get_optional_execution_context() -> ExecutionContext | None:
    """Retorna o ExecutionContext ativo ou None caso não esteja vinculado."""
    return _EXECUTION_CONTEXT_VAR.get()


def get_execution_context() -> ExecutionContext:
    """Retorna o ExecutionContext ativo ou falha de forma determinística se ausente."""
    ctx = _EXECUTION_CONTEXT_VAR.get()
    if ctx is None:
        raise MissingExecutionContextError()
    return ctx


def bind_execution_context(context: ExecutionContext) -> Token[ExecutionContext | None]:
    """Vincula um ExecutionContext ao escopo atual retornando o token para reset."""
    return _EXECUTION_CONTEXT_VAR.set(context)


def reset_execution_context(token: Token[ExecutionContext | None]) -> None:
    """Restaura o estado anterior do ExecutionContext usando o token de bind."""
    _EXECUTION_CONTEXT_VAR.reset(token)


@contextmanager
def execution_context_scope(context: ExecutionContext) -> Iterator[ExecutionContext]:
    """Gerenciador de contexto que garante vínculo e limpeza mesmo sob exceções."""
    token = bind_execution_context(context)
    try:
        yield context
    finally:
        reset_execution_context(token)


def assert_tenant_scope(
    expected_app_id: str,
    expected_tenant_id: str,
    *,
    context: ExecutionContext | None = None,
) -> ExecutionContext:
    """Valida que a operação pertence ao (app_id, tenant_id) esperado (isolamento multi-tenant)."""
    active = context if context is not None else get_execution_context()
    if active.app_id != expected_app_id or active.tenant_id != expected_tenant_id:
        raise TenantIsolationError(
            "Violação de isolamento multi-tenant: escopo diverge do ExecutionContext ativo.",
            details={
                "expected_app_id": expected_app_id,
                "expected_tenant_id": expected_tenant_id,
                "actual_app_id": active.app_id,
                "actual_tenant_id": active.tenant_id,
                "trace_id": active.trace_id,
            },
        )
    return active


__all__ = [
    "assert_tenant_scope",
    "bind_execution_context",
    "execution_context_scope",
    "get_execution_context",
    "get_optional_execution_context",
    "reset_execution_context",
]
