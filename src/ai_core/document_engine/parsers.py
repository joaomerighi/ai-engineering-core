"""Parsers determinísticos offline para TXT, Markdown, CSV, JSON e PDF."""

import csv
import io
import json
import re
import zlib
from dataclasses import dataclass
from typing import Any, Protocol

from ai_core.contracts import DocumentExtractionError, DocumentQualityIssue

_SAFE_TEXT_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
_MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_PDF_PAGE_RE = re.compile(rb"/Type\s*/Page(?![sS])")
_PDF_STREAM_RE = re.compile(rb"stream\r?\n(.*?)\r?\nendstream", re.DOTALL)
_PDF_TEXT_LITERAL_RE = re.compile(rb"\((?:\\.|[^\\)])*\)\s*(?:Tj|'|\"|TJ)?")


@dataclass(frozen=True, slots=True)
class ParsedDocumentParts:
    """Resultado intermediário da extração determinística de um formato."""

    normalized_text: str
    extracted_tables: list[dict[str, Any]]
    sections: list[str]
    quality_issues: list[DocumentQualityIssue]
    page_count: int = 1


class PdfTextExtractor(Protocol):
    """Protocolo para extratores locais/offline de PDF sem serviços pagos."""

    def extract_text(self, raw_bytes: bytes) -> tuple[str, int]:
        """Extrai texto normalizado e contagem de páginas a partir de bytes PDF."""


