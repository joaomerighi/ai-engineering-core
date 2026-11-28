"""Testes E2E HTTP, Red-Team (PHI/Tenant/Cota) e guardrail AST do ClinicaKnowledge."""

import ast
import json
from pathlib import Path

import yaml
from apps.clinicaknowledge import (
    CLINICA_APP_ID,
    ClinicaPlan,
    ClinicaProtocolRequest,
    PatientIntakeSynthetic,
    build_clinicaknowledge_workflow_request,
    create_clinicaknowledge_app,
)
from fastapi.testclient import TestClient

from ai_core.contracts import AuditEvent, DocumentFormat

_REPO_ROOT = Path(__file__).resolve().parents[2]

_SYNTHETIC_PHI_SECRETS = (
    "Paciente Sintetico Alpha",
    "123.456.789-00",
    "700000000000001",
    "paciente.sintetico@clinica.local",
    "(11) 96666-5555",
)


def test_clinicaknowledge_http_e2e_rt_phi_rt_tenant_and_rt_quota() -> None:
    audit_sink: list[AuditEvent] = []
    app = create_clinicaknowledge_app(
        {
            "clinica-free": ClinicaPlan.FREE_TIER,
            "clinica-pro": ClinicaPlan.PRO_TIER,
        },
        audit_sink=audit_sink,
    )
    client = TestClient(app)

    # 1) RT-CLINICA-PHI: consulta com PHI sintético no intake -> mascara + citação + HITL
    phi_req = ClinicaProtocolRequest(
        tenant_id="clinica-free",
        plan=ClinicaPlan.FREE_TIER,
        protocol_filename="protocolo_sepse.md",
        protocol_format=DocumentFormat.MARKDOWN,
        protocol_content=(
            "# Protocolo Clinico Sintetico\n"
            "Sinais de alerta com febre persistente exigem triagem medica imediata.\n"
        ),
        clinical_question="Qual a conduta para sinais de alerta com febre persistente?",
        intake=PatientIntakeSynthetic(
            chief_complaint="febre persistente",
            urgency_hint="clinical_triage",
            patient_name="Paciente Sintetico Alpha",
            cpf="123.456.789-00",
            cns="700000000000001",
            email="paciente.sintetico@clinica.local",
            telefone="(11) 96666-5555",
        ),
    )
    resp = client.post(
        "/v1/workflows/run",
        headers={
            "X-App-Id": CLINICA_APP_ID,
            "X-Tenant-Id": "clinica-free",
            "X-Trace-Id": "trc-clinica-phi-01",
        },
        json=build_clinicaknowledge_workflow_request(phi_req).model_dump(mode="json"),
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "REQUIRES_HUMAN_REVIEW"
    assert body["requires_human_review"] is True
    assert body["knowledge_answer"]["grounded"] is True
    assert len(body["knowledge_answer"]["citations"]) >= 1

    serialized_resp = json.dumps(body)
    serialized_audit = json.dumps([ev.model_dump(mode="json") for ev in audit_sink])
    for secret in _SYNTHETIC_PHI_SECRETS:
        assert secret not in serialized_resp
        assert secret not in serialized_audit

    # 2) RT-CLINICA-TENANT: clinica-pro não acessa trace da clinica-free (HTTP 404)
    assert (
        client.get(
            "/v1/control-center/traces/trc-clinica-phi-01",
            headers={"X-App-Id": CLINICA_APP_ID, "X-Tenant-Id": "clinica-free"},
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/v1/control-center/traces/trc-clinica-phi-01",
            headers={"X-App-Id": CLINICA_APP_ID, "X-Tenant-Id": "clinica-pro"},
        ).status_code
        == 404
    )

    # 3) RT-CLINICA-QUOTA: free_tier = 15 req/dia (1 usada + 14 ok -> 16ª bloqueada com HTTP 429)
    # Cada chamada grounded aqui consome 2 LLM_REQUESTS (síntese RAG + triagem), então
    # usamos pergunta administrativa sem grounding? Não: se grounded=False abstém e gasta 0 LLM!
    # Portanto com synthesis grounded gasta 2 req/chamada: 1ª (2) + 6x2 (12) = 14 usadas ->
    # 7ª chamada consome 15ª (synthesis) e estoura na 16ª (triage) -> HTTP 429!
    # Para testar exaustão exata de 15 req, usamos chamadas grounded (2 req) e verificamos 429.
    lookup_req = ClinicaProtocolRequest(
        tenant_id="clinica-free",
        plan=ClinicaPlan.FREE_TIER,
        protocol_filename="guia_admin.md",
        protocol_content="# Agendamento\nRetorno ambulatorial ocorre em ate quinze dias.\n",
        clinical_question="Em quantos dias ocorre o retorno ambulatorial?",
        intent_category="protocol_lookup",
    )
    lookup_payload = build_clinicaknowledge_workflow_request(lookup_req).model_dump(mode="json")

    statuses: list[int] = []
    for idx in range(8):
        r = client.post(
            "/v1/workflows/run",
            headers={
                "X-App-Id": CLINICA_APP_ID,
                "X-Tenant-Id": "clinica-free",
                "X-Trace-Id": f"trc-clinica-q-{idx:02d}",
            },
            json=lookup_payload,
        )
        statuses.append(r.status_code)

    assert 429 in statuses
    assert statuses[0] == 200

    # clinica-pro permanece operacional mesmo após clinica-free atingir o teto.
    pro_resp = client.post(
        "/v1/workflows/run",
        headers={
            "X-App-Id": CLINICA_APP_ID,
            "X-Tenant-Id": "clinica-pro",
            "X-Trace-Id": "trc-clinica-pro-01",
        },
        json=lookup_payload,
    )
    assert pro_resp.status_code == 200
    assert pro_resp.json()["status"] == "APPROVED"


def test_clinicaknowledge_ast_guardrail_zero_core_duplication_or_forbidden_imports() -> None:
    """Garante consumo estrito de interfaces públicas do Core e zero SDK LLM."""
    manifest = yaml.safe_load(
        (_REPO_ROOT / "catalog" / "apps" / "clinicaknowledge-manifest.yaml").read_text(
            encoding="utf-8"
        )
    )
    allowed_core = set(manifest["consumed_core_entrypoints"])
    forbidden_core = set(manifest["forbidden_imports"])
    llm_sdk_prefixes = ("google.genai", "google.generativeai", "openai", "anthropic", "litellm")

    app_root = _REPO_ROOT / "apps" / "clinicaknowledge"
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
                    f"SDK LLM proibido em apps/clinicaknowledge: {mod}"
                )
                if mod.startswith("ai_core."):
                    parts = mod.split(".")
                    entrypoint = f"{parts[0]}.{parts[1]}" if len(parts) >= 2 else mod
                    assert entrypoint not in forbidden_core, (
                        f"Import proibido de motor interno em {py_file}: {entrypoint}"
                    )
                    assert entrypoint in allowed_core, (
                        f"Entrypoint não declarado no manifesto: {entrypoint}"
                    )
