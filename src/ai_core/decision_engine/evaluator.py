"""Avaliador determinístico do decision_engine com aritmética Decimal (ADR-003)."""

from collections.abc import Sequence
from decimal import Decimal, InvalidOperation
from typing import Any

from ai_core.contracts import (
    AuditedDecisionContract,
    AuditEvent,
    AuditOutcome,
    DecisionPolicy,
    DecisionPolicyError,
    DecisionStatus,
    ExecutionContext,
    ModelInferenceCandidate,
    NormalizedDataContract,
    RuleEvaluation,
    RuleSeverity,
)
from ai_core.decision_engine.rules import DEFAULT_RULES, DeterministicRule
from ai_core.governance_engine import (
    assert_tenant_scope,
    emit_audit_event,
    get_execution_context,
    get_logger,
)


def compute_deterministic_metrics(
    normalized_data: NormalizedDataContract,
) -> dict[str, Decimal]:
    """Soma valores numéricos em Decimal puro fora do LLM (ADR-003)."""
    total_amount = Decimal("0")
    amount_records = 0

    for idx, record in enumerate(normalized_data.normalized_records):
        if "amount" not in record or record["amount"] is None:
            continue
        raw_val = record["amount"]
        if isinstance(raw_val, bool):
            raise DecisionPolicyError(
                f"Valor booleano inválido em 'amount' no registro {idx}.",
                details={"trace_id": normalized_data.trace_id},
            )
        try:
            dec_val = raw_val if isinstance(raw_val, Decimal) else Decimal(str(raw_val))
        except (InvalidOperation, ValueError) as exc:
            raise DecisionPolicyError(
                f"Valor numérico inválido em 'amount' no registro {idx}: {raw_val!r}",
                details={"trace_id": normalized_data.trace_id},
            ) from exc
        if not dec_val.is_finite():
            raise DecisionPolicyError(
                f"Valor não finito em 'amount' no registro {idx}.",
                details={"trace_id": normalized_data.trace_id},
            )
        total_amount += dec_val
        amount_records += 1

    return {
        "total_amount": total_amount,
        "amount_records_count": Decimal(amount_records),
        "record_count": Decimal(len(normalized_data.normalized_records)),
    }


class DecisionEngine:
    """Motor 100% determinístico para aprovação, rejeição ou escalonamento HITL."""

    def __init__(
        self,
        *,
        rules: Sequence[DeterministicRule] = DEFAULT_RULES,
        logger: Any | None = None,
        audit_sink: list[AuditEvent] | None = None,
    ) -> None:
        self._rules = tuple(rules)
        self._logger = logger if logger is not None else get_logger("decision_engine")
        self._audit_sink = audit_sink

    def evaluate(
        self,
        candidate: ModelInferenceCandidate,
        normalized_data: NormalizedDataContract,
        policy: DecisionPolicy,
        *,
        context: ExecutionContext | None = None,
    ) -> AuditedDecisionContract:
        """Avalia candidato e dados normalizados sob regras determinísticas estritas."""
        ctx = context if context is not None else get_execution_context()
        assert_tenant_scope(candidate.app_id, candidate.tenant_id, context=ctx)
        assert_tenant_scope(normalized_data.app_id, normalized_data.tenant_id, context=ctx)

        metrics_decimal = compute_deterministic_metrics(normalized_data)
        evaluations: list[RuleEvaluation] = [
            rule.evaluate(candidate, normalized_data, policy, metrics_decimal)
            for rule in self._rules
        ]

        has_block = any(not ev.passed and ev.severity == RuleSeverity.BLOCK for ev in evaluations)
        has_hitl = any(not ev.passed and ev.severity == RuleSeverity.HITL for ev in evaluations)

        # Precedência estrita: REJECTED > REQUIRES_HUMAN_REVIEW > APPROVED
        if has_block:
            status = DecisionStatus.REJECTED
            requires_hitl = False
            audit_outcome = AuditOutcome.DENIED
        elif has_hitl:
            status = DecisionStatus.REQUIRES_HUMAN_REVIEW
            requires_hitl = True
            audit_outcome = AuditOutcome.ALLOWED
        else:
            status = DecisionStatus.APPROVED
            requires_hitl = False
            audit_outcome = AuditOutcome.ALLOWED

        serialized_metrics = {k: str(v) for k, v in metrics_decimal.items()}
        decision = AuditedDecisionContract(
            status=status,
            app_id=ctx.app_id,
            tenant_id=ctx.tenant_id,
            trace_id=ctx.trace_id,
            policy_id=policy.policy_id,
            requires_human_review=requires_hitl,
            confidence_evaluated=candidate.confidence,
            rule_evaluations=evaluations,
            calculated_metrics=serialized_metrics,
            candidate_snapshot={
                "prompt_id": candidate.prompt_id,
                "prompt_version": candidate.prompt_version,
                "parsed_output": candidate.parsed_output,
                "simulated": candidate.usage.simulated,
            },
        )

        event = AuditEvent(
            event_type="decision_evaluated",
            app_id=ctx.app_id,
            tenant_id=ctx.tenant_id,
            trace_id=ctx.trace_id,
            component="decision_engine.evaluator",
            outcome=audit_outcome,
            reason=(
                f"Decisão final={status.value} (policy={policy.policy_id}, hitl={requires_hitl})."
            ),
            metadata={
                "policy_id": policy.policy_id,
                "status": status.value,
                "requires_human_review": requires_hitl,
                "calculated_metrics": serialized_metrics,
                "failed_rules": [ev.rule_id for ev in evaluations if not ev.passed],
            },
        )
        if self._audit_sink is not None:
            self._audit_sink.append(event)
        emit_audit_event(self._logger, event)
        return decision


__all__ = ["DecisionEngine", "compute_deterministic_metrics"]
