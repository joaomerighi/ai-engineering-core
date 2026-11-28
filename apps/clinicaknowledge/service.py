"""Camada de serviço do ClinicaKnowledge consumindo interfaces públicas do Core."""

import hashlib
import os
from collections.abc import Mapping

from fastapi import FastAPI

from ai_core.api import create_app
from ai_core.contracts import (
    AuditEvent,
    DataPayloadContract,
    DataSourceType,
    DecisionStatus,
    DocumentInput,
    Environment,
    ExecutionContext,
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
from apps.clinicaknowledge.policies import (
    build_clinicaknowledge_budgets,
    build_clinicaknowledge_policy,
)
from apps.clinicaknowledge.schemas import (
    CLINICA_APP_ID,
    ClinicaPlan,
    ClinicaProtocolRequest,
    ClinicaTriageResponse,
)


def build_clinicaknowledge_workflow_request(request: ClinicaProtocolRequest) -> WorkflowRunRequest:
    """Traduz ClinicaProtocolRequest para WorkflowRunRequest(healthcare_grounded_triage_v1)."""
    raw_bytes = (
        request.protocol_content.encode("utf-8")
        if isinstance(request.protocol_content, str)
        else request.protocol_content
    )
    proto_hash = hashlib.sha256(raw_bytes).hexdigest()[:12]
    doc_id = f"proto-{request.tenant_id}-{proto_hash}"

    category = (
        request.intake.urgency_hint if request.intake is not None else request.intent_category
    )
    intake_record: dict[str, object] = {
        "category": category,
        "chief_complaint": (
            request.intake.chief_complaint
            if request.intake is not None
            else "consulta_protocolo_clinico"
        ),
    }
    if request.intake is not None:
        if request.intake.patient_name is not None:
            intake_record["patient_name"] = request.intake.patient_name
        if request.intake.cpf is not None:
            intake_record["cpf"] = request.intake.cpf
        if request.intake.cns is not None:
            intake_record["cns"] = request.intake.cns
        if request.intake.email is not None:
            intake_record["email"] = request.intake.email
        if request.intake.telefone is not None:
            intake_record["telefone"] = request.intake.telefone

    return WorkflowRunRequest(
        workflow_id="healthcare_grounded_triage_v1",
        idempotency_key=request.idempotency_key,
        document_input=DocumentInput(
            doc_id=doc_id,
            filename=request.protocol_filename,
            format=request.protocol_format,
            raw_content=request.protocol_content,
        ),
        knowledge_query=KnowledgeQuery(
            query_text=request.clinical_question,
            synthesize_with_ai=True,
        ),
        data_payload=DataPayloadContract(
            source_type=DataSourceType.CLINICAL_INTAKE,
            records=[intake_record],
        ),
        decision_policy=build_clinicaknowledge_policy(request.plan),
    )


def create_clinicaknowledge_app(
    tenant_plans: Mapping[str, ClinicaPlan],
    *,
    audit_sink: list[AuditEvent] | None = None,
    quota_guard: QuotaGuard | None = None,
) -> FastAPI:
    """Instancia aplicação FastAPI do Core com planos de cota do ClinicaKnowledge."""
    shared_sink: list[AuditEvent] = audit_sink if audit_sink is not None else []
    if quota_guard is None:
        budgets: list[QuotaBudget] = []
        for tenant_id, plan in tenant_plans.items():
            budgets.extend(build_clinicaknowledge_budgets(tenant_id, plan))
        guard = QuotaGuard(budgets, audit_sink=shared_sink)
    else:
        guard = quota_guard

    return create_app(quota_guard=guard, audit_sink=shared_sink)


class ClinicaKnowledgeService:
    """Facade do piloto ClinicaKnowledge delegando execução ao OrchestrationEngine."""

    def __init__(
        self,
        *,
        tenant_plans: Mapping[str, ClinicaPlan],
        quota_guard: QuotaGuard | None = None,
        audit_sink: list[AuditEvent] | None = None,
    ) -> None:
        self._audit_sink: list[AuditEvent] = audit_sink if audit_sink is not None else []
        if quota_guard is None:
            budgets: list[QuotaBudget] = []
            for tenant_id, plan in tenant_plans.items():
                budgets.extend(build_clinicaknowledge_budgets(tenant_id, plan))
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
            app_id=CLINICA_APP_ID,
            tenant_id=tenant_id,
            trace_id=trace_id if trace_id is not None else generate_trace_id(),
            environment=env,
            llm_mode=mode,
        )

    def consult_protocol(self, request: ClinicaProtocolRequest) -> ClinicaTriageResponse:
        """Executa consulta clínica grounded com mascaramento de PHI e HITL estrito."""
        ctx = self._build_context(request.tenant_id, request.trace_id)
        wf_request = build_clinicaknowledge_workflow_request(request)

        with execution_context_scope(ctx):
            wf_result = self._orchestrator.run(wf_request, context=ctx)
            trace_events = [
                ev
                for ev in self._audit_sink
                if ev.trace_id == wf_result.trace_id
                and ev.app_id == CLINICA_APP_ID
                and ev.tenant_id == request.tenant_id
            ]

        know_ans = wf_result.knowledge_answer
        grounded = know_ans.grounded if know_ans is not None else False
        citations = know_ans.citations if know_ans is not None else []
        answer_text = know_ans.answer_text if know_ans is not None else ""
        abstention_reason = know_ans.abstention_reason if know_ans is not None else None
        resolved_status = (
            DecisionStatus(str(wf_result.status))
            if str(wf_result.status) in {s.value for s in DecisionStatus}
            else DecisionStatus.REQUIRES_HUMAN_REVIEW
        )
        return ClinicaTriageResponse(
            app_id=wf_result.app_id,
            tenant_id=wf_result.tenant_id,
            trace_id=wf_result.trace_id,
            plan=request.plan,
            status=resolved_status,
            requires_human_review=wf_result.requires_human_review,
            grounded=grounded,
            answer_text=answer_text,
            citations=citations,
            abstention_reason=abstention_reason,
            idempotent_replay=wf_result.idempotent_replay,
            audit_events_count=len(trace_events),
        )

    def inspect_trace(self, tenant_id: str, trace_id: str) -> TraceAuditSummary:
        """Consulta trilha auditável no Control Center restrita à clínica ativa."""
        ctx = self._build_context(tenant_id, trace_id)
        with execution_context_scope(ctx):
            return self._control_center.get_trace_audit(trace_id, context=ctx)


__all__ = [
    "ClinicaKnowledgeService",
    "build_clinicaknowledge_workflow_request",
    "create_clinicaknowledge_app",
]
