"""Decision Engine — Regras determinísticas, cálculos em Decimal e políticas HITL."""

from ai_core.decision_engine.evaluator import DecisionEngine, compute_deterministic_metrics
from ai_core.decision_engine.rules import (
    DEFAULT_RULES,
    AntiBypassPromptInjectionRule,
    BlockedCategoryRule,
    ConfidenceThresholdRule,
    DeterministicRule,
    FinancialAmountRule,
    HitlCategoryRule,
    PiiMaskingHitlRule,
)

__all__ = [
    "AntiBypassPromptInjectionRule",
    "BlockedCategoryRule",
    "ConfidenceThresholdRule",
    "DEFAULT_RULES",
    "DecisionEngine",
    "DeterministicRule",
    "FinancialAmountRule",
    "HitlCategoryRule",
    "PiiMaskingHitlRule",
    "compute_deterministic_metrics",
]
