"""Testes unitários do orchestration_engine (idempotência, retries e HITL)."""

import json

from ai_core.ai_engine import MockModelProvider, ModelGateway, RawModelResponse
from ai_core.contracts import (
    AuditEvent,
    DataPayloadContract,
    DataSourceType,
    DecisionPolicy,
    DecisionStatus,
    DocumentFormat,
    DocumentInput,
    ExecutionContext,
    FeatureVectorContract,
    KnowledgeQuery,
    LLMMode,
    ModelGatewayError,
    QuotaBudget,
    QuotaResource,
    QuotaScope,
    QuotaWindow,
    WorkflowRunRequest,
    WorkflowStepStatus,
)
from ai_core.data_engine import DataEngine
from ai_core.decision_engine import DecisionEngine
from ai_core.document_engine import DocumentEngine
from ai_core.governance_engine import QuotaGuard, execution_context_scope
from ai_core.knowledge_engine import KnowledgeEngine
from ai_core.ml_engine import MLEngine
from ai_core.orchestration_engine import OrchestrationEngine


def _make_guard() -> QuotaGuard:
    scopes = [
        ("financial_ai_lab", "tenant-a"),
        ("financial_ai_lab", "tenant-b"),
        ("healthcare_ai_lab", "clinic-01"),
    ]
    return QuotaGuard(
        [
            QuotaBudget(
                scope=QuotaScope(
                    app_id=app_id,
                    tenant_id=tenant_id,
                    resource=res,
                    window=QuotaWindow.DAY,
                ),
                limit=500,
            )
            for app_id, tenant_id in scopes
            for res in (
                QuotaResource.DATASTORE_OPS,
                QuotaResource.LLM_REQUESTS,
                QuotaResource.LLM_TOKENS,
            )
        ]
    )


def test_orchestration_financial_idempotency_and_tenant_isolation() -> None:
    guard = _make_guard()
    audit_sink: list[AuditEvent] = []
    orch = OrchestrationEngine.create_default(quota_guard=guard, audit_sink=audit_sink)

    ctx_a = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-a",
        trace_id="trc-orch-a",
        llm_mode=LLMMode.MOCK,
    )
    ctx_b = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-b",
        trace_id="trc-orch-b",
        llm_mode=LLMMode.MOCK,
    )
    req = WorkflowRunRequest(
        workflow_id="financial_triage_v1",
        idempotency_key="idem-001",
        data_payload=DataPayloadContract(
            source_type=DataSourceType.FINANCIAL_RECORD,
            records=[{"amount": "120.00"}],
        ),
        decision_policy=DecisionPolicy(require_hitl_on_pii_masked=True),
    )

    with execution_context_scope(ctx_a):
        res1 = orch.run(req)
        rem_after_first = guard.get_remaining(QuotaResource.LLM_REQUESTS)
        res2 = orch.run(req)
        rem_after_replay = guard.get_remaining(QuotaResource.LLM_REQUESTS)

    assert res1.status == DecisionStatus.APPROVED
    assert res1.idempotent_replay is False
    assert res2.idempotent_replay is True
    assert rem_after_first == rem_after_replay

    # Mesmo idempotency_key em tenant diferente executa de forma isolada.
    with execution_context_scope(ctx_b):
        res_b = orch.run(req)
    assert res_b.idempotent_replay is False
    assert res_b.tenant_id == "tenant-b"


def test_orchestration_ml_anomaly_forces_hitl_and_retries_transient_ai_fault() -> None:
    guard = _make_guard()
    state = {"calls": 0}

    def _flaky_mock(_req, _ctx):
        state["calls"] += 1
        if state["calls"] == 1:
            raise ModelGatewayError("429 simulado", transient=True)
        return RawModelResponse(
            raw_text=json.dumps(
                {
                    "category": "standard",
                    "summary": "ok_after_retry",
                    "confidence": 0.96,
                }
            ),
            provider="mock",
            model_name="mock-v1",
            tokens_in=20,
            tokens_out=15,
            latency_ms=1.0,
        )

    gateway = ModelGateway(
        guard,
        providers={LLMMode.MOCK: MockModelProvider(default_handler=_flaky_mock)},
    )
    orch = OrchestrationEngine(
        data_engine=DataEngine(quota_guard=guard),
        document_engine=DocumentEngine(),
        knowledge_engine=KnowledgeEngine(model_gateway=gateway),
        ai_gateway=gateway,
        ml_engine=MLEngine(),
        decision_engine=DecisionEngine(),
    )

    ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-a",
        trace_id="trc-orch-anom",
        llm_mode=LLMMode.MOCK,
    )
    req = WorkflowRunRequest(
        workflow_id="financial_triage_v1",
        data_payload=DataPayloadContract(records=[{"amount": "150.00"}]),
        feature_vector=FeatureVectorContract(features={"amount_norm": 900.0, "velocity_24h": 15.0}),
    )
    with execution_context_scope(ctx):
        res = orch.run(req)

    assert state["calls"] == 2
    assert res.ml_result is not None and res.ml_result.is_anomaly is True
    assert res.status == DecisionStatus.REQUIRES_HUMAN_REVIEW
    assert res.requires_human_review is True
    assert any(st.step_id == "ml_anomaly_hitl_gate" for st in res.step_traces)


def test_orchestration_healthcare_abstention_skips_ai_and_escalates_hitl() -> None:
    guard = _make_guard()
    orch = OrchestrationEngine.create_default(quota_guard=guard)
    ctx = ExecutionContext(
        app_id="healthcare_ai_lab",
        tenant_id="clinic-01",
        trace_id="trc-orch-hlth-abs",
        llm_mode=LLMMode.MOCK,
    )
    req = WorkflowRunRequest(
        workflow_id="healthcare_grounded_triage_v1",
        document_input=DocumentInput(
            doc_id="doc-clin-abs",
            filename="protocolo.txt",
            format=DocumentFormat.TXT,
            raw_content="Protocolo de hidratacao venosa em adultos.",
        ),
        knowledge_query=KnowledgeQuery(query_text="qual a dose de insulina pediatrica?"),
    )

    with execution_context_scope(ctx):
        before_llm = guard.get_remaining(QuotaResource.LLM_REQUESTS)
        res = orch.run(req)
        after_llm = guard.get_remaining(QuotaResource.LLM_REQUESTS)

    assert res.knowledge_answer is not None and res.knowledge_answer.grounded is False
    assert res.status == DecisionStatus.REQUIRES_HUMAN_REVIEW
    assert res.requires_human_review is True
    assert before_llm == after_llm
    assert res.step_traces[-1].status == WorkflowStepStatus.REQUIRES_HUMAN_REVIEW
