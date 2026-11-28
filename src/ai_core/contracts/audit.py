"""Contratos de eventos de auditoria emitidos pelo Governance Engine."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AuditOutcome(StrEnum):
    """Desfecho de um evento auditável no Core."""

    ALLOWED = "allowed"
    DENIED = "denied"
    ERROR = "error"


class AuditEvent(BaseModel):
    """Registro estruturado de auditoria correlacionado por app_id, tenant_id e trace_id."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        str_strip_whitespace=True,
    )

    event_type: str = Field(..., min_length=2, max_length=128)
    app_id: str = Field(..., min_length=2, max_length=64)
    tenant_id: str = Field(..., min_length=2, max_length=64)
    trace_id: str = Field(..., min_length=4, max_length=128)
    component: str = Field(..., min_length=2, max_length=64)
    outcome: AuditOutcome
    reason: str = Field(..., min_length=1, max_length=512)
    metadata: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


__all__ = [
    "AuditEvent",
    "AuditOutcome",
]
