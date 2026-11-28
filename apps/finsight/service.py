"""Camada de serviço do FinSight consumindo exclusivamente interfaces públicas do Core."""

import os
from collections.abc import Mapping
from decimal import Decimal

from fastapi import FastAPI

from ai_core.api import create_app
from ai_core.contracts import (
    AuditEvent,
    DataPayloadContract,
    DataSourceType,
    DecisionStatus,
    DocumentFormat,
    DocumentInput,
    Environment,
    ExecutionContext,
    FeatureVectorContract,
    KnowledgeQuery,
    LLMMode,
    QuotaBudget,
    TraceAuditSummary,
    WorkflowRunRequest,
    generate_trace_id,
)
from ai_core.control_center import ControlCenterService
from ai_core.governance_engine import QuotaGuard, execution_context_scope
from ai_core.orchestration_engine import OrchestrationEngine
from apps.finsight.policies import build_finsight_policy, build_plan_budgets
from apps.finsight.schemas import (
    FINSIGHT_APP_ID,
    FinSightAuditResponse,
    FinSightExpenseRequest,
    FinSightPlan,
)


def build_workflow_request(request: FinSightExpenseRequest) -> WorkflowRunRequest:
    """Converte FinSightExpenseRequest em WorkflowRunRequest canônico do Core."""
    records: list[dict[str, object]] = []
    total_amount = Decimal("0")
    for item in request.items:
        total_amount += item.amount
        rec: dict[str, object] = {
            "description": item.description,
            "amount": str(item.amount),
            "category": item.category,
        }
        if item.cpf is not None:
            rec["cpf"] = item.cpf
        if item.chave_pix is not None:
            rec["chave_pix"] = item.chave_pix
        if item.email is not None:
            rec["email"] = item.email
        if item.conta_bancaria is not None:
            rec["conta_bancaria"] = item.conta_bancaria
        records.append(rec)

    doc_input: DocumentInput | None = None
    know_query: KnowledgeQuery | None = None
    if request.policy_markdown is not None:
        doc_input = DocumentInput(
            doc_id=f"policy-{request.tenant_id}",
            filename="expense_policy.md",
            format=DocumentFormat.MARKDOWN,
            raw_content=request.policy_markdown,
        )
        know_query = KnowledgeQuery(
            query_text=request.policy_query or request.items[0].description,
        )

    return WorkflowRunRequest(
        workflow_id="financial_triage_v1",
        idempotency_key=request.idempotency_key,
        data_payload=DataPayloadContract(
            source_type=DataSourceType.FINANCIAL_RECORD,
            records=records,
        ),
        document_input=doc_input,
        knowledge_query=know_query,
        feature_vector=FeatureVectorContract(
            entity_id=request.tenant_id,
            features={
                "amount_norm": float(total_amount),
                "velocity_24h": request.velocity_24h,
            },
        ),
        decision_policy=build_finsight_policy(request.plan),
    )


def create_finsight_app(
    tenant_plans: Mapping[str, FinSightPlan],
    *,
    audit_sink: list[AuditEvent] | None = None,
    quota_guard: QuotaGuard | None = None,
) -> FastAPI:
    """Instancia aplicação FastAPI do Core configurada com os planos do FinSight."""
    shared_sink: list[AuditEvent] = audit_sink if audit_sink is not None else []
    if quota_guard is None:
        budgets: list[QuotaBudget] = []
        for tenant_id, plan in tenant_plans.items():
            budgets.extend(build_plan_budgets(tenant_id, plan))
        guard = QuotaGuard(budgets, audit_sink=shared_sink)
    else:
        guard = quota_guard

    return create_app(quota_guard=guard, audit_sink=shared_sink)


