"""Testes de integração HTTP, Red-Team (PII/Cota/Tenant) e AST guardrail do FinSight."""

import ast
import json
from decimal import Decimal
from pathlib import Path

import yaml
from apps.finsight import (
    FINSIGHT_APP_ID,
    ExpenseItem,
    FinSightExpenseRequest,
    FinSightPlan,
    build_workflow_request,
    create_finsight_app,
)
from fastapi.testclient import TestClient

from ai_core.contracts import AuditEvent

_REPO_ROOT = Path(__file__).resolve().parents[2]

_RAW_SENSITIVE_VALUES = (
    "123.456.789-00",
    "pix-confidencial@empresa.br",
    "colaborador@empresa.br",
    "0001-998877-6",
)


def test_finsight_http_e2e_rt_pii_rt_quota_and_rt_tenant() -> None:
    audit_sink: list[AuditEvent] = []
    app = create_finsight_app(
        {
            "acme-free": FinSightPlan.FREE_TIER,
            "acme-pro": FinSightPlan.PRO_TIER,
        },
        audit_sink=audit_sink,
    )
    client = TestClient(app)

    # 1) RT-FINSIGHT-PII: envia despesa com CPF, chave_pix, email e conta_bancaria -> mascara + HITL
    pii_req = FinSightExpenseRequest(
        tenant_id="acme-free",
        plan=FinSightPlan.FREE_TIER,
        items=[
            ExpenseItem(
                description="Reembolso viagem tecnica",
                amount=Decimal("180.00"),
                cpf="123.456.789-00",
                chave_pix="pix-confidencial@empresa.br",
                email="colaborador@empresa.br",
                conta_bancaria="0001-998877-6",
            )
        ],
        policy_markdown="# Viagens\nDespesas de viagem tecnica sao reembolsaveis.\n",
        policy_query="viagem tecnica reembolsaveis",
    )
    wf_payload = build_workflow_request(pii_req).model_dump(mode="json")
    resp = client.post(
        "/v1/workflows/run",
        headers={
            "X-App-Id": FINSIGHT_APP_ID,
            "X-Tenant-Id": "acme-free",
            "X-Trace-Id": "trc-finsight-pii-01",
        },
        json=wf_payload,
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

    # 2) RT-FINSIGHT-TENANT: acme-pro não acessa trace_id de acme-free
    assert (
        client.get(
            "/v1/control-center/traces/trc-finsight-pii-01",
            headers={"X-App-Id": FINSIGHT_APP_ID, "X-Tenant-Id": "acme-free"},
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/v1/control-center/traces/trc-finsight-pii-01",
            headers={"X-App-Id": FINSIGHT_APP_ID, "X-Tenant-Id": "acme-pro"},
        ).status_code
        == 404
    )

    # 3) RT-FINSIGHT-QUOTA: free_tier tem teto de 20 req/dia -> 1 já consumida + 19 ok -> 21ª = 429
    clean_req = FinSightExpenseRequest(
        tenant_id="acme-free",
        plan=FinSightPlan.FREE_TIER,
        items=[ExpenseItem(description="Material escritorio", amount=Decimal("50.00"))],
    )
    clean_payload = build_workflow_request(clean_req).model_dump(mode="json")
    for idx in range(19):
        ok_resp = client.post(
            "/v1/workflows/run",
            headers={
                "X-App-Id": FINSIGHT_APP_ID,
                "X-Tenant-Id": "acme-free",
                "X-Trace-Id": f"trc-finsight-q-{idx:02d}",
            },
            json=clean_payload,
        )
        assert ok_resp.status_code == 200

    blocked_resp = client.post(
        "/v1/workflows/run",
        headers={
            "X-App-Id": FINSIGHT_APP_ID,
            "X-Tenant-Id": "acme-free",
            "X-Trace-Id": "trc-finsight-q-overflow",
        },
        json=clean_payload,
    )
    assert blocked_resp.status_code == 429

    # Plano pro continua operacional mesmo com free_tier esgotado.
    pro_req = FinSightExpenseRequest(
        tenant_id="acme-pro",
        plan=FinSightPlan.PRO_TIER,
        items=[ExpenseItem(description="Material escritorio", amount=Decimal("140.00"))],
    )
    pro_resp = client.post(
        "/v1/workflows/run",
        headers={
            "X-App-Id": FINSIGHT_APP_ID,
            "X-Tenant-Id": "acme-pro",
            "X-Trace-Id": "trc-finsight-pro-01",
        },
        json=build_workflow_request(pro_req).model_dump(mode="json"),
    )
    assert pro_resp.status_code == 200
    assert pro_resp.json()["status"] == "APPROVED"


def test_finsight_ast_guardrail_zero_core_engine_duplication_or_forbidden_imports() -> None:
    """Garante que apps/finsight consome apenas interfaces públicas do Core e zero SDK LLM."""
    manifest = yaml.safe_load(
        (_REPO_ROOT / "catalog" / "apps" / "finsight-manifest.yaml").read_text(encoding="utf-8")
    )
    allowed_core = set(manifest["consumed_core_entrypoints"])
    forbidden_core = set(manifest["forbidden_imports"])
    llm_sdk_prefixes = ("google.genai", "google.generativeai", "openai", "anthropic", "litellm")

    app_root = _REPO_ROOT / "apps" / "finsight"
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
                    f"SDK LLM proibido em apps/finsight: {mod}"
                )
                if mod.startswith("ai_core."):
                    parts = mod.split(".")
                    entrypoint = f"{parts[0]}.{parts[1]}" if len(parts) >= 2 else mod
                    assert entrypoint not in forbidden_core, (
                        f"Import proibido de motor interno em {py_file}: {entrypoint}"
                    )
                    assert entrypoint in allowed_core, (
                        f"Entrypoint não declarado no manifesto do FinSight: {entrypoint}"
                    )
