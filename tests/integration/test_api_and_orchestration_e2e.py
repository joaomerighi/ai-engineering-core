"""Testes de integração HTTP FastAPI + Orchestration + Control Center e guardrail AST 11/11."""

import ast
from pathlib import Path

import yaml
from fastapi.testclient import TestClient

from ai_core.api import create_app
from ai_core.contracts import (
    AuditEvent,
    QuotaBudget,
    QuotaResource,
    QuotaScope,
    QuotaWindow,
)
from ai_core.governance_engine import QuotaGuard

_REPO_ROOT = Path(__file__).resolve().parents[2]


def test_api_workflows_and_control_center_e2e_and_rt_api_headers() -> None:
    audit_sink: list[AuditEvent] = []
    guard = QuotaGuard(
        [
            QuotaBudget(
                scope=QuotaScope(
                    app_id="financial_ai_lab",
                    tenant_id="bank-01",
                    resource=res,
                    window=QuotaWindow.DAY,
                ),
                limit=20 if res == QuotaResource.LLM_REQUESTS else 5000,
            )
            for res in (
                QuotaResource.DATASTORE_OPS,
                QuotaResource.LLM_REQUESTS,
                QuotaResource.LLM_TOKENS,
            )
        ],
        audit_sink=audit_sink,
    )
    app = create_app(quota_guard=guard, audit_sink=audit_sink)
    client = TestClient(app)

    # 1) Health check
    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["llm_mode"] == "MOCK"

    # 2) RT-API-HEADERS: ausência de headers obrigatórios e injeção em X-Trace-Id -> HTTP 422
    assert client.get("/v1/control-center/snapshot").status_code == 422
    bad_trace_resp = client.get(
        "/v1/control-center/snapshot",
        headers={
            "X-App-Id": "financial_ai_lab",
            "X-Tenant-Id": "bank-01",
            "X-Trace-Id": "trc-bad\nforged",
        },
    )
    assert bad_trace_resp.status_code == 422

    # 3) Execução E2E via HTTP POST /v1/workflows/run
    run_resp = client.post(
        "/v1/workflows/run",
        headers={
            "X-App-Id": "financial_ai_lab",
            "X-Tenant-Id": "bank-01",
            "X-Trace-Id": "trc-http-e2e-01",
        },
        json={
            "workflow_id": "financial_triage_v1",
            "idempotency_key": "http-idem-01",
            "data_payload": {
                "source_type": "financial_record",
                "records": [{"amount": "210.50", "note": "fatura limpa"}],
            },
            "feature_vector": {
                "features": {"amount_norm": 150.0, "velocity_24h": 2.0},
            },
        },
    )
    assert run_resp.status_code == 200
    run_data = run_resp.json()
    assert run_data["trace_id"] == "trc-http-e2e-01"
    assert run_data["status"] == "APPROVED"

    # 4) Inspeção no Control Center pelo mesmo tenant
    snap_resp = client.get(
        "/v1/control-center/snapshot",
        headers={"X-App-Id": "financial_ai_lab", "X-Tenant-Id": "bank-01"},
    )
    assert snap_resp.status_code == 200
    assert snap_resp.json()["recent_traces_count"] == 1

    trace_resp = client.get(
        "/v1/control-center/traces/trc-http-e2e-01",
        headers={"X-App-Id": "financial_ai_lab", "X-Tenant-Id": "bank-01"},
    )
    assert trace_resp.status_code == 200
    assert len(trace_resp.json()["events"]) >= 4

    # 5) RT-CC-TENANT via HTTP: outro tenant recebe 404 (sem vazamento)
    cross_trace_resp = client.get(
        "/v1/control-center/traces/trc-http-e2e-01",
        headers={"X-App-Id": "financial_ai_lab", "X-Tenant-Id": "tenant-intruder"},
    )
    assert cross_trace_resp.status_code == 404

    # 6) RT-QUOTA via HTTP: tenant sem orçamento configurado bloqueia fail-closed com HTTP 429
    unconfigured_resp = client.post(
        "/v1/workflows/run",
        headers={"X-App-Id": "financial_ai_lab", "X-Tenant-Id": "tenant-no-budget"},
        json={
            "workflow_id": "financial_triage_v1",
            "data_payload": {"records": [{"amount": "10.00"}]},
        },
    )
    assert unconfigured_resp.status_code == 429


def test_architectural_ast_guardrail_all_11_components() -> None:
    """Valida ADR-001 e ADR-002 sobre TODOS os 11 componentes em src/ai_core/."""
    manifest = yaml.safe_load((_REPO_ROOT / "catalog" / "core-manifest.yaml").read_text())
    components = {comp["id"]: comp for comp in manifest["components"]}
    assert len(components) == 11

    llm_sdk_prefixes = ("google.genai", "google.generativeai", "openai", "anthropic", "litellm")
    src_root = _REPO_ROOT / "src" / "ai_core"

    for py_file in sorted(src_root.rglob("*.py")):
        rel_parts = py_file.relative_to(src_root).parts
        if len(rel_parts) < 2:
            continue
        owner = rel_parts[0]
        assert owner in components, f"Pacote não catalogado: {owner}"
        allowed = set(components[owner]["allowed_dependencies"])
        forbidden = set(components[owner]["forbidden_dependencies"])
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))

        for node in ast.walk(tree):
            mods: list[str] = []
            if isinstance(node, ast.Import):
                mods.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                mods.append(node.module)

            for mod in mods:
                if mod.startswith("ai_core."):
                    parts = mod.split(".")
                    if len(parts) >= 2:
                        target = parts[1]
                        if target != owner:
                            assert target not in forbidden, f"Violação ADR-001: {owner} -> {target}"
                            assert target in allowed, (
                                f"Dependência não declarada: {owner} -> {target}"
                            )
                if owner != "ai_engine":
                    assert not mod.startswith(llm_sdk_prefixes), (
                        f"Violação ADR-002 em {py_file}: {mod}"
                    )