class FinSightService:
    """Facade de produto do FinSight delegando 100% da execução aos workflows do Core."""

    def __init__(
        self,
        *,
        tenant_plans: Mapping[str, FinSightPlan],
        quota_guard: QuotaGuard | None = None,
        audit_sink: list[AuditEvent] | None = None,
    ) -> None:
        self._audit_sink: list[AuditEvent] = audit_sink if audit_sink is not None else []
        if quota_guard is None:
            budgets: list[QuotaBudget] = []
            for tenant_id, plan in tenant_plans.items():
                budgets.extend(build_plan_budgets(tenant_id, plan))
            self._quota_guard = QuotaGuard(budgets, audit_sink=self._audit_sink)
        else:
            self._quota_guard = quota_guard

        self._orchestrator = OrchestrationEngine.create_default(
            quota_guard=self._quota_guard,
            audit_sink=self._audit_sink,
        )
        self._control_center = ControlCenterService(
            quota_guard=self._quota_guard,
            audit_store=self._audit_sink,
        )

    def _build_context(self, tenant_id: str, trace_id: str | None) -> ExecutionContext:
        raw_env = os.environ.get("AI_CORE_ENV", "test").strip().lower()
        env = Environment(raw_env) if raw_env in {"local", "test", "prod"} else Environment.TEST
        raw_mode = os.environ.get("AI_CORE_LLM_MODE", "MOCK").strip().upper()
        mode = LLMMode(raw_mode) if raw_mode in {"MOCK", "GEMINI_FREE"} else LLMMode.MOCK
        return ExecutionContext(
            app_id=FINSIGHT_APP_ID,
            tenant_id=tenant_id,
            trace_id=trace_id if trace_id is not None else generate_trace_id(),
            environment=env,
            llm_mode=mode,
        )

    def evaluate_expense(self, request: FinSightExpenseRequest) -> FinSightAuditResponse:
        """Executa auditoria de despesa via OrchestrationEngine e consolida resposta."""
        ctx = self._build_context(request.tenant_id, request.trace_id)
        wf_request = build_workflow_request(request)

        with execution_context_scope(ctx):
            wf_result = self._orchestrator.run(wf_request, context=ctx)
            trace_events = [
                ev
                for ev in self._audit_sink
                if ev.trace_id == wf_result.trace_id
                and ev.app_id == FINSIGHT_APP_ID
                and ev.tenant_id == request.tenant_id
            ]

        total_str = (
            wf_result.final_decision.calculated_metrics.get("total_amount", "0")
            if wf_result.final_decision is not None
            else "0"
        )
        citations_count = (
            len(wf_result.knowledge_answer.citations)
            if wf_result.knowledge_answer is not None
            else 0
        )
        policy_grounded = (
            wf_result.knowledge_answer.grounded if wf_result.knowledge_answer is not None else None
        )
        ml_anomaly = wf_result.ml_result.is_anomaly if wf_result.ml_result is not None else False
        resolved_status = (
            DecisionStatus(str(wf_result.status))
            if str(wf_result.status) in {s.value for s in DecisionStatus}
            else DecisionStatus.REQUIRES_HUMAN_REVIEW
        )
        return FinSightAuditResponse(
            app_id=wf_result.app_id,
            tenant_id=wf_result.tenant_id,
            trace_id=wf_result.trace_id,
            plan=request.plan,
            status=resolved_status,
            requires_human_review=wf_result.requires_human_review,
            total_amount_decimal=total_str,
            idempotent_replay=wf_result.idempotent_replay,
            citations_count=citations_count,
            policy_grounded=policy_grounded,
            ml_anomaly_detected=ml_anomaly,
            audit_events_count=len(trace_events),
        )

    def inspect_trace(self, tenant_id: str, trace_id: str) -> TraceAuditSummary:
        """Consulta trilha auditável no Control Center restrita ao tenant solicitante."""
        ctx = self._build_context(tenant_id, trace_id)
        with execution_context_scope(ctx):
            return self._control_center.get_trace_audit(trace_id, context=ctx)


__all__ = [
    "FinSightService",
    "build_workflow_request",
    "create_finsight_app",
]
