"""Contratos imutáveis de políticas e decisões determinísticas do decision_engine."""

from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DecisionStatus(StrEnum):
    """Estados canônicos emitidos pelo decision_engine (ADR-003)."""

    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    REQUIRES_HUMAN_REVIEW = "REQUIRES_HUMAN_REVIEW"


class RuleSeverity(StrEnum):
    """Severidade de uma regra determinística."""

    INFO = "info"
    WARN = "warn"
    BLOCK = "block"
    HITL = "hitl"


class RuleEvaluation(BaseModel):
    """Resultado individual e auditável de uma regra determinística."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    rule_id: str = Field(..., min_length=2, max_length=128)
    passed: bool
    severity: RuleSeverity
    reason: str = Field(..., min_length=1, max_length=512)


class DecisionPolicy(BaseModel):
    """Parâmetros determinísticos de avaliação para um Product Lab / fluxo."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    policy_id: str = Field(default="default-policy", min_length=2, max_length=128)
    min_confidence_for_auto_approve: float = Field(default=0.80, ge=0.0, le=1.0)
    require_hitl_on_pii_masked: bool = True
    amount_hitl_threshold: Decimal | None = Field(default=None, ge=Decimal("0"))
    max_allowed_amount: Decimal | None = Field(default=None, ge=Decimal("0"))
    blocked_categories: tuple[str, ...] = ()
    hitl_categories: tuple[str, ...] = ()


class AuditedDecisionContract(BaseModel):
    """Decisão final determinística e rastreável emitida pelo decision_engine."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: DecisionStatus
    app_id: str = Field(..., min_length=2, max_length=64)
    tenant_id: str = Field(..., min_length=2, max_length=64)
    trace_id: str = Field(..., min_length=4, max_length=128)
    policy_id: str = Field(..., min_length=2, max_length=128)
    requires_human_review: bool
    confidence_evaluated: float = Field(..., ge=0.0, le=1.0)
    rule_evaluations: list[RuleEvaluation]
    calculated_metrics: dict[str, str] = Field(default_factory=dict)
    candidate_snapshot: dict[str, Any] = Field(default_factory=dict)
    decided_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


__all__ = [
    "AuditedDecisionContract",
    "DecisionPolicy",
    "DecisionStatus",
    "RuleEvaluation",
    "RuleSeverity",
]
