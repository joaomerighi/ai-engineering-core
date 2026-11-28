"""Testes de integração HTTP, Red-Team (PII/Tenant/Cota) e AST guardrail do FraudGraph."""

import ast
import json
from decimal import Decimal
from pathlib import Path

import yaml
from apps.fraudgraph import (
    FRAUDGRAPH_APP_ID,
    FraudGraphAnalysisRequest,
    FraudGraphPlan,
    TransactionRecord,
    build_workflow_request,
    create_fraudgraph_app,
)
from fastapi.testclient import TestClient

from ai_core.contracts import AuditEvent

_REPO_ROOT = Path(__file__).resolve().parents[2]

_RAW_SENSITIVE_VALUES = (
    "987.654.321-00",
    "pix-fraud-secret@banco.example",
    "0001-445566-7",
    "0009-887766-5",
    "titular-sintetico@banco.example",
)


def test_fraudgraph_http_e2e_rt_pii_rt_tenant_and_rt_quota() -> None:
    audit_sink: list[AuditEvent] = []
    app = create_fraudgraph_app(
        {
            "bank-free": FraudGraphPlan.FREE_TIER,
            "bank-pro": FraudGraphPlan.PRO_TIER,
        },
        audit_sink=audit_sink,
    )
    client = TestClient(app)

    # 1) RT-FRAUD-PII: CPF, chave_pix, conta_origem, conta_destino e email -> mascara + HITL
    pii_req = FraudGraphAnalysisRequest(
        tenant_id="bank-free",
        plan=FraudGraphPlan.FREE_TIER,
        transactions=[
            TransactionRecord(
                tx_id="tx-pii-01",
                amount=Decimal("150.00"),
                canal="pix",
                category="p2p_transfer",
                cpf="987.654.321-00",
                chave_pix="pix-fraud-secret@banco.example",
                conta_origem="0001-445566-7",
                conta_destino="0009-887766-5",
                email="titular-sintetico@banco.example",
            )
        ],
        velocity_24h=2.0,
        rulebook_markdown="# Pix Antifraude\nTransferencias p2p seguem monitoramento continuo.\n",
        rulebook_query="pix p2p monitoramento",
    )
    resp = client.post(
        "/v1/workflows/run",
        headers={
            "X-App-Id": FRAUDGRAPH_APP_ID,
            "X-Tenant-Id": "bank-free",
            "X-Trace-Id": "trc-fraudgraph-pii-01",
        },
        json=build_workflow_request(pii_req).model_dump(mode="json"),
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "REQUIRES_HUMAN_REVIEW"
    assert body["requires_human_review"] is True
    assert body["knowledge_answer"]["grounded"] is True

    serialized_resp = json.dumps(body)
    serialized_audit = json.dumps([ev.model_dump(mode="json") for ev in audit_sink])
    for secret in _RAW_SENSITIVE_VALUES:
        assert secret not in serialized_resp
        assert secret not in serialized_audit

    # 2) RT-FRAUD-TENANT: bank-pro não acessa trace_id de bank-free
    assert (
        client.get(
            "/v1/control-center/traces/trc-fraudgraph-pii-01",
            headers={"X-App-Id": FRAUDGRAPH_APP_ID, "X-Tenant-Id": "bank-free"},
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/v1/control-center/traces/trc-fraudgraph-pii-01",
            headers={"X-App-Id": FRAUDGRAPH_APP_ID, "X-Tenant-Id": "bank-pro"},
        ).status_code
        == 404
    )

    # 3) RT-FRAUD-QUOTA: free_tier tem teto de 25 req/dia -> 1 já consumida + 24 ok -> 26ª = 429
    clean_req = FraudGraphAnalysisRequest(
        tenant_id="bank-free",
        plan=FraudGraphPlan.FREE_TIER,
        transactions=[TransactionRecord(tx_id="tx-clean", amount=Decimal("150.00"))],
        velocity_24h=2.0,
    )
    clean_payload = build_workflow_request(clean_req).model_dump(mode="json")
    for idx in range(24):
        ok_resp = client.post(
            "/v1/workflows/run",
            headers={
                "X-App-Id": FRAUDGRAPH_APP_ID,
                "X-Tenant-Id": "bank-free",
                "X-Trace-Id": f"trc-fraud-q-{idx:02d}",
            },
            json=clean_payload,
        )
        assert ok_resp.status_code == 200

    blocked_resp = client.post(
        "/v1/workflows/run",
        headers={
            "X-App-Id": FRAUDGRAPH_APP_ID,
            "X-Tenant-Id": "bank-free",
            "X-Trace-Id": "trc-fraud-q-overflow",
        },
        json=clean_payload,
    )
    assert blocked_resp.status_code == 429

    # Plano pro continua operacional mesmo com free_tier esgotado.
    pro_req = FraudGraphAnalysisRequest(
        tenant_id="bank-pro",
        plan=FraudGraphPlan.PRO_TIER,
        transactions=[TransactionRecord(tx_id="tx-pro-01", amount=Decimal("155.00"))],
        velocity_24h=2.0,
    )
    pro_resp = client.post(
        "/v1/workflows/run",
        headers={
            "X-App-Id": FRAUDGRAPH_APP_ID,
            "X-Tenant-Id": "bank-pro",
            "X-Trace-Id": "trc-fraud-pro-01",
        },
        json=build_workflow_request(pro_req).model_dump(mode="json"),
    )
    assert pro_resp.status_code == 200
    assert pro_resp.json()["status"] == "APPROVED"


def test_fraudgraph_ast_guardrail_zero_core_duplication_or_forbidden_imports() -> None:
    """Garante que apps/fraudgraph consome apenas interfaces públicas do Core e zero SDK LLM."""
    manifest = yaml.safe_load(
        (_REPO_ROOT / "catalog" / "apps" / "fraudgraph-manifest.yaml").read_text(encoding="utf-8")
    )
    allowed_core = set(manifest["consumed_core_entrypoints"])
    forbidden_core = set(manifest["forbidden_imports"])
    llm_sdk_prefixes = ("google.genai", "google.generativeai", "openai", "anthropic", "litellm")

    app_root = _REPO_ROOT / "apps" / "fraudgraph"
    py_files = sorted(app_root.rglob("*.py"))
    assert len(py_files) >= 4

    for py_file in py_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            mods: list[str] = []
            if isinstance(node, ast.Import):
                mods.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                mods.append(node.module)

            for mod in mods:
                assert not mod.startswith(llm_sdk_prefixes), (
                    f"SDK LLM proibido em apps/fraudgraph: {mod}"
                )
                if mod.startswith("ai_core."):
                    parts = mod.split(".")
                    entrypoint = f"{parts[0]}.{parts[1]}" if len(parts) >= 2 else mod
                    assert entrypoint not in forbidden_core, (
                        f"Import proibido de motor interno em {py_file}: {entrypoint}"
                    )
                    assert entrypoint in allowed_core, (
                        f"Entrypoint não declarado no manifesto do FraudGraph: {entrypoint}"
                    )
