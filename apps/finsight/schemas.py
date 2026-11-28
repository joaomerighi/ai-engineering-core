"""Schemas de domínio do piloto FinSight (camada fina sobre ai_core.contracts)."""

from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from ai_core.contracts import DecisionStatus

FINSIGHT_APP_ID = "financial_ai_lab"


class FinSightPlan(StrEnum):
    """Planos suportados pelo modelo freemium FinOps do FinSight."""

    FREE_TIER = "free_tier"
    PRO_TIER = "pro_tier"


class ExpenseItem(BaseModel):
    """Item individual de despesa submetido para auditoria e triagem."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        str_strip_whitespace=True,
    )

    description: str = Field(..., min_length=2, max_length=256)
    amount: Decimal = Field(..., gt=Decimal("0"))
    category: str = Field(default="standard", min_length=2, max_length=64)
    cpf: str | None = Field(default=None, max_length=32)
    chave_pix: str | None = Field(default=None, max_length=128)
    email: str | None = Field(default=None, max_length=128)
    conta_bancaria: str | None = Field(default=None, max_length=64)


class FinSightExpenseRequest(BaseModel):
    """Requisição de auditoria de despesas corporativas no piloto FinSight."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        str_strip_whitespace=True,
    )

    tenant_id: str = Field(..., min_length=2, max_length=64)
    plan: FinSightPlan = FinSightPlan.FREE_TIER
    items: list[ExpenseItem] = Field(..., min_length=1, max_length=100)
    idempotency_key: str | None = Field(default=None, min_length=2, max_length=128)
    trace_id: str | None = Field(default=None, min_length=4, max_length=128)
    velocity_24h: float = Field(default=2.0, ge=0.0)
    policy_markdown: str | None = Field(default=None, min_length=5, max_length=16_000)
    policy_query: str | None = Field(default=None, min_length=2, max_length=512)


class FinSightAuditResponse(BaseModel):
    """Resposta consolidada e auditável emitida pelo piloto FinSight."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    app_id: str
    tenant_id: str
    trace_id: str
    plan: FinSightPlan
    status: DecisionStatus
    requires_human_review: bool
    total_amount_decimal: str
    idempotent_replay: bool
    citations_count: int = Field(..., ge=0)
    policy_grounded: bool | None = None
    ml_anomaly_detected: bool
    audit_events_count: int = Field(..., ge=0)


__all__ = [
    "ExpenseItem",
    "FINSIGHT_APP_ID",
    "FinSightAuditResponse",
    "FinSightExpenseRequest",
    "FinSightPlan",
]
