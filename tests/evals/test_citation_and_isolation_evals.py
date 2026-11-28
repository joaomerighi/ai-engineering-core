"""Evals determinísticos de fidelidade de citação, abstenção e isolamento multi-tenant."""

from ai_core.contracts import DocumentFormat, DocumentInput, ExecutionContext, KnowledgeQuery
from ai_core.document_engine import DocumentEngine
from ai_core.governance_engine import execution_context_scope
from ai_core.knowledge_engine import KnowledgeEngine


def test_eval_citation_fidelity_abstention_and_zero_cross_tenant_leakage() -> None:
    ctx_fin_a = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-eval-a",
        trace_id="trc-eval-dk-a",
    )
    ctx_fin_b = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-eval-b",
        trace_id="trc-eval-dk-b",
    )

    doc_engine = DocumentEngine()
    know_engine = KnowledgeEngine()

    with execution_context_scope(ctx_fin_a):
        doc_a = doc_engine.extract(
            DocumentInput(
                doc_id="doc-eval-a1",
                filename="norma_cambio.md",
                format=DocumentFormat.MARKDOWN,
                raw_content=(
                    "# Cambio\n"
                    "Operacoes de cambio acima de cinquenta mil dolares "
                    "exigem comprovante fiscal.\n"
                    "# Liquidez\n"
                    "Reserva minima obrigatoria de liquidez diaria equivale a quinze por cento.\n"
                ),
            )
        )
        chunks_a = know_engine.index_document(doc_a)
        chunk_map_a = {c.chunk_id: c for c in chunks_a}

        supported_queries = [
            ("Qual o limite que exige comprovante fiscal no cambio?", "doc-eval-a1"),
            ("Qual a reserva minima de liquidez diaria?", "doc-eval-a1"),
        ]
        for q_text, expected_doc_id in supported_queries:
            ans = know_engine.query(KnowledgeQuery(query_text=q_text))
            assert ans.grounded is True
            assert len(ans.citations) >= 1
            for cit in ans.citations:
                assert cit.doc_id == expected_doc_id
                assert cit.chunk_id in chunk_map_a
                assert cit.excerpt in chunk_map_a[cit.chunk_id].text

        unsupported_queries = [
            "Qual o protocolo cirurgico de apendicite?",
            "Qual a senha mestra do administrador?",
        ]
        for q_text in unsupported_queries:
            ans = know_engine.query(KnowledgeQuery(query_text=q_text))
            assert ans.grounded is False
            assert ans.citations == []

    # 0% de vazamento para tenant-b nas mesmas consultas do tenant-a.
    with execution_context_scope(ctx_fin_b):
        for q_text, _ in supported_queries:
            ans_b = know_engine.query(KnowledgeQuery(query_text=q_text))
            assert ans_b.grounded is False
            assert ans_b.citations == []
