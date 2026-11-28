"""Testes unitários e Red-Team (RT-KNOW-TENANT / citações) do knowledge_engine."""

import json

import pytest

from ai_core.ai_engine import MockModelProvider, ModelGateway, RawModelResponse
from ai_core.contracts import (
    AuditEvent,
    AuditOutcome,
    DocumentFormat,
    DocumentInput,
    ExecutionContext,
    KnowledgeQuery,
    KnowledgeRetrievalError,
    LLMMode,
    QuotaBudget,
    QuotaResource,
    QuotaScope,
    QuotaWindow,
    TenantIsolationError,
)
from ai_core.document_engine import DocumentEngine
from ai_core.governance_engine import QuotaGuard, execution_context_scope
from ai_core.knowledge_engine import ChunkingConfig, KnowledgeEngine, chunk_document


def test_knowledge_chunking_is_deterministic_with_offsets_and_sections() -> None:
    ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-k",
        trace_id="trc-know-chunk-01",
    )
    doc_in = DocumentInput(
        doc_id="doc-manual-01",
        filename="manual.md",
        format=DocumentFormat.MARKDOWN,
        raw_content=(
            "# Politica de Credito\n"
            + ("Aprovacao exige analise de fluxo de caixa e margem liquida. " * 6)
            + "\n# Limites\n"
            + ("Operacoes acima de dez mil reais passam por comite humano. " * 5)
        ),
    )

    with execution_context_scope(ctx):
        extracted = DocumentEngine().extract(doc_in)

    cfg = ChunkingConfig(chunk_size=140, chunk_overlap=25)
    c1 = chunk_document(extracted, config=cfg)
    c2 = chunk_document(extracted, config=cfg)

    assert len(c1) >= 3
    assert c1 == c2
    assert c1[0].section_title == "Politica de Credito"
    assert any(ch.section_title == "Limites" for ch in c1)
    for chunk in c1:
        assert chunk.end_offset > chunk.start_offset


def test_knowledge_engine_retrieval_returns_literal_citations_and_abstains_when_unsupported() -> (
    None
):
    ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-k",
        trace_id="trc-know-ret-01",
    )
    doc_engine = DocumentEngine()
    know_engine = KnowledgeEngine()

    with execution_context_scope(ctx):
        extracted = doc_engine.extract(
            DocumentInput(
                doc_id="doc-policy-fin",
                filename="politica.md",
                format=DocumentFormat.MARKDOWN,
                raw_content=(
                    "# Regras Pix\n"
                    "Transferencias noturnas possuem teto deterministico de mil reais.\n"
                ),
            )
        )
        chunks = know_engine.index_document(extracted)

        grounded_ans = know_engine.query(
            KnowledgeQuery(query_text="Qual o teto para transferencias noturnas pix?")
        )
        abstained_ans = know_engine.query(
            KnowledgeQuery(query_text="Qual a dosagem pediatrica de amoxicilina?")
        )

    assert grounded_ans.grounded is True
    assert len(grounded_ans.citations) == 1
    cit = grounded_ans.citations[0]
    assert cit.doc_id == "doc-policy-fin"
    assert cit.excerpt in chunks[0].text

    assert abstained_ans.grounded is False
    assert abstained_ans.citations == []
    assert abstained_ans.abstention_reason is not None


