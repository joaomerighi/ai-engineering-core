"""Aplicação FastAPI do AI Engineering Core com propagação de ExecutionContext."""

import os
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import ValidationError

from ai_core.api.dashboard import DASHBOARD_SECURITY_HEADERS, render_dashboard_html
from ai_core.contracts import (
    AppCatalogResponse,
    AuditEvent,
    ControlCenterError,
    ControlCenterSnapshot,
    CoreGovernanceError,
    Environment,
    ExecutionContext,
    LLMMode,
    QuotaBudget,
    QuotaExceededError,
    QuotaResource,
    QuotaScope,
    QuotaWindow,
    TenantIsolationError,
    TraceAuditSummary,
    WorkflowRunRequest,
    WorkflowRunResult,
    generate_trace_id,
)
from ai_core.control_center import ControlCenterService
from ai_core.governance_engine import QuotaGuard, execution_context_scope
from ai_core.orchestration_engine import OrchestrationEngine


def _build_default_quota_guard(audit_sink: list[AuditEvent]) -> QuotaGuard:
    default_scopes: list[tuple[str, str, int, int, int]] = [
        ("financial_ai_lab", "bank-01", 1000, 100_000, 100_000),
        ("financial_ai_lab", "tenant-a", 1000, 100_000, 100_000),
        ("healthcare_ai_lab", "clinic-01", 1000, 100_000, 100_000),
        ("financial_ai_lab", "finsight-free", 20, 15_000, 100),
        ("financial_ai_lab", "finsight-pro", 500, 250_000, 5_000),
        ("financial_ai_lab", "fraudgraph-free", 25, 20_000, 150),
        ("financial_ai_lab", "fraudgraph-pro", 600, 300_000, 6_000),
        ("healthcare_ai_lab", "clinica-free", 15, 12_000, 80),
        ("healthcare_ai_lab", "clinica-pro", 400, 200_000, 4_000),
    ]
    budgets: list[QuotaBudget] = []
    for app_id, tenant_id, req_limit, tok_limit, ops_limit in default_scopes:
        resource_limits = (
            (QuotaResource.LLM_REQUESTS, req_limit),
            (QuotaResource.LLM_TOKENS, tok_limit),
            (QuotaResource.DATASTORE_OPS, ops_limit),
        )
        for res, limit in resource_limits:
            budgets.append(
                QuotaBudget(
                    scope=QuotaScope(
                        app_id=app_id,
                        tenant_id=tenant_id,
                        resource=res,
                        window=QuotaWindow.DAY,
                    ),
                    limit=limit,
                )
            )
    return QuotaGuard(budgets, audit_sink=audit_sink)


def _resolve_env_and_mode() -> tuple[Environment, LLMMode]:
    raw_env = os.environ.get("AI_CORE_ENV", "local").strip().lower()
    env = Environment(raw_env) if raw_env in {"local", "test", "prod"} else Environment.LOCAL
    raw_mode = os.environ.get("AI_CORE_LLM_MODE", "MOCK").strip().upper()
    mode = LLMMode(raw_mode) if raw_mode in {"MOCK", "GEMINI_FREE"} else LLMMode.MOCK
    return env, mode


async def _execution_context_dependency(
    x_app_id: Annotated[str, Header(alias="X-App-Id")],
    x_tenant_id: Annotated[str, Header(alias="X-Tenant-Id")],
    x_trace_id: Annotated[str | None, Header(alias="X-Trace-Id")] = None,
    x_actor_id: Annotated[str | None, Header(alias="X-Actor-Id")] = None,
) -> AsyncIterator[ExecutionContext]:
    env, mode = _resolve_env_and_mode()
    try:
        ctx = ExecutionContext(
            app_id=x_app_id,
            tenant_id=x_tenant_id,
            trace_id=x_trace_id if x_trace_id is not None else generate_trace_id(),
            environment=env,
            llm_mode=mode,
            actor_id=x_actor_id,
        )
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Headers de contexto inválidos (X-App-Id, X-Tenant-Id, X-Trace-Id).",
        ) from exc

    with execution_context_scope(ctx):
        yield ctx


def create_app(
    *,
    orchestration_engine: OrchestrationEngine | None = None,
    control_center: ControlCenterService | None = None,
    quota_guard: QuotaGuard | None = None,
    audit_sink: list[AuditEvent] | None = None,
) -> FastAPI:
    """Cria instância FastAPI configurada com governança multi-app/multi-tenant."""
    shared_sink: list[AuditEvent] = audit_sink if audit_sink is not None else []
    guard = quota_guard if quota_guard is not None else _build_default_quota_guard(shared_sink)
    orch = (
        orchestration_engine
        if orchestration_engine is not None
        else OrchestrationEngine.create_default(quota_guard=guard, audit_sink=shared_sink)
    )
    cc = (
        control_center
        if control_center is not None
        else ControlCenterService(quota_guard=guard, audit_store=shared_sink)
    )

    api_app = FastAPI(
        title="AI Engineering Core (Project 0)",
        version="0.1.0",
    )

    @api_app.exception_handler(QuotaExceededError)
    async def _quota_exc_handler(_req: Request, exc: QuotaExceededError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={"error_code": exc.code.value, "detail": exc.message},
        )

    @api_app.exception_handler(TenantIsolationError)
    async def _tenant_exc_handler(_req: Request, exc: TenantIsolationError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"error_code": exc.code.value, "detail": exc.message},
        )

    @api_app.exception_handler(ControlCenterError)
    async def _cc_exc_handler(_req: Request, exc: ControlCenterError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"error_code": exc.code.value, "detail": exc.message},
        )

    @api_app.exception_handler(CoreGovernanceError)
    async def _core_exc_handler(_req: Request, exc: CoreGovernanceError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"error_code": exc.code.value, "detail": exc.message},
        )

    @api_app.get("/", response_class=HTMLResponse, include_in_schema=False)
    async def dashboard_home() -> HTMLResponse:
        return HTMLResponse(
            content=render_dashboard_html(),
            headers=DASHBOARD_SECURITY_HEADERS,
        )

    @api_app.get("/health")
    async def health() -> dict[str, str]:
        env, mode = _resolve_env_and_mode()
        return {"status": "ok", "environment": env.value, "llm_mode": mode.value}

    @api_app.post("/v1/workflows/run", response_model=WorkflowRunResult)
    async def run_workflow(
        request: WorkflowRunRequest,
        ctx: Annotated[ExecutionContext, Depends(_execution_context_dependency)],
    ) -> WorkflowRunResult:
        return orch.run(request, context=ctx)

    @api_app.get("/v1/control-center/apps", response_model=AppCatalogResponse)
    async def control_center_apps(
        ctx: Annotated[ExecutionContext, Depends(_execution_context_dependency)],
    ) -> AppCatalogResponse:
        return cc.list_apps(context=ctx)

    @api_app.get("/v1/control-center/snapshot", response_model=ControlCenterSnapshot)
    async def control_center_snapshot(
        ctx: Annotated[ExecutionContext, Depends(_execution_context_dependency)],
    ) -> ControlCenterSnapshot:
        return cc.get_snapshot(context=ctx)

    @api_app.get("/v1/control-center/traces/{trace_id}", response_model=TraceAuditSummary)
    async def control_center_trace(
        trace_id: str,
        ctx: Annotated[ExecutionContext, Depends(_execution_context_dependency)],
    ) -> TraceAuditSummary:
        return cc.get_trace_audit(trace_id, context=ctx)

    return api_app


app = create_app()

__all__ = ["app", "create_app"]
