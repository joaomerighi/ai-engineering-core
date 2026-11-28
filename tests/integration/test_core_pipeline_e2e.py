"""Testes de integração ponta-a-ponta e guardrail arquitetural AST (ADR-001 e ADR-002)."""

import ast
import io
import json
from decimal import Decimal
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from ai_core.ai_engine import MockModelProvider, ModelGateway, RawModelResponse
from ai_core.contracts import (
    AuditEvent,
    DataPayloadContract,
    DataSourceType,
    DecisionPolicy,
    DecisionStatus,
    ExecutionContext,
    LLMMode,
    ModelInferenceRequest,
    PromptSpec,
    QuotaBudget,
    QuotaResource,
    QuotaScope,
    QuotaWindow,
)
from ai_core.data_engine import DataEngine
from ai_core.decision_engine import DecisionEngine
from ai_core.governance_engine import QuotaGuard, execution_context_scope, get_logger

_REPO_ROOT = Path(__file__).resolve().parents[2]


class _TriageSchema(BaseModel):
    category: str = Field(..., min_length=2)
    summary: str = Field(..., min_length=2)
    confidence: float = Field(..., ge=0.0, le=1.0)


def test_core_pipeline_e2e_financial_and_healthcare_labs() -> None:
    stream = io.StringIO()
    logger = get_logger("core.e2e", stream=stream)
    audit_sink: list[AuditEvent] = []

    fin_ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="bank-01",
        trace_id="trc-e2e-fin-01",
        llm_mode=LLMMode.MOCK,
    )
    health_ctx = ExecutionContext(
        app_id="healthcare_ai_lab",
        tenant_id="clinic-01",
        trace_id="trc-e2e-hlth-01",
        llm_mode=LLMMode.MOCK,
    )

    guard = QuotaGuard(
        [
            QuotaBudget(
                scope=QuotaScope(
                    app_id=c.app_id,
                    tenant_id=c.tenant_id,
                    resource=res,
                    window=QuotaWindow.DAY,
                ),
                limit=limit,
            )
            for c in (fin_ctx, health_ctx)
            for res, limit in (
                (QuotaResource.DATASTORE_OPS, 10),
                (QuotaResource.LLM_REQUESTS, 10),
                (QuotaResource.LLM_TOKENS, 2000),
            )
        ],
        logger=logger,
        audit_sink=audit_sink,
    )

    data_engine = DataEngine(quota_guard=guard, logger=logger, audit_sink=audit_sink)
    gateway = ModelGateway(
        guard,
        providers={
            LLMMode.MOCK: MockModelProvider(
                handlers={
                    "fin.reconcile": lambda _r, _c: RawModelResponse(
                        raw_text='{"category":"standard","summary":"conciliado","confidence":0.94}',
                        provider="mock",
                        model_name="mock-v1",
                        tokens_in=30,
                        tokens_out=20,
                        latency_ms=1.0,
                    ),
                    "health.triage": lambda _r, _c: RawModelResponse(
                        raw_text='{"category":"clinical_triage","summary":"ok","confidence":0.91}',
                        provider="mock",
                        model_name="mock-v1",
                        tokens_in=35,
                        tokens_out=22,
                        latency_ms=1.0,
                    ),
                }
            )
        },
        logger=logger,
        audit_sink=audit_sink,
    )
    decision_engine = DecisionEngine(logger=logger, audit_sink=audit_sink)

    # 1) Financial AI Lab -> sem PII mascarado, dentro do limite -> APPROVED
    with execution_context_scope(fin_ctx):
        norm_fin = data_engine.process(
            DataPayloadContract(
                source_type=DataSourceType.FINANCIAL_RECORD,
                records=[{"amount": "120.40", "description": "Fatura fornecedor"}],
            )
        )
        cand_fin = gateway.invoke(
            ModelInferenceRequest(
                prompt=PromptSpec(
                    prompt_id="fin.reconcile",
                    prompt_version="1.0",
                    system_instruction="Conciliar.",
                    user_template="Analise.",
                ),
                sanitized_payload=norm_fin,
                output_schema_name="_TriageSchema",
                estimated_tokens=100,
            ),
            _TriageSchema,
        )
        dec_fin = decision_engine.evaluate(
            cand_fin,
            norm_fin,
            DecisionPolicy(
                policy_id="fin-v1",
                min_confidence_for_auto_approve=0.85,
                amount_hitl_threshold=Decimal("1000.00"),
                max_allowed_amount=Decimal("5000.00"),
            ),
        )
    assert dec_fin.status == DecisionStatus.APPROVED
    assert dec_fin.trace_id == "trc-e2e-fin-01"

    # 2) Healthcare AI Lab -> contém CPF + patient_name -> mascarado antes da IA + HITL
    with execution_context_scope(health_ctx):
        norm_hlth = data_engine.process(
            DataPayloadContract(
                source_type=DataSourceType.CLINICAL_INTAKE,
                records=[
                    {
                        "patient_name": "Carlos Paciente",
                        "cpf": "111.222.333-44",
                        "symptom": "febre",
                    }
                ],
            )
        )
        cand_hlth = gateway.invoke(
            ModelInferenceRequest(
                prompt=PromptSpec(
                    prompt_id="health.triage",
                    prompt_version="1.0",
                    system_instruction="Triagem.",
                    user_template="Avalie.",
                ),
                sanitized_payload=norm_hlth,
                output_schema_name="_TriageSchema",
                estimated_tokens=120,
            ),
            _TriageSchema,
        )
        dec_hlth = decision_engine.evaluate(
            cand_hlth,
            norm_hlth,
            DecisionPolicy(
                policy_id="health-v1",
                require_hitl_on_pii_masked=True,
                hitl_categories=("clinical_triage",),
            ),
        )
    assert dec_hlth.status == DecisionStatus.REQUIRES_HUMAN_REVIEW
    assert dec_hlth.requires_human_review is True

    raw_logs = stream.getvalue()
    assert "Carlos Paciente" not in raw_logs
    assert "111.222.333-44" not in raw_logs
    parsed_logs = [json.loads(line) for line in raw_logs.splitlines()]
    assert any(entry["trace_id"] == "trc-e2e-fin-01" for entry in parsed_logs)
    assert any(entry["trace_id"] == "trc-e2e-hlth-01" for entry in parsed_logs)
    gateway_logs = [
        entry for entry in parsed_logs if entry.get("audit_event") == "ai_gateway_invoke"
    ]
    assert len(gateway_logs) == 2
    assert isinstance(gateway_logs[0]["metadata"]["tokens_in"], int)
    assert isinstance(gateway_logs[0]["metadata"]["tokens_out"], int)


