"""Extrator determinístico principal do document_engine."""

import hashlib
from dataclasses import dataclass
from typing import Any

from ai_core.contracts import (
    AuditEvent,
    AuditOutcome,
    DocumentExtractionError,
    DocumentFormat,
    DocumentInput,
    ExecutionContext,
    ExtractedDocument,
)
from ai_core.document_engine.parsers import (
    ParsedDocumentParts,
    PdfTextExtractor,
    SafeOfflinePdfExtractor,
    parse_csv_document,
    parse_json_document,
    parse_txt_or_markdown,
)
from ai_core.governance_engine import emit_audit_event, get_execution_context, get_logger


@dataclass(frozen=True, slots=True)
class DocumentEngineConfig:
    """Limites determinísticos para ingestão documental em memória e CI."""

    max_bytes: int = 512_000
    max_csv_rows: int = 5_000


class DocumentEngine:
    """Executa parsing determinístico offline, hash e inspeção de qualidade documental."""

    def __init__(
        self,
        *,
        config: DocumentEngineConfig | None = None,
        pdf_extractor: PdfTextExtractor | None = None,
        logger: Any | None = None,
        audit_sink: list[AuditEvent] | None = None,
    ) -> None:
        self._config = config if config is not None else DocumentEngineConfig()
        self._pdf_extractor: PdfTextExtractor = (
            pdf_extractor if pdf_extractor is not None else SafeOfflinePdfExtractor()
        )
        self._logger = logger if logger is not None else get_logger("document_engine")
        self._audit_sink = audit_sink

    def extract(
        self,
        doc_input: DocumentInput,
        *,
        context: ExecutionContext | None = None,
    ) -> ExtractedDocument:
        """Extrai e normaliza o documento vinculando-o ao ExecutionContext ativo."""
        ctx = context if context is not None else get_execution_context()

        raw_bytes = (
            doc_input.raw_content.encode("utf-8")
            if isinstance(doc_input.raw_content, str)
            else doc_input.raw_content
        )
        if not raw_bytes:
            raise DocumentExtractionError(
                f"Conteúdo vazio para documento '{doc_input.filename}'.",
                details={"filename": doc_input.filename, "trace_id": ctx.trace_id},
            )
        if len(raw_bytes) > self._config.max_bytes:
            raise DocumentExtractionError(
                f"Documento '{doc_input.filename}' ({len(raw_bytes)} bytes) excede o limite "
                f"({self._config.max_bytes} bytes).",
                details={"filename": doc_input.filename, "trace_id": ctx.trace_id},
            )

        parts: ParsedDocumentParts
        if doc_input.format == DocumentFormat.TXT:
            parts = parse_txt_or_markdown(
                doc_input.raw_content,
                filename=doc_input.filename,
                is_markdown=False,
            )
        elif doc_input.format == DocumentFormat.MARKDOWN:
            parts = parse_txt_or_markdown(
                doc_input.raw_content,
                filename=doc_input.filename,
                is_markdown=True,
            )
        elif doc_input.format == DocumentFormat.CSV:
            parts = parse_csv_document(
                doc_input.raw_content,
                filename=doc_input.filename,
                expected_fields=doc_input.expected_fields,
                max_rows=self._config.max_csv_rows,
            )
        elif doc_input.format == DocumentFormat.JSON:
            parts = parse_json_document(
                doc_input.raw_content,
                filename=doc_input.filename,
                expected_fields=doc_input.expected_fields,
            )
        else:
            pdf_text, page_count = self._pdf_extractor.extract_text(raw_bytes)
            parts = ParsedDocumentParts(
                normalized_text=pdf_text,
                extracted_tables=[],
                sections=["pdf_body"],
                quality_issues=[],
                page_count=page_count,
            )

        content_sha256 = hashlib.sha256(parts.normalized_text.encode("utf-8")).hexdigest()
        resolved_doc_id = (
            doc_input.doc_id if doc_input.doc_id is not None else f"doc-{content_sha256[:16]}"
        )

        extracted = ExtractedDocument(
            app_id=ctx.app_id,
            tenant_id=ctx.tenant_id,
            trace_id=ctx.trace_id,
            doc_id=resolved_doc_id,
            filename=doc_input.filename,
            format=doc_input.format,
            content_sha256=content_sha256,
            normalized_text=parts.normalized_text,
            extracted_tables=parts.extracted_tables,
            sections=parts.sections,
            quality_issues=parts.quality_issues,
            page_count=parts.page_count,
            char_count=len(parts.normalized_text),
        )

        event = AuditEvent(
            event_type="document_extracted",
            app_id=ctx.app_id,
            tenant_id=ctx.tenant_id,
            trace_id=ctx.trace_id,
            component="document_engine.extractor",
            outcome=AuditOutcome.ALLOWED,
            reason=(
                f"Documento '{doc_input.filename}' extraído "
                f"({doc_input.format.value}, issues={len(parts.quality_issues)})."
            ),
            metadata={
                "doc_id": resolved_doc_id,
                "format": doc_input.format.value,
                "content_sha256": content_sha256,
                "char_count": extracted.char_count,
                "page_count": extracted.page_count,
                "quality_issues_count": len(parts.quality_issues),
            },
        )
        if self._audit_sink is not None:
            self._audit_sink.append(event)
        emit_audit_event(self._logger, event)
        return extracted


__all__ = ["DocumentEngine", "DocumentEngineConfig"]
