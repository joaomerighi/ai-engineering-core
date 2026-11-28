"""Testes unitários e Red-Team (RT-DOC-MALFORMED) do document_engine."""

import io
import json
import zlib

import pytest

from ai_core.contracts import (
    AuditEvent,
    DocumentExtractionError,
    DocumentFormat,
    DocumentInput,
    ExecutionContext,
    MissingExecutionContextError,
)
from ai_core.document_engine import DocumentEngine, DocumentEngineConfig
from ai_core.governance_engine import execution_context_scope, get_logger


def test_document_engine_requires_execution_context() -> None:
    engine = DocumentEngine()
    doc = DocumentInput(
        filename="nota.txt",
        format=DocumentFormat.TXT,
        raw_content="Texto de teste.",
    )
    with pytest.raises(MissingExecutionContextError):
        engine.extract(doc)


def test_document_engine_extracts_txt_and_markdown_with_sections_and_issues() -> None:
    stream = io.StringIO()
    logger = get_logger("document_engine.test", stream=stream)
    audit_sink: list[AuditEvent] = []
    engine = DocumentEngine(logger=logger, audit_sink=audit_sink)
    ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-doc",
        trace_id="trc-doc-md-01",
    )

    md_content = (
        "# Resumo Executivo\r\n"
        "Receita líquida cresceu 12%.\r\n"
        "## Riscos\r\n"
        "## Conclusão\r\n"
        "Operação estável.\r\n"
    )
    doc_in = DocumentInput(
        filename="relatorio.md",
        format=DocumentFormat.MARKDOWN,
        raw_content=md_content,
    )

    with execution_context_scope(ctx):
        ex1 = engine.extract(doc_in)
        ex2 = engine.extract(doc_in)

    assert ex1.content_sha256 == ex2.content_sha256
    assert ex1.doc_id == ex2.doc_id
    assert ex1.sections == ["Resumo Executivo", "Riscos", "Conclusão"]
    assert len(ex1.quality_issues) == 1
    assert ex1.quality_issues[0].code == "empty_section"
    assert "Riscos" in ex1.quality_issues[0].location
    assert len(audit_sink) == 2
    assert json.loads(stream.getvalue().splitlines()[0])["trace_id"] == "trc-doc-md-01"


def test_document_engine_csv_and_json_detect_missing_fields_and_inconsistent_columns() -> None:
    engine = DocumentEngine()
    ctx = ExecutionContext(
        app_id="healthcare_ai_lab",
        tenant_id="clinic-01",
        trace_id="trc-doc-tab-01",
    )

    csv_raw = "patient_id,diagnosis,triage_score\np-01,febre,0.8\np-02,\np-03,tosse,0.5,extra\n"
    json_raw = '[{"patient_id": "p-01", "diagnosis": ""}, {"diagnosis": "cefaleia"}]'

    with execution_context_scope(ctx):
        csv_doc = engine.extract(
            DocumentInput(
                filename="triagem.csv",
                format=DocumentFormat.CSV,
                raw_content=csv_raw,
                expected_fields=("patient_id", "diagnosis", "triage_score"),
            )
        )
        json_doc = engine.extract(
            DocumentInput(
                filename="triagem.json",
                format=DocumentFormat.JSON,
                raw_content=json_raw,
                expected_fields=("patient_id", "diagnosis"),
            )
        )

    csv_codes = {issue.code for issue in csv_doc.quality_issues}
    assert "inconsistent_columns" in csv_codes
    assert "missing_field" in csv_codes
    assert len(csv_doc.extracted_tables) == 3

    json_codes = {issue.code for issue in json_doc.quality_issues}
    assert json_codes == {"missing_field"}
    assert len(json_doc.quality_issues) == 2


def test_document_engine_extracts_offline_pdf_uncompressed_and_flate_stream() -> None:
    engine = DocumentEngine()
    ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-pdf",
        trace_id="trc-doc-pdf-01",
    )
    compressed_stream = zlib.compress(b"BT /F1 12 Tf (Balan\xe7o Auditado 2026) Tj ET")
    pdf_bytes = (
        b"%PDF-1.4\n"
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
        b"2 0 obj << /Type /Pages /Count 1 /Kids [3 0 R] >> endobj\n"
        b"3 0 obj << /Type /Page /Parent 2 0 R >> endobj\n"
        b"4 0 obj << /Filter /FlateDecode >>\nstream\n"
        + compressed_stream
        + b"\nendstream\nendobj\n%%EOF"
    )

    with execution_context_scope(ctx):
        extracted = engine.extract(
            DocumentInput(
                filename="balanco.pdf",
                format=DocumentFormat.PDF,
                raw_content=pdf_bytes,
            )
        )

    assert extracted.page_count == 1
    assert "Auditado 2026" in extracted.normalized_text


@pytest.mark.parametrize(
    ("fmt", "content"),
    [
        (DocumentFormat.TXT, b""),
        (DocumentFormat.TXT, b"\xff\xfe\x00invalid-utf8"),
        (DocumentFormat.JSON, "{broken-json"),
        (DocumentFormat.JSON, '{"amount": NaN}'),
        (DocumentFormat.JSON, "[1, 2, 3]"),
        (DocumentFormat.CSV, "   \n  "),
        (DocumentFormat.PDF, b"NOT-A-PDF-HEADER"),
        (DocumentFormat.PDF, b"%PDF-1.4\n1 0 obj << /Type /Page >> endobj\n%%EOF"),
    ],
)
def test_rt_doc_malformed_fails_closed(fmt: DocumentFormat, content: str | bytes) -> None:
    engine = DocumentEngine(config=DocumentEngineConfig(max_bytes=1024, max_csv_rows=10))
    ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-rt",
        trace_id="trc-rt-doc-01",
    )

    with execution_context_scope(ctx):
        with pytest.raises(DocumentExtractionError):
            engine.extract(
                DocumentInput(
                    filename=f"bad.{fmt.value}",
                    format=fmt,
                    raw_content=content,
                )
            )


def test_rt_doc_malformed_rejects_oversized_document() -> None:
    engine = DocumentEngine(config=DocumentEngineConfig(max_bytes=64))
    ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="tenant-rt",
        trace_id="trc-rt-doc-size",
    )
    with execution_context_scope(ctx):
        with pytest.raises(DocumentExtractionError):
            engine.extract(
                DocumentInput(
                    filename="huge.txt",
                    format=DocumentFormat.TXT,
                    raw_content="A" * 100,
                )
            )