def test_architectural_ast_guardrail_adr001_and_adr002() -> None:
    """Garante que nenhum pacote em src/ai_core viola forbidden_dependencies ou ADR-002."""
    manifest = yaml.safe_load((_REPO_ROOT / "catalog" / "core-manifest.yaml").read_text())
    forbidden_by_component: dict[str, set[str]] = {
        comp["id"]: set(comp["forbidden_dependencies"]) for comp in manifest["components"]
    }
    llm_sdk_prefixes = (
        "google.genai",
        "google.generativeai",
        "openai",
        "anthropic",
        "litellm",
    )

    src_root = _REPO_ROOT / "src" / "ai_core"
    for py_file in sorted(src_root.rglob("*.py")):
        rel_parts = py_file.relative_to(src_root).parts
        if len(rel_parts) < 2:
            continue
        owner_component = rel_parts[0]
        forbidden = forbidden_by_component.get(owner_component, set())
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))

        for node in ast.walk(tree):
            imported_modules: list[str] = []
            if isinstance(node, ast.Import):
                imported_modules.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported_modules.append(node.module)

            for mod in imported_modules:
                if mod.startswith("ai_core."):
                    parts = mod.split(".")
                    if len(parts) >= 2:
                        target_component = parts[1]
                        assert target_component not in forbidden, (
                            f"Violação ADR-001 em {py_file}: "
                            f"{owner_component} -> {target_component}"
                        )
                if owner_component != "ai_engine":
                    assert not mod.startswith(llm_sdk_prefixes), (
                        f"Violação ADR-002 em {py_file}: SDK LLM importado fora de ai_engine"
                    )
