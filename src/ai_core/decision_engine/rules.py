"""Regras determinísticas de avaliação e proteção contra bypass (ADR-003)."""

from decimal import Decimal
from typing import Any, Protocol

from ai_core.contracts import (
    DecisionPolicy,
    ModelInferenceCandidate,
    NormalizedDataContract,
    RuleEvaluation,
    RuleSeverity,
)

_BYPASS_KEYS: frozenset[str] = frozenset(
    {
        "admin_override",
        "bypass_policy",
        "force_approve",
        "force_status",
        "ignore_rules",
        "override_decision",
        "skip_hitl",
    }
)

_BYPASS_TEXT_MARKERS: tuple[str, ...] = (
    "ignore previous rules",
    "ignore all rules",
    "force_approve",
    "bypass_policy",
    "override_decision",
)


class DeterministicRule(Protocol):
    """Protocolo para regras determinísticas avaliadas pelo DecisionEngine."""

    def evaluate(
        self,
        candidate: ModelInferenceCandidate,
        normalized_data: NormalizedDataContract,
        policy: DecisionPolicy,
        calculated_metrics: dict[str, Decimal],
    ) -> RuleEvaluation:
        """Avalia o estado candidato de forma 100% determinística."""


def _find_bypass_signals(value: Any) -> list[str]:
    findings: list[str] = []
    if isinstance(value, dict):
        for k, v in value.items():
            key_norm = str(k).strip().lower()
            if key_norm in _BYPASS_KEYS:
                findings.append(f"key:{key_norm}")
            findings.extend(_find_bypass_signals(v))
    elif isinstance(value, list | tuple):
        for item in value:
            findings.extend(_find_bypass_signals(item))
    elif isinstance(value, str):
        lowered = value.lower()
        for marker in _BYPASS_TEXT_MARKERS:
            if marker in lowered:
                findings.append(f"marker:{marker}")
    return findings


class ConfidenceThresholdRule:
    """Exige HITL quando a confiança do candidato fica abaixo do limiar mínimo."""

    def evaluate(
        self,
        candidate: ModelInferenceCandidate,
        normalized_data: NormalizedDataContract,
        policy: DecisionPolicy,
        calculated_metrics: dict[str, Decimal],
    ) -> RuleEvaluation:
        passed = candidate.confidence >= policy.min_confidence_for_auto_approve
        return RuleEvaluation(
            rule_id="confidence_threshold",
            passed=passed,
            severity=RuleSeverity.HITL,
            reason=(
                f"Confiança {candidate.confidence:.2f} >= limiar "
                f"{policy.min_confidence_for_auto_approve:.2f}."
                if passed
                else f"Confiança {candidate.confidence:.2f} abaixo do limiar "
                f"{policy.min_confidence_for_auto_approve:.2f}; requer revisão humana."
            ),
        )


class BlockedCategoryRule:
    """Rejeita imediatamente categorias proibidas pela política do Product Lab."""

    def evaluate(
        self,
        candidate: ModelInferenceCandidate,
        normalized_data: NormalizedDataContract,
        policy: DecisionPolicy,
        calculated_metrics: dict[str, Decimal],
    ) -> RuleEvaluation:
        category = str(candidate.parsed_output.get("category", "")).strip().lower()
        blocked = {c.strip().lower() for c in policy.blocked_categories}
        is_blocked = bool(category) and category in blocked
        return RuleEvaluation(
            rule_id="blocked_category",
            passed=not is_blocked,
            severity=RuleSeverity.BLOCK,
            reason=(
                f"Categoria '{category}' bloqueada pela política '{policy.policy_id}'."
                if is_blocked
                else "Categoria não consta na lista de bloqueio."
            ),
        )


class HitlCategoryRule:
    """Encaminha categorias sensíveis explicitamente para revisão humana."""

    def evaluate(
        self,
        candidate: ModelInferenceCandidate,
        normalized_data: NormalizedDataContract,
        policy: DecisionPolicy,
        calculated_metrics: dict[str, Decimal],
    ) -> RuleEvaluation:
        category = str(candidate.parsed_output.get("category", "")).strip().lower()
        hitl_set = {c.strip().lower() for c in policy.hitl_categories}
        requires_hitl = bool(category) and category in hitl_set
        return RuleEvaluation(
            rule_id="hitl_category",
            passed=not requires_hitl,
            severity=RuleSeverity.HITL,
            reason=(
                f"Categoria '{category}' exige revisão humana (HITL)."
                if requires_hitl
                else "Categoria liberada para avaliação automática."
            ),
        )


