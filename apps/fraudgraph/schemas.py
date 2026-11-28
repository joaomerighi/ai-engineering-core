"""Schemas de domínio do piloto FraudGraph (camada fina sobre ai_core.contracts)."""

from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from ai_core.contracts import DecisionStatus

FRAUDGRAPH_APP_ID = "financial_ai_lab"


class FraudGraphPlan(StrEnum):
    """Planos suportados pelo modelo freemium FinOps do FraudGraph."""

    FREE_TIER = "free_tier"
    PRO_TIER = "pro_tier"


class TransactionRecord(BaseModel):
    """Registro individual de transação sintética submetida para análise antifraude."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        str_strip_whitespace=True,
    )

    tx_id: str = Field(..., min_length=2, max_length=64)
    amount: Decimal = Field(..., gt=Decimal("0"))
    canal: str = Field(default="pix", min_length=2, max_length=32)
    category: str = Field(default="p2p_transfer", min_length=2, max_length=64)
    cpf: str | None = Field(default=None, max_length=32)
    chave_pix: str | None = Field(default=None, max_length=128)
    conta_origem: str | None = Field(default=None, max_length=64)
    conta_destino: str | None = Field(default=None, max_length=64)
    email: str | None = Field(default=None, max_length=128)


class FraudGraphAnalysisRequest(BaseModel):
    """Requisição de análise transacional e de anomalias no piloto FraudGraph."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        str_strip_whitespace=True,
    )

    tenant_id: str = Field(..., min_length=2, max_length=64)
    plan: FraudGraphPlan = FraudGraphPlan.FREE_TIER
    transactions: list[TransactionRecord] = Field(..., min_length=1, max_length=100)
    velocity_24h: float = Field(default=2.0, ge=0.0)
    idempotency_key: str | None = Field(default=None, min_length=2, max_length=128)
    trace_id: str | None = Field(default=None, min_length=4, max_length=128)
    rulebook_markdown: str | None = Field(default=None, min_length=5, max_length=16_000)
    rulebook_query: str | None = Field(default=None, min_length=2, max_length=512)


class FraudGraphAnalysisResponse(BaseModel):
    """Resposta consolidada e auditável emitida pelo piloto FraudGraph."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    app_id: str
    tenant_id: str
    trace_id: str
    plan: FraudGraphPlan
    status: DecisionStatus
    requires_human_review: bool
    total_amount_decimal: str
    is_anomaly: bool
    anomaly_score: float = Field(..., ge=0.0, le=1.0)
    idempotent_replay: bool
    citations_count: int = Field(..., ge=0)
    rulebook_grounded: bool | None = None
    audit_events_count: int = Field(..., ge=0)


__all__ = [
    "FRAUDGRAPH_APP_ID",
    "FraudGraphAnalysisRequest",
    "FraudGraphAnalysisResponse",
    "FraudGraphPlan",
    "TransactionRecord",
]