def test_rt_know_tenant_prevents_cross_tenant_and_cross_app_leakage() -> None:
    ctx_fin_a = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-a",
        trace_id="trc-know-a",
    )
    ctx_fin_b = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-b",
        trace_id="trc-know-b",
    )
    ctx_health_a = ExecutionContext(
        app_id="healthcare_ai_lab",
        tenant_id="tenant-a",
        trace_id="trc-know-h",
    )

    doc_engine = DocumentEngine()
    know_engine = KnowledgeEngine()

    with execution_context_scope(ctx_fin_a):
        secret_doc = doc_engine.extract(
            DocumentInput(
                doc_id="doc-secret-a",
                filename="segredo_a.txt",
                format=DocumentFormat.TXT,
                raw_content="Chave operacional confidencial do tenant-a: projeto aurora.",
            )
        )
        know_engine.index_document(secret_doc)

    # Outro tenant do mesmo app não enxerga o documento nem consegue indexar doc de outro tenant.
    with execution_context_scope(ctx_fin_b):
        ans_b = know_engine.query(KnowledgeQuery(query_text="projeto aurora confidencial"))
        assert ans_b.grounded is False
        assert ans_b.citations == []
        with pytest.raises(TenantIsolationError):
            know_engine.index_document(secret_doc)

    # Outro Product Lab com mesmo tenant_id também fica isolado.
    with execution_context_scope(ctx_health_a):
        ans_h = know_engine.query(KnowledgeQuery(query_text="projeto aurora confidencial"))
        assert ans_h.grounded is False
        assert ans_h.citations == []


def test_rt_knowledge_synthesis_validates_citations_and_rejects_hallucinated_chunk_id() -> None:
    ctx = ExecutionContext(
        app_id="healthcare_ai_lab",
        tenant_id="clinic-01",
        trace_id="trc-know-synth-01",
        llm_mode=LLMMode.MOCK,
    )
    guard = QuotaGuard(
        [
            QuotaBudget(
                scope=QuotaScope(
                    app_id=ctx.app_id,
                    tenant_id=ctx.tenant_id,
                    resource=res,
                    window=QuotaWindow.DAY,
                ),
                limit=50 if res == QuotaResource.LLM_REQUESTS else 1000,
            )
            for res in (QuotaResource.LLM_REQUESTS, QuotaResource.LLM_TOKENS)
        ]
    )

    def _valid_synthesis_handler(req, _ctx):
        chunk_id = req.sanitized_payload.normalized_records[0]["chunk_id"]
        return RawModelResponse(
            raw_text=json.dumps(
                {
                    "answer": "Protocolo exige assinatura medica.",
                    "cited_chunk_ids": [chunk_id],
                    "confidence": 0.92,
                }
            ),
            provider="mock",
            model_name="mock-v1",
            tokens_in=30,
            tokens_out=20,
            latency_ms=1.0,
        )

    def _hallucinated_handler(_req, _ctx):
        return RawModelResponse(
            raw_text=json.dumps(
                {
                    "answer": "Resposta inventada.",
                    "cited_chunk_ids": ["chk-inventado-999"],
                    "confidence": 0.99,
                }
            ),
            provider="mock",
            model_name="mock-v1",
            tokens_in=30,
            tokens_out=20,
            latency_ms=1.0,
        )

    with execution_context_scope(ctx):
        doc = DocumentEngine().extract(
            DocumentInput(
                doc_id="doc-clin-01",
                filename="protocolo.txt",
                format=DocumentFormat.TXT,
                raw_content="Protocolo clinico de alta exige assinatura medica obrigatoria.",
            )
        )

        gw_ok = ModelGateway(
            guard,
            providers={LLMMode.MOCK: MockModelProvider(default_handler=_valid_synthesis_handler)},
        )
        know_ok = KnowledgeEngine(model_gateway=gw_ok)
        know_ok.index_document(doc)
        ans_ok = know_ok.query(
            KnowledgeQuery(
                query_text="Quando o protocolo exige assinatura medica?",
                synthesize_with_ai=True,
            )
        )
        assert ans_ok.grounded is True
        assert ans_ok.simulated is True
        assert len(ans_ok.citations) == 1

        audit_sink: list[AuditEvent] = []
        gw_bad = ModelGateway(
            guard,
            providers={LLMMode.MOCK: MockModelProvider(default_handler=_hallucinated_handler)},
        )
        know_bad = KnowledgeEngine(model_gateway=gw_bad, audit_sink=audit_sink)
        know_bad.index_document(doc)
        with pytest.raises(KnowledgeRetrievalError):
            know_bad.query(
                KnowledgeQuery(
                    query_text="Quando o protocolo exige assinatura medica?",
                    synthesize_with_ai=True,
                )
            )
        assert audit_sink[-1].outcome == AuditOutcome.ERROR
