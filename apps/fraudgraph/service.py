"""Camada de serviço do FraudGraph consumindo exclusivamente interfaces públicas do Core."""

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
from apps.fraudgraph.policies import build_fraudgraph_policy, build_plan_budgets
from apps.fraudgraph.schemas import (
    FRAUDGRAPH_APP_ID,
    FraudGraphAnalysisRequest,
    FraudGraphAnalysisResponse,
    FraudGraphPlan,
)


def build_workflow_request(request: FraudGraphAnalysisRequest) -> WorkflowRunRequest:
    """Converte FraudGraphAnalysisRequest em WorkflowRunRequest canônico do Core."""
    records: list[dict[str, object]] = []
    total_amount = Decimal("0")
    for tx in request.transactions:
        total_amount += tx.amount
        rec: dict[str, object] = {
            "tx_id": tx.tx_id,
            "amount": str(tx.amount),
            "canal": tx.canal,
            "category": tx.category,
        }
        if tx.cpf is not None:
            rec["cpf"] = tx.cpf
        if tx.chave_pix is not None:
            rec["chave_pix"] = tx.chave_pix
        if tx.conta_origem is not None:
            rec["conta_origem"] = tx.conta_origem
        if tx.conta_destino is not None:
            rec["conta_destino"] = tx.conta_destino
        if tx.email is not None:
            rec["email"] = tx.email
        records.append(rec)

    doc_input: DocumentInput | None = None
    know_query: KnowledgeQuery | None = None
    if request.rulebook_markdown is not None:
        doc_input = DocumentInput(
            doc_id=f"rulebook-{request.tenant_id}",
            filename="fraud_rulebook.md",
            format=DocumentFormat.MARKDOWN,
            raw_content=request.rulebook_markdown,
        )
        know_query = KnowledgeQuery(
            query_text=request.rulebook_query
            or f"{request.transactions[0].canal} {request.transactions[0].category}",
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
            entity_id=request.transactions[0].tx_id,
            features={
                "amount_norm": float(total_amount),
                "velocity_24h": request.velocity_24h,
            },
        ),
        decision_policy=build_fraudgraph_policy(request.plan),
    )


def create_fraudgraph_app(
    tenant_plans: Mapping[str, FraudGraphPlan],
    *,
    audit_sink: list[AuditEvent] | None = None,
    quota_guard: QuotaGuard | None = None,
) -> FastAPI:
    """Instancia aplicação FastAPI do Core configurada com os planos do FraudGraph."""
    shared_sink: list[AuditEvent] = audit_sink if audit_sink is not None else []
    if quota_guard is None:
        budgets: list[QuotaBudget] = []
        for tenant_id, plan in tenant_plans.items():
            budgets.extend(build_plan_budgets(tenant_id, plan))
        guard = QuotaGuard(budgets, audit_sink=shared_sink)
    else:
        guard = quota_guard

    return create_app(quota_guard=guard, audit_sink=shared_sink)


class FraudGraphService:
    """Facade de produto do FraudGraph delegando 100% da execução aos workflows do Core."""

    def __init__(
        self,
        *,
        tenant_plans: Mapping[str, FraudGraphPlan],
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
            app_id=FRAUDGRAPH_APP_ID,
            tenant_id=tenant_id,
            trace_id=trace_id if trace_id is not None else generate_trace_id(),
            environment=env,
            llm_mode=mode,
        )

    def analyze_transactions(
        self,
        request: FraudGraphAnalysisRequest,
    ) -> FraudGraphAnalysisResponse:
        """Executa triagem antifraude via OrchestrationEngine e consolida resposta."""
        ctx = self._build_context(request.tenant_id, request.trace_id)
        wf_request = build_workflow_request(request)

        with execution_context_scope(ctx):
            wf_result = self._orchestrator.run(wf_request, context=ctx)
            trace_events = [
                ev
                for ev in self._audit_sink
                if ev.trace_id == wf_result.trace_id
                and ev.app_id == FRAUDGRAPH_APP_ID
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
        rulebook_grounded = (
            wf_result.knowledge_answer.grounded if wf_result.knowledge_answer is not None else None
        )
        is_anomaly = wf_result.ml_result.is_anomaly if wf_result.ml_result is not None else False
        anomaly_score = wf_result.ml_result.score if wf_result.ml_result is not None else 0.0
        resolved_status = (
            DecisionStatus(str(wf_result.status))
            if str(wf_result.status) in {s.value for s in DecisionStatus}
            else DecisionStatus.REQUIRES_HUMAN_REVIEW
        )
        return FraudGraphAnalysisResponse(
            app_id=wf_result.app_id,
            tenant_id=wf_result.tenant_id,
            trace_id=wf_result.trace_id,
            plan=request.plan,
            status=resolved_status,
            requires_human_review=wf_result.requires_human_review,
            total_amount_decimal=total_str,
            is_anomaly=is_anomaly,
            anomaly_score=anomaly_score,
            idempotent_replay=wf_result.idempotent_replay,
            citations_count=citations_count,
            rulebook_grounded=rulebook_grounded,
            audit_events_count=len(trace_events),
        )

    def inspect_trace(self, tenant_id: str, trace_id: str) -> TraceAuditSummary:
        """Consulta trilha auditável no Control Center restrita ao tenant solicitante."""
        ctx = self._build_context(tenant_id, trace_id)
        with execution_context_scope(ctx):
            return self._control_center.get_trace_audit(trace_id, context=ctx)


__all__ = [
    "FraudGraphService",
    "build_workflow_request",
    "create_fraudgraph_app",
]
