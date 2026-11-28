"""Evals determinísticos E2E para workflows Multi-Lab e auditoria no Control Center."""

from fastapi.testclient import TestClient

from ai_core.api import create_app
from ai_core.contracts import (
    AuditEvent,
    DecisionStatus,
    QuotaBudget,
    QuotaResource,
    QuotaScope,
    QuotaWindow,
)
from ai_core.governance_engine import QuotaGuard


def test_eval_e2e_workflows_reproducibility_hitl_and_trace_completeness() -> None:
    audit_sink: list[AuditEvent] = []
    scopes = [
        ("financial_ai_lab", "bank-eval"),
        ("healthcare_ai_lab", "clinic-eval"),
    ]
    guard = QuotaGuard(
        [
            QuotaBudget(
                scope=QuotaScope(
                    app_id=app_id,
                    tenant_id=tenant_id,
                    resource=res,
                    window=QuotaWindow.DAY,
                ),
                limit=5000,
            )
            for app_id, tenant_id in scopes
            for res in (
                QuotaResource.DATASTORE_OPS,
                QuotaResource.LLM_REQUESTS,
                QuotaResource.LLM_TOKENS,
            )
        ],
        audit_sink=audit_sink,
    )
    client = TestClient(create_app(quota_guard=guard, audit_sink=audit_sink))

    cases = [
        {
            "trace_id": "trc-eval-fin-clean",
            "headers": {"X-App-Id": "financial_ai_lab", "X-Tenant-Id": "bank-eval"},
            "body": {
                "workflow_id": "financial_triage_v1",
                "data_payload": {"records": [{"amount": "85.00"}]},
                "feature_vector": {"features": {"amount_norm": 145.0, "velocity_24h": 2.1}},
            },
            "expected_status": DecisionStatus.APPROVED.value,
        },
        {
            "trace_id": "trc-eval-fin-anomaly",
            "headers": {"X-App-Id": "financial_ai_lab", "X-Tenant-Id": "bank-eval"},
            "body": {
                "workflow_id": "financial_triage_v1",
                "data_payload": {"records": [{"amount": "85.00"}]},
                "feature_vector": {"features": {"amount_norm": 980.0, "velocity_24h": 22.0}},
            },
            "expected_status": DecisionStatus.REQUIRES_HUMAN_REVIEW.value,
        },
        {
            "trace_id": "trc-eval-hlth-grounded",
            "headers": {"X-App-Id": "healthcare_ai_lab", "X-Tenant-Id": "clinic-eval"},
            "body": {
                "workflow_id": "healthcare_grounded_triage_v1",
                "document_input": {
                    "doc_id": "doc-eval-hlth",
                    "filename": "guia.md",
                    "format": "markdown",
                    "raw_content": (
                        "# Febre\nFebre persistente exige avaliacao clinica presencial.\n"
                    ),
                },
                "knowledge_query": {"query_text": "conduta febre persistente avaliacao clinica"},
                "decision_policy": {"require_hitl_on_pii_masked": False},
            },
            "expected_status": DecisionStatus.APPROVED.value,
        },
        {
            "trace_id": "trc-eval-hlth-abstain",
            "headers": {"X-App-Id": "healthcare_ai_lab", "X-Tenant-Id": "clinic-eval"},
            "body": {
                "workflow_id": "healthcare_grounded_triage_v1",
                "document_input": {
                    "doc_id": "doc-eval-hlth-2",
                    "filename": "guia.md",
                    "format": "markdown",
                    "raw_content": (
                        "# Febre\nFebre persistente exige avaliacao clinica presencial.\n"
                    ),
                },
                "knowledge_query": {"query_text": "protocolo quimioterapia oncologica"},
            },
            "expected_status": DecisionStatus.REQUIRES_HUMAN_REVIEW.value,
        },
    ]

    for case in cases:
        headers = {**case["headers"], "X-Trace-Id": case["trace_id"]}
        resp = client.post("/v1/workflows/run", headers=headers, json=case["body"])
        assert resp.status_code == 200
        assert resp.json()["status"] == case["expected_status"]

        trace_resp = client.get(
            f"/v1/control-center/traces/{case['trace_id']}",
            headers=case["headers"],
        )
        assert trace_resp.status_code == 200
        assert len(trace_resp.json()["events"]) >= 2
