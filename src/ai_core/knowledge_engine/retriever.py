"""Recuperação determinística com citações literais, abstenção e isolamento multi-tenant."""

import re
from typing import Any

from pydantic import BaseModel, Field

from ai_core.ai_engine import ModelGateway
from ai_core.contracts import (
    AuditEvent,
    AuditOutcome,
    CitationSource,
    DataSourceType,
    DocumentChunk,
    ExecutionContext,
    ExtractedDocument,
    KnowledgeAnswer,
    KnowledgeQuery,
    KnowledgeRetrievalError,
    MaskingReport,
    ModelInferenceRequest,
    NormalizedDataContract,
    PromptSpec,
)
from ai_core.governance_engine import (
    assert_tenant_scope,
    emit_audit_event,
    get_execution_context,
    get_logger,
)
from ai_core.knowledge_engine.chunker import ChunkingConfig, chunk_document
from ai_core.knowledge_engine.store import InMemoryKnowledgeStore, KnowledgeIndexStore

_TOKEN_RE = re.compile(r"[a-zA-Z0-9À-ÿ]{2,}")
_STOPWORDS: frozenset[str] = frozenset(
    {
        "de",
        "da",
        "do",
        "das",
        "dos",
        "em",
        "no",
        "na",
        "nos",
        "nas",
        "para",
        "por",
        "com",
        "sem",
        "que",
        "qual",
        "quais",
        "como",
        "the",
        "and",
        "for",
        "with",
        "what",
    }
)


class _GroundedSynthesisOutput(BaseModel):
    answer: str = Field(..., min_length=2)
    cited_chunk_ids: list[str] = Field(..., min_length=1)
    confidence: float = Field(..., ge=0.0, le=1.0)


def _tokenize(text: str) -> list[str]:
    return [tok for tok in _TOKEN_RE.findall(text.lower()) if tok not in _STOPWORDS]


def _score_chunk(query_tokens: list[str], chunk_text: str) -> float:
    if not query_tokens:
        return 0.0
    chunk_tokens = set(_tokenize(chunk_text))
    if not chunk_tokens:
        return 0.0
    unique_query = set(query_tokens)
    overlap = unique_query & chunk_tokens
    if not overlap:
        return 0.0
    coverage = len(overlap) / len(unique_query)
    # Bônus leve por correspondência exata de termos raros/longos limitado a 1.0
    return round(min(1.0, coverage), 4)


def _extract_literal_excerpt(chunk_text: str, query_tokens: list[str], max_len: int = 180) -> str:
    """Extrai trecho literal garantidamente contido em chunk_text."""
    if len(chunk_text) <= max_len:
        return chunk_text
    lowered = chunk_text.lower()
    first_pos = len(chunk_text)
    for tok in query_tokens:
        pos = lowered.find(tok)
        if pos != -1 and pos < first_pos:
            first_pos = pos
    if first_pos == len(chunk_text):
        return chunk_text[:max_len].strip()
    start = max(0, first_pos - 40)
    end = min(len(chunk_text), start + max_len)
    return chunk_text[start:end].strip() or chunk_text[:max_len].strip()


