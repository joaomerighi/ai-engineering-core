"""Contratos imutáveis de catálogo, cotas e auditoria do control_center."""

from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field

from ai_core.contracts.audit import AuditEvent


class ComponentCatalogEntry(BaseModel):
    """Visão resumida de um componente catalogado em core-manifest.yaml."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=128)
    layer: str = Field(..., min_length=2, max_length=64)
    status: str = Field(..., min_length=2, max_length=32)
    determinism_profile: str = Field(..., min_length=2, max_length=64)
    uses_llm: bool


class QuotaSnapshotEntry(BaseModel):
    """Saldo restante de cota para um recurso dentro do (app_id, tenant_id) ativo."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    resource: str = Field(..., min_length=2, max_length=64)
    window: str = Field(..., min_length=2, max_length=32)
    remaining: int = Field(..., ge=0)


class TraceAuditSummary(BaseModel):
    """Trilha de eventos auditáveis de um trace_id restrita ao tenant ativo."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    trace_id: str = Field(..., min_length=4, max_length=128)
    app_id: str = Field(..., min_length=2, max_length=64)
    tenant_id: str = Field(..., min_length=2, max_length=64)
    events: list[AuditEvent]


class ControlCenterSnapshot(BaseModel):
    """Snapshot operacional consolidado pelo control_center."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    project_id: str = Field(..., min_length=2, max_length=64)
    project_version: str = Field(..., min_length=1, max_length=32)
    monthly_budget_usd: float = Field(..., ge=0.0)
    app_id: str = Field(..., min_length=2, max_length=64)
    tenant_id: str = Field(..., min_length=2, max_length=64)
    components: list[ComponentCatalogEntry]
    quotas: list[QuotaSnapshotEntry]
    recent_traces_count: int = Field(..., ge=0)
    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


__all__ = [
    "ComponentCatalogEntry",
    "ControlCenterSnapshot",
    "QuotaSnapshotEntry",
    "TraceAuditSummary",
]