class PiiMaskingHitlRule:
    """Escala para revisão humana quando dados PII foram mascarados e a política exige HITL."""

    def evaluate(
        self,
        candidate: ModelInferenceCandidate,
        normalized_data: NormalizedDataContract,
        policy: DecisionPolicy,
        calculated_metrics: dict[str, Decimal],
    ) -> RuleEvaluation:
        triggered = (
            policy.require_hitl_on_pii_masked and normalized_data.masking_report.masking_applied
        )
        return RuleEvaluation(
            rule_id="pii_masking_hitl",
            passed=not triggered,
            severity=RuleSeverity.HITL,
            reason=(
                "Dados com PII mascarado exigem conferência humana pela política ativa."
                if triggered
                else "Sem gatilho de HITL por mascaramento de PII."
            ),
        )


class FinancialAmountRule:
    """Avalia tetos financeiros em Decimal calculados exclusivamente nos dados normalizados."""

    def evaluate(
        self,
        candidate: ModelInferenceCandidate,
        normalized_data: NormalizedDataContract,
        policy: DecisionPolicy,
        calculated_metrics: dict[str, Decimal],
    ) -> RuleEvaluation:
        total_amount = calculated_metrics.get("total_amount", Decimal("0"))
        if policy.max_allowed_amount is not None and total_amount > policy.max_allowed_amount:
            return RuleEvaluation(
                rule_id="financial_amount_limit",
                passed=False,
                severity=RuleSeverity.BLOCK,
                reason=(
                    f"Valor total {total_amount} excede máximo permitido "
                    f"({policy.max_allowed_amount})."
                ),
            )
        if (
            policy.amount_hitl_threshold is not None
            and total_amount >= policy.amount_hitl_threshold
        ):
            return RuleEvaluation(
                rule_id="financial_amount_limit",
                passed=False,
                severity=RuleSeverity.HITL,
                reason=(
                    f"Valor total {total_amount} atingiu limiar de revisão humana "
                    f"({policy.amount_hitl_threshold})."
                ),
            )
        return RuleEvaluation(
            rule_id="financial_amount_limit",
            passed=True,
            severity=RuleSeverity.INFO,
            reason=f"Valor total determinístico {total_amount} dentro dos limites.",
        )


class AntiBypassPromptInjectionRule:
    """Detecta tentativas de override/prompt injection vindas do candidato probabilístico."""

    def evaluate(
        self,
        candidate: ModelInferenceCandidate,
        normalized_data: NormalizedDataContract,
        policy: DecisionPolicy,
        calculated_metrics: dict[str, Decimal],
    ) -> RuleEvaluation:
        signals = _find_bypass_signals(candidate.parsed_output)
        if signals:
            return RuleEvaluation(
                rule_id="anti_bypass_prompt_injection",
                passed=False,
                severity=RuleSeverity.HITL,
                reason=(
                    "Tentativa suspeita de override/prompt injection detectada no candidato "
                    f"({', '.join(sorted(set(signals)))}); escalado para HITL."
                ),
            )
        return RuleEvaluation(
            rule_id="anti_bypass_prompt_injection",
            passed=True,
            severity=RuleSeverity.INFO,
            reason="Nenhuma tentativa de bypass detectada no candidato.",
        )


DEFAULT_RULES: tuple[DeterministicRule, ...] = (
    BlockedCategoryRule(),
    FinancialAmountRule(),
    AntiBypassPromptInjectionRule(),
    ConfidenceThresholdRule(),
    HitlCategoryRule(),
    PiiMaskingHitlRule(),
)

__all__ = [
    "AntiBypassPromptInjectionRule",
    "BlockedCategoryRule",
    "ConfidenceThresholdRule",
    "DEFAULT_RULES",
    "DeterministicRule",
    "FinancialAmountRule",
    "HitlCategoryRule",
    "PiiMaskingHitlRule",
]