class KnowledgeEngine:
    """Indexa e recupera evidências com proveniência obrigatória e isolamento por tenant."""

    def __init__(
        self,
        *,
        store: KnowledgeIndexStore | None = None,
        chunking_config: ChunkingConfig | None = None,
        model_gateway: ModelGateway | None = None,
        logger: Any | None = None,
        audit_sink: list[AuditEvent] | None = None,
    ) -> None:
        self._store: KnowledgeIndexStore = store if store is not None else InMemoryKnowledgeStore()
        self._chunking_config = chunking_config if chunking_config is not None else ChunkingConfig()
        self._model_gateway = model_gateway
        self._logger = logger if logger is not None else get_logger("knowledge_engine")
        self._audit_sink = audit_sink

    def _record_audit(self, event: AuditEvent) -> None:
        if self._audit_sink is not None:
            self._audit_sink.append(event)
        emit_audit_event(self._logger, event)

    def index_document(
        self,
        doc: ExtractedDocument,
        *,
        context: ExecutionContext | None = None,
    ) -> list[DocumentChunk]:
        """Valida escopo multi-tenant, cria chunks determinísticos e indexa no namespace."""
        ctx = context if context is not None else get_execution_context()
        assert_tenant_scope(doc.app_id, doc.tenant_id, context=ctx)

        chunks = chunk_document(doc, config=self._chunking_config)
        self._store.upsert_chunks(ctx.app_id, ctx.tenant_id, chunks)

        self._record_audit(
            AuditEvent(
                event_type="knowledge_indexed",
                app_id=ctx.app_id,
                tenant_id=ctx.tenant_id,
                trace_id=ctx.trace_id,
                component="knowledge_engine.indexer",
                outcome=AuditOutcome.ALLOWED,
                reason=f"Documento '{doc.doc_id}' indexado ({len(chunks)} chunks).",
                metadata={
                    "doc_id": doc.doc_id,
                    "chunk_count": len(chunks),
                    "content_sha256": doc.content_sha256,
                },
            )
        )
        return chunks

    def query(
        self,
        request: KnowledgeQuery,
        *,
        context: ExecutionContext | None = None,
    ) -> KnowledgeAnswer:
        """Recupera evidências do namespace (app_id, tenant_id) com citação ou abstenção."""
        ctx = context if context is not None else get_execution_context()
        query_tokens = _tokenize(request.query_text)
        scoped_chunks = self._store.list_chunks(ctx.app_id, ctx.tenant_id)

        scored: list[tuple[float, DocumentChunk]] = []
        for chunk in scoped_chunks:
            if chunk.app_id != ctx.app_id or chunk.tenant_id != ctx.tenant_id:
                continue
            score = _score_chunk(query_tokens, chunk.text)
            if score >= request.min_score and score > 0.0:
                scored.append((score, chunk))

        scored.sort(key=lambda item: (-item[0], item[1].chunk_id))
        top_hits = scored[: request.top_k]

        if not top_hits:
            reason = "Nenhuma evidência suficiente encontrada no escopo do tenant."
            answer = KnowledgeAnswer(
                app_id=ctx.app_id,
                tenant_id=ctx.tenant_id,
                trace_id=ctx.trace_id,
                query_text=request.query_text,
                grounded=False,
                answer_text="",
                citations=[],
                abstention_reason=reason,
                simulated=True,
            )
            self._record_audit(
                AuditEvent(
                    event_type="knowledge_query",
                    app_id=ctx.app_id,
                    tenant_id=ctx.tenant_id,
                    trace_id=ctx.trace_id,
                    component="knowledge_engine.retriever",
                    outcome=AuditOutcome.ALLOWED,
                    reason="Abstenção explícita: zero evidências acima de min_score.",
                    metadata={
                        "grounded": False,
                        "citations_count": 0,
                        "scoped_pool_size": len(scoped_chunks),
                    },
                )
            )
            return answer

        citations = [
            CitationSource(
                doc_id=chunk.doc_id,
                chunk_id=chunk.chunk_id,
                filename=chunk.filename,
                section_title=chunk.section_title,
                excerpt=_extract_literal_excerpt(chunk.text, query_tokens),
                score=score,
            )
            for score, chunk in top_hits
        ]

        if not request.synthesize_with_ai:
            extractive_text = " | ".join(
                f"[{cit.doc_id}/{cit.chunk_id}] {cit.excerpt}" for cit in citations
            )
            answer = KnowledgeAnswer(
                app_id=ctx.app_id,
                tenant_id=ctx.tenant_id,
                trace_id=ctx.trace_id,
                query_text=request.query_text,
                grounded=True,
                answer_text=extractive_text,
                citations=citations,
                abstention_reason=None,
                simulated=True,
            )
            self._record_audit(
                AuditEvent(
                    event_type="knowledge_query",
                    app_id=ctx.app_id,
                    tenant_id=ctx.tenant_id,
                    trace_id=ctx.trace_id,
                    component="knowledge_engine.retriever",
                    outcome=AuditOutcome.ALLOWED,
                    reason=f"Recuperação extrativa concluída ({len(citations)} citações).",
                    metadata={
                        "grounded": True,
                        "citations_count": len(citations),
                        "synthesized_with_ai": False,
                    },
                )
            )
            return answer

        if self._model_gateway is None:
            raise KnowledgeRetrievalError(
                "synthesize_with_ai=True exige ModelGateway configurado (fail-closed).",
                details={"trace_id": ctx.trace_id},
            )

        prompt = request.prompt_spec or PromptSpec(
            prompt_id="knowledge.grounded_synthesis",
            prompt_version="1.0.0",
            system_instruction=(
                "Responda apenas com base nas citações fornecidas e informe cited_chunk_ids."
            ),
            user_template=f"Pergunta: {request.query_text}",
        )
        sanitized_evidence = NormalizedDataContract(
            app_id=ctx.app_id,
            tenant_id=ctx.tenant_id,
            trace_id=ctx.trace_id,
            source_type=DataSourceType.TEXT,
            schema_version="1.0",
            payload_sha256=top_hits[0][1].chunk_sha256,
            normalized_records=[
                {
                    "doc_id": cit.doc_id,
                    "chunk_id": cit.chunk_id,
                    "excerpt": cit.excerpt,
                    "score": cit.score,
                }
                for cit in citations
            ],
            masking_report=MaskingReport(masked_fields_count=0, masking_applied=False),
        )
        candidate = self._model_gateway.invoke(
            ModelInferenceRequest(
                prompt=prompt,
                sanitized_payload=sanitized_evidence,
                output_schema_name="_GroundedSynthesisOutput",
                estimated_tokens=128,
            ),
            _GroundedSynthesisOutput,
            context=ctx,
        )

        valid_chunk_ids = {cit.chunk_id for cit in citations}
        cited_ids = [str(cid) for cid in candidate.parsed_output.get("cited_chunk_ids", [])]
        if not cited_ids or not set(cited_ids).issubset(valid_chunk_ids):
            reason = (
                "Síntese rejeitada (fail-closed): modelo citou chunk_id inexistente no contexto."
            )
            self._record_audit(
                AuditEvent(
                    event_type="knowledge_query",
                    app_id=ctx.app_id,
                    tenant_id=ctx.tenant_id,
                    trace_id=ctx.trace_id,
                    component="knowledge_engine.retriever",
                    outcome=AuditOutcome.ERROR,
                    reason=reason,
                    metadata={
                        "cited_chunk_ids": cited_ids,
                        "valid_chunk_ids": sorted(valid_chunk_ids),
                    },
                )
            )
            raise KnowledgeRetrievalError(
                reason,
                details={
                    "trace_id": ctx.trace_id,
                    "cited_chunk_ids": cited_ids,
                    "valid_chunk_ids": sorted(valid_chunk_ids),
                },
            )

        filtered_citations = [cit for cit in citations if cit.chunk_id in set(cited_ids)]
        answer = KnowledgeAnswer(
            app_id=ctx.app_id,
            tenant_id=ctx.tenant_id,
            trace_id=ctx.trace_id,
            query_text=request.query_text,
            grounded=True,
            answer_text=str(candidate.parsed_output["answer"]),
            citations=filtered_citations,
            abstention_reason=None,
            simulated=candidate.usage.simulated,
        )
        self._record_audit(
            AuditEvent(
                event_type="knowledge_query",
                app_id=ctx.app_id,
                tenant_id=ctx.tenant_id,
                trace_id=ctx.trace_id,
                component="knowledge_engine.retriever",
                outcome=AuditOutcome.ALLOWED,
                reason=f"Síntese grounded concluída ({len(filtered_citations)} citações).",
                metadata={
                    "grounded": True,
                    "citations_count": len(filtered_citations),
                    "synthesized_with_ai": True,
                    "simulated": candidate.usage.simulated,
                },
            )
        )
        return answer


__all__ = ["KnowledgeEngine"]