def sanitize_document_text(text: str) -> str:
    """Normaliza quebras de linha e remove caracteres de controle preservando \\n e \\t."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    normalized = normalized.replace("\u2028", "\n").replace("\u2029", "\n")
    return _SAFE_TEXT_CONTROL_RE.sub("", normalized).strip()


def decode_utf8_strict(raw_content: str | bytes, *, filename: str) -> str:
    """Decodifica conteúdo textual em UTF-8 estrito levantando erro tipado."""
    if isinstance(raw_content, str):
        return raw_content
    try:
        return raw_content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise DocumentExtractionError(
            f"Documento '{filename}' contém bytes UTF-8 inválidos.",
            details={"filename": filename},
        ) from exc


def _unescape_pdf_literal(raw_literal: bytes) -> str:
    inner = raw_literal[1:-1]
    inner = (
        inner.replace(rb"\(", b"(")
        .replace(rb"\)", b")")
        .replace(rb"\\", b"\\")
        .replace(rb"\n", b"\n")
        .replace(rb"\r", b"\n")
        .replace(rb"\t", b"\t")
    )
    return inner.decode("latin-1", errors="ignore")


class SafeOfflinePdfExtractor:
    """Extrator determinístico offline para PDFs simples sem dependências externas ou rede."""

    def extract_text(self, raw_bytes: bytes) -> tuple[str, int]:
        if not raw_bytes.startswith(b"%PDF-"):
            raise DocumentExtractionError("Cabeçalho '%PDF-' ausente: arquivo PDF inválido.")

        page_matches = len(_PDF_PAGE_RE.findall(raw_bytes))
        page_count = max(1, page_matches)

        buffers: list[bytes] = [raw_bytes]
        for match in _PDF_STREAM_RE.finditer(raw_bytes):
            stream_bytes = match.group(1)
            try:
                buffers.append(zlib.decompress(stream_bytes))
            except zlib.error:
                buffers.append(stream_bytes)

        extracted_tokens: list[str] = []
        for buf in buffers:
            for lit_match in _PDF_TEXT_LITERAL_RE.finditer(buf):
                raw_op = lit_match.group(0)
                paren_end = raw_op.rfind(b")")
                if paren_end > 0:
                    token = _unescape_pdf_literal(raw_op[: paren_end + 1]).strip()
                    if token:
                        extracted_tokens.append(token)

        text = sanitize_document_text("\n".join(extracted_tokens))
        if not text:
            raise DocumentExtractionError(
                "Nenhum texto extraível encontrado no PDF em modo offline (fail-closed)."
            )
        return text, page_count


def parse_txt_or_markdown(
    raw_content: str | bytes,
    *,
    filename: str,
    is_markdown: bool,
) -> ParsedDocumentParts:
    """Extrai texto normalizado, seções Markdown e detecta seções vazias."""
    decoded = decode_utf8_strict(raw_content, filename=filename)
    normalized = sanitize_document_text(decoded)
    if not normalized:
        raise DocumentExtractionError(
            f"Documento '{filename}' está vazio após normalização.",
            details={"filename": filename},
        )

    sections: list[str] = []
    issues: list[DocumentQualityIssue] = []

    if is_markdown:
        lines = normalized.split("\n")
        current_heading: str | None = None
        current_body_lines = 0
        for line in lines:
            heading_match = _MD_HEADING_RE.match(line.strip())
            if heading_match:
                if current_heading is not None and current_body_lines == 0:
                    issues.append(
                        DocumentQualityIssue(
                            code="empty_section",
                            severity="warn",
                            location=f"section:{current_heading}",
                            message=f"Seção Markdown '{current_heading}' sem conteúdo.",
                        )
                    )
                current_heading = heading_match.group(2).strip()
                sections.append(current_heading)
                current_body_lines = 0
            elif line.strip() and current_heading is not None:
                current_body_lines += 1

        if current_heading is not None and current_body_lines == 0:
            issues.append(
                DocumentQualityIssue(
                    code="empty_section",
                    severity="warn",
                    location=f"section:{current_heading}",
                    message=f"Seção Markdown '{current_heading}' sem conteúdo.",
                )
            )

    return ParsedDocumentParts(
        normalized_text=normalized,
        extracted_tables=[],
        sections=sections,
        quality_issues=issues,
    )


def parse_csv_document(
    raw_content: str | bytes,
    *,
    filename: str,
    expected_fields: tuple[str, ...],
    max_rows: int,
) -> ParsedDocumentParts:
    """Extrai linhas CSV validando cabeçalho, colunas inconsistentes e campos ausentes."""
    decoded = sanitize_document_text(decode_utf8_strict(raw_content, filename=filename))
    if not decoded:
        raise DocumentExtractionError(
            f"CSV '{filename}' está vazio.",
            details={"filename": filename},
        )

    rows = list(csv.reader(io.StringIO(decoded)))
    if not rows:
        raise DocumentExtractionError(
            f"CSV '{filename}' não contém linhas válidas.",
            details={"filename": filename},
        )

    headers = [h.strip() for h in rows[0]]
    if not any(headers):
        raise DocumentExtractionError(
            f"CSV '{filename}' possui cabeçalho vazio.",
            details={"filename": filename},
        )

    data_rows = rows[1:]
    if len(data_rows) > max_rows:
        raise DocumentExtractionError(
            f"CSV '{filename}' excede o limite de {max_rows} linhas.",
            details={"filename": filename, "row_count": len(data_rows)},
        )

    issues: list[DocumentQualityIssue] = []
    missing_expected = [f for f in expected_fields if f not in headers]
    for field_name in missing_expected:
        issues.append(
            DocumentQualityIssue(
                code="missing_field",
                severity="error",
                location="header",
                message=f"Campo esperado '{field_name}' ausente no cabeçalho CSV.",
            )
        )

    tables: list[dict[str, Any]] = []
    text_lines: list[str] = [" | ".join(headers)]
    expected_set = set(expected_fields)

    for row_idx, row in enumerate(data_rows, start=2):
        if len(row) != len(headers):
            issues.append(
                DocumentQualityIssue(
                    code="inconsistent_columns",
                    severity="error",
                    location=f"row:{row_idx}",
                    message=(
                        f"Linha {row_idx} possui {len(row)} colunas; esperado {len(headers)}."
                    ),
                )
            )
        row_dict: dict[str, Any] = {}
        for col_idx, header in enumerate(headers):
            cell_val = row[col_idx].strip() if col_idx < len(row) else ""
            row_dict[header] = cell_val
            if header in expected_set and not cell_val:
                issues.append(
                    DocumentQualityIssue(
                        code="missing_field",
                        severity="warn",
                        location=f"row:{row_idx}:col:{header}",
                        message=f"Valor ausente para campo esperado '{header}' na linha {row_idx}.",
                    )
                )
        tables.append(row_dict)
        text_lines.append(" | ".join(f"{k}={v}" for k, v in row_dict.items()))

    return ParsedDocumentParts(
        normalized_text="\n".join(text_lines),
        extracted_tables=tables,
        sections=["csv_table"],
        quality_issues=issues,
    )


def _reject_invalid_json_constant(constant: str) -> Any:
    raise ValueError(f"Constante JSON não permitida: {constant}")


def parse_json_document(
    raw_content: str | bytes,
    *,
    filename: str,
    expected_fields: tuple[str, ...],
) -> ParsedDocumentParts:
    """Extrai JSON estrito verificando campos esperados e gerando texto canônico."""
    decoded = sanitize_document_text(decode_utf8_strict(raw_content, filename=filename))
    if not decoded:
        raise DocumentExtractionError(
            f"JSON '{filename}' está vazio.",
            details={"filename": filename},
        )
    try:
        parsed = json.loads(decoded, parse_constant=_reject_invalid_json_constant)
    except ValueError as exc:
        raise DocumentExtractionError(
            f"JSON inválido em '{filename}': {exc}",
            details={"filename": filename},
        ) from exc

    records: list[dict[str, Any]]
    if isinstance(parsed, dict):
        records = [parsed]
    elif isinstance(parsed, list) and all(isinstance(item, dict) for item in parsed):
        records = parsed
    else:
        raise DocumentExtractionError(
            f"JSON '{filename}' deve ser objeto ou lista de objetos.",
            details={"filename": filename},
        )

    issues: list[DocumentQualityIssue] = []
    for idx, rec in enumerate(records):
        for field_name in expected_fields:
            val = rec.get(field_name)
            if field_name not in rec or val is None or (isinstance(val, str) and not val.strip()):
                issues.append(
                    DocumentQualityIssue(
                        code="missing_field",
                        severity="warn",
                        location=f"record:{idx}:field:{field_name}",
                        message=f"Campo esperado '{field_name}' ausente ou vazio.",
                    )
                )

    canonical = json.dumps(parsed, sort_keys=True, indent=2, ensure_ascii=False)
    return ParsedDocumentParts(
        normalized_text=canonical,
        extracted_tables=records,
        sections=["json_root"],
        quality_issues=issues,
    )


__all__ = [
    "ParsedDocumentParts",
    "PdfTextExtractor",
    "SafeOfflinePdfExtractor",
    "decode_utf8_strict",
    "parse_csv_document",
    "parse_json_document",
    "parse_txt_or_markdown",
    "sanitize_document_text",
]
