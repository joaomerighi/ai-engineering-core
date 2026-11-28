"""Testes E2E document_engine -> knowledge_engine e guardrail AST (ADR-001/002)."""

import ast
import io
import json
from pathlib import Path

import yaml

from ai_core.ai_engine import MockModelProvider, ModelGateway, RawModelResponse
from ai_core.contracts import (
    AuditEvent,
    DocumentFormat,
    DocumentInput,
    ExecutionContext,
    KnowledgeQuery,
    LLMMode,
    QuotaBudget,
    QuotaResource,
    QuotaScope,
    QuotaWindow,
)
from ai_core.document_engine import DocumentEngine
from ai_core.governance_engine import QuotaGuard, execution_context_scope, get_logger
from ai_core.knowledge_engine import KnowledgeEngine

_REPO_ROOT = Path(__file__).resolve().parents[2]


def test_document_to_knowledge_e2e_multi_lab_isolation_and_tracing() -> None:
    stream = io.StringIO()
    logger = get_logger("doc_knowledge.e2e", stream=stream)
    audit_sink: list[AuditEvent] = []

    fin_ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="bank-01",
        trace_id="trc-dk-fin-01",
        llm_mode=LLMMode.MOCK,
    )
    hlth_ctx = ExecutionContext(
        app_id="healthcare_ai_lab",
        tenant_id="clinic-01",
        trace_id="trc-dk-hlth-01",
        llm_mode=LLMMode.MOCK,
    )

    guard = QuotaGuard(
        [
            QuotaBudget(
                scope=QuotaScope(
                    app_id=hlth_ctx.app_id,
                    tenant_id=hlth_ctx.tenant_id,
                    resource=res,
                    window=QuotaWindow.DAY,
                ),
                limit=50 if res == QuotaResource.LLM_REQUESTS else 1000,
            )
            for res in (QuotaResource.LLM_REQUESTS, QuotaResource.LLM_TOKENS)
        ],
        logger=logger,
        audit_sink=audit_sink,
    )

    def _mock_grounded(req, _ctx):
        chunk_id = req.sanitized_payload.normalized_records[0]["chunk_id"]
        return RawModelResponse(
            raw_text=json.dumps(
                {
                    "answer": "Triagem cardiologica prioritaria confirmada.",
                    "cited_chunk_ids": [chunk_id],
                    "confidence": 0.94,
                }
            ),
            provider="mock",
            model_name="mock-v1",
            tokens_in=32,
            tokens_out=20,
            latency_ms=1.0,
        )

    gateway = ModelGateway(
        guard,
        providers={LLMMode.MOCK: MockModelProvider(default_handler=_mock_grounded)},
        logger=logger,
        audit_sink=audit_sink,
    )
    doc_engine = DocumentEngine(logger=logger, audit_sink=audit_sink)
    know_engine = KnowledgeEngine(
        model_gateway=gateway,
        logger=logger,
        audit_sink=audit_sink,
    )

    with execution_context_scope(fin_ctx):
        fin_doc = doc_engine.extract(
            DocumentInput(
                doc_id="doc-fin-dre",
                filename="dre.csv",
                format=DocumentFormat.CSV,
                raw_content="conta,valor\nreceita_liquida,500000\n",
                expected_fields=("conta", "valor"),
            )
        )
        know_engine.index_document(fin_doc)
        fin_ans = know_engine.query(KnowledgeQuery(query_text="receita_liquida"))
        assert fin_ans.grounded is True
        assert fin_ans.citations[0].doc_id == "doc-fin-dre"

    with execution_context_scope(hlth_ctx):
        hlth_doc = doc_engine.extract(
            DocumentInput(
                doc_id="doc-hlth-proto",
                filename="triagem.md",
                format=DocumentFormat.MARKDOWN,
                raw_content=(
                    "# Cardiologia\n"
                    "Dor toracica aguda exige triagem cardiologica prioritaria imediata.\n"
                ),
            )
        )
        know_engine.index_document(hlth_doc)
        hlth_ans = know_engine.query(
            KnowledgeQuery(
                query_text="Qual a conduta para triagem cardiologica prioritaria?",
                synthesize_with_ai=True,
            )
        )
        assert hlth_ans.grounded is True
        assert hlth_ans.citations[0].doc_id == "doc-hlth-proto"

        # Consulta financeira executada no contexto clínico não pode retornar DRE financeiro.
        cross_ans = know_engine.query(KnowledgeQuery(query_text="receita_liquida"))
        assert cross_ans.grounded is False

    logs = [json.loads(line) for line in stream.getvalue().splitlines()]
    assert any(entry["trace_id"] == "trc-dk-fin-01" for entry in logs)
    assert any(entry["trace_id"] == "trc-dk-hlth-01" for entry in logs)


def test_architectural_ast_guardrail_for_document_and_knowledge_engines() -> None:
    """Revalida ADR-001 e ADR-002 incluindo document_engine e knowledge_engine."""
    manifest = yaml.safe_load((_REPO_ROOT / "catalog" / "core-manifest.yaml").read_text())
    allowed_by_component: dict[str, set[str]] = {
        comp["id"]: set(comp["allowed_dependencies"]) for comp in manifest["components"]
    }
    forbidden_by_component: dict[str, set[str]] = {
        comp["id"]: set(comp["forbidden_dependencies"]) for comp in manifest["components"]
    }
    llm_sdk_prefixes = ("google.genai", "google.generativeai", "openai", "anthropic", "litellm")

    src_root = _REPO_ROOT / "src" / "ai_core"
    for py_file in sorted(src_root.rglob("*.py")):
        rel_parts = py_file.relative_to(src_root).parts
        if len(rel_parts) < 2:
            continue
        owner = rel_parts[0]
        allowed = allowed_by_component.get(owner, set())
        forbidden = forbidden_by_component.get(owner, set())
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
                                f"Dependência não declarada no manifesto: {owner} -> {target}"
                            )
                if owner != "ai_engine":
                    assert not mod.startswith(llm_sdk_prefixes), (
                        f"Violação ADR-002 em {py_file}: {mod}"
                    )
