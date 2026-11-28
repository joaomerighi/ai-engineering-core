"""Contratos imutáveis de ingestão, normalização e mascaramento LGPD/PII do data_engine."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DataSourceType(StrEnum):
    """Tipos de origem suportados pelo data_engine."""

    TABULAR = "tabular"
    TEXT = "text"
    CLINICAL_INTAKE = "clinical_intake"
    FINANCIAL_RECORD = "financial_record"


class DataPayloadContract(BaseModel):
    """Payload bruto de entrada submetido ao data_engine."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        str_strip_whitespace=True,
    )

    source_type: DataSourceType = DataSourceType.TABULAR
    records: list[dict[str, Any]] = Field(default_factory=list)
    schema_version: str = Field(default="1.0", min_length=1, max_length=32)
    allow_empty: bool = False


class MaskingReport(BaseModel):
    """Resumo auditável de mascaramento LGPD/PII sem expor valores originais."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    masked_fields_count: int = Field(..., ge=0)
    redacted_categories: tuple[str, ...] = ()
    masking_applied: bool = False


class NormalizedDataContract(BaseModel):
    """Saída determinística e pré-mascarada emitida pelo data_engine."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    app_id: str = Field(..., min_length=2, max_length=64)
    tenant_id: str = Field(..., min_length=2, max_length=64)
    trace_id: str = Field(..., min_length=4, max_length=128)
    source_type: DataSourceType
    schema_version: str = Field(..., min_length=1, max_length=32)
    payload_sha256: str = Field(..., min_length=64, max_length=64)
    normalized_records: list[dict[str, Any]] = Field(default_factory=list)
    masking_report: MaskingReport
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


__all__ = [
    "DataPayloadContract",
    "DataSourceType",
    "MaskingReport",
    "NormalizedDataContract",
]
