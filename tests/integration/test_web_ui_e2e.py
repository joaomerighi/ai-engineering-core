"""Testes de integração HTTP, Red-Team (Headers/Tenant/PII) e AST do Dashboard Web."""

import ast
import json
from pathlib import Path

import yaml
from fastapi.testclient import TestClient

from ai_core.api import DASHBOARD_PRESETS, create_app
from ai_core.contracts import AuditEvent

_REPO_ROOT = Path(__file__).resolve().parents[2]

_RAW_PRESET_PII_VALUES = (
    "123.456.789-00",
    "pix-sintetico@empresa.example",
    "0001-998877-6",
    "Paciente Sintético Zero",
    "321.654.987-00",
    "700001234567890",
    "987.654.321-00",
    "pix-demo@banco.example",
    "0001-445566-7",
    "0009-887766-5",
)


def test_web_dashboard_serves_html_with_security_headers() -> None:
    client = TestClient(create_app())
    resp = client.get("/")

    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/html")
    assert "default-src 'self'" in resp.headers["content-security-policy"]
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-frame-options"] == "DENY"
    assert resp.headers["referrer-policy"] == "no-referrer"
    for marker in ("Control Center", "FinSight Lab", "ClinicaKnowledge Lab", "FraudGraph Lab"):
        assert marker in resp.text


def test_rt_ui_headers_and_tenant_isolation_on_apps_and_traces() -> None:
    audit_sink: list[AuditEvent] = []
    client = TestClient(create_app(audit_sink=audit_sink))

    # RT-UI-HEADERS: ausência ou log/header injection bloqueados com HTTP 422
    assert client.get("/v1/control-center/apps").status_code == 422
    bad_resp = client.get(
        "/v1/control-center/apps",
        headers={
            "X-App-Id": "financial_ai_lab\nspoof",
            "X-Tenant-Id": "finsight-free",
        },
    )
    assert bad_resp.status_code == 422

    # Isolamento de catálogo por app_id
    fin_apps = client.get(
        "/v1/control-center/apps",
        headers={"X-App-Id": "financial_ai_lab", "X-Tenant-Id": "finsight-free"},
    )
    assert fin_apps.status_code == 200
    assert sorted(a["id"] for a in fin_apps.json()["apps"]) == ["finsight", "fraudgraph"]

    health_apps = client.get(
        "/v1/control-center/apps",
        headers={"X-App-Id": "healthcare_ai_lab", "X-Tenant-Id": "clinica-free"},
    )
    assert health_apps.status_code == 200
    assert [a["id"] for a in health_apps.json()["apps"]] == ["clinicaknowledge"]

    # Executa preset em finsight-free e valida isolamento de trace contra finsight-pro (404)
    clean_preset = DASHBOARD_PRESETS["finsight"][0]
    run_resp = client.post(
        "/v1/workflows/run",
        headers={
            "X-App-Id": "financial_ai_lab",
            "X-Tenant-Id": "finsight-free",
            "X-Trace-Id": "trc-rt-ui-tenant-01",
        },
        json=clean_preset["workflow_request"],
    )
    assert run_resp.status_code == 200

    assert (
        client.get(
            "/v1/control-center/traces/trc-rt-ui-tenant-01",
            headers={"X-App-Id": "financial_ai_lab", "X-Tenant-Id": "finsight-free"},
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/v1/control-center/traces/trc-rt-ui-tenant-01",
            headers={"X-App-Id": "financial_ai_lab", "X-Tenant-Id": "finsight-pro"},
        ).status_code
        == 404
    )


def test_rt_ui_pii_presets_redact_all_sensitive_fields_from_api_and_traces() -> None:
    audit_sink: list[AuditEvent] = []
    client = TestClient(create_app(audit_sink=audit_sink))

    pii_presets = (
        ("finsight", "finsight_pii_hitl", "trc-rt-ui-pii-finsight"),
        ("clinicaknowledge", "clinica_phi_triage_hitl", "trc-rt-ui-pii-clinica"),
        ("fraudgraph", "fraudgraph_pii_accounts_hitl", "trc-rt-ui-pii-fraud"),
    )

    for lab_key, preset_id, trace_id in pii_presets:
        preset = next(p for p in DASHBOARD_PRESETS[lab_key] if p["id"] == preset_id)
        resp = client.post(
            "/v1/workflows/run",
            headers={
                "X-App-Id": preset["app_id"],
                "X-Tenant-Id": preset["default_tenant"],
                "X-Trace-Id": trace_id,
            },
            json=preset["workflow_request"],
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "REQUIRES_HUMAN_REVIEW"
        assert body["requires_human_review"] is True

        trace_resp = client.get(
            f"/v1/control-center/traces/{trace_id}",
            headers={"X-App-Id": preset["app_id"], "X-Tenant-Id": preset["default_tenant"]},
        )
        assert trace_resp.status_code == 200

        serialized = json.dumps(body) + json.dumps(trace_resp.json())
        for secret in _RAW_PRESET_PII_VALUES:
            assert secret not in serialized


def test_api_layer_ast_guardrail_forbids_apps_and_internal_engines() -> None:
    """Garante que src/ai_core/api/* respeita ADR-001/ADR-002 e nunca importa apps.*."""
    manifest = yaml.safe_load(
        (_REPO_ROOT / "catalog" / "core-manifest.yaml").read_text(encoding="utf-8")
    )
    api_spec = next(comp for comp in manifest["components"] if comp["id"] == "api")
    allowed = set(api_spec["allowed_dependencies"])
    forbidden = set(api_spec["forbidden_dependencies"])

    for py_file in sorted((_REPO_ROOT / "src" / "ai_core" / "api").rglob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            mods: list[str] = []
            if isinstance(node, ast.Import):
                mods.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                mods.append(node.module)
            for mod in mods:
                assert not mod.startswith("apps"), f"API não pode acoplar em apps.*: {mod}"
                if mod.startswith("ai_core."):
                    parts = mod.split(".")
                    if len(parts) >= 2 and parts[1] != "api":
                        assert parts[1] not in forbidden
                        assert parts[1] in allowed
