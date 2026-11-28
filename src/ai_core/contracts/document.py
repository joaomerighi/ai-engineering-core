"""Contratos imutáveis de ingestão e extração documental do document_engine."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class DocumentFormat(StrEnum):
    """Formatos documentais suportados pelo document_engine."""

    TXT = "txt"
    MARKDOWN = "markdown"
    CSV = "csv"
    JSON = "json"
    PDF = "pdf"


class DocumentInput(BaseModel):
    """Entrada bruta submetida ao document_engine."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        str_strip_whitespace=True,
    )

    doc_id: str | None = Field(default=None, min_length=2, max_length=128)
    filename: str = Field(..., min_length=1, max_length=255)
    format: DocumentFormat
    raw_content: str | bytes
    expected_fields: tuple[str, ...] = ()
    metadata: dict[str, str] = Field(default_factory=dict)


class DocumentQualityIssue(BaseModel):
    """Achado determinístico de qualidade ou inconsistência estrutural no documento."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    code: Literal[
        "missing_field",
        "inconsistent_columns",
        "empty_section",
        "truncated_or_malformed",
    ]
    severity: Literal["warn", "error"]
    location: str = Field(..., min_length=1, max_length=128)
    message: str = Field(..., min_length=1, max_length=512)


class ExtractedDocument(BaseModel):
    """Documento extraído de forma determinística e auditável pelo document_engine."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    app_id: str = Field(..., min_length=2, max_length=64)
    tenant_id: str = Field(..., min_length=2, max_length=64)
    trace_id: str = Field(..., min_length=4, max_length=128)
    doc_id: str = Field(..., min_length=2, max_length=128)
    filename: str = Field(..., min_length=1, max_length=255)
    format: DocumentFormat
    content_sha256: str = Field(..., min_length=64, max_length=64)
    normalized_text: str
    extracted_tables: list[dict[str, Any]] = Field(default_factory=list)
    sections: list[str] = Field(default_factory=list)
    quality_issues: list[DocumentQualityIssue] = Field(default_factory=list)
    page_count: int = Field(default=1, ge=1)
    char_count: int = Field(..., ge=0)
    extracted_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


__all__ = [
    "DocumentFormat",
    "DocumentInput",
    "DocumentQualityIssue",
    "ExtractedDocument",
]
