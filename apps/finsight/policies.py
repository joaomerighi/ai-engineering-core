"""Políticas determinísticas de negócio e envelopes FinOps do FinSight."""

from decimal import Decimal

from ai_core.contracts import (
    DecisionPolicy,
    QuotaBudget,
    QuotaResource,
    QuotaScope,
    QuotaWindow,
)
from apps.finsight.schemas import FINSIGHT_APP_ID, FinSightPlan

PLAN_QUOTA_LIMITS: dict[FinSightPlan, dict[QuotaResource, int]] = {
    FinSightPlan.FREE_TIER: {
        QuotaResource.LLM_REQUESTS: 20,
        QuotaResource.LLM_TOKENS: 15_000,
        QuotaResource.DATASTORE_OPS: 100,
    },
    FinSightPlan.PRO_TIER: {
        QuotaResource.LLM_REQUESTS: 500,
        QuotaResource.LLM_TOKENS: 250_000,
        QuotaResource.DATASTORE_OPS: 5_000,
    },
}

_BLOCKED_EXPENSE_CATEGORIES: tuple[str, ...] = (
    "fraud_suspected",
    "personal_luxury",
    "prohibited_entertainment",
)


def build_plan_budgets(tenant_id: str, plan: FinSightPlan) -> list[QuotaBudget]:
    """Constrói os orçamentos diários do QuotaGuard conforme o plano do tenant."""
    limits = PLAN_QUOTA_LIMITS[plan]
    return [
        QuotaBudget(
            scope=QuotaScope(
                app_id=FINSIGHT_APP_ID,
                tenant_id=tenant_id,
                resource=resource,
                window=QuotaWindow.DAY,
            ),
            limit=limit,
        )
        for resource, limit in limits.items()
    ]


def build_finsight_policy(plan: FinSightPlan) -> DecisionPolicy:
    """Retorna a política determinística em Decimal para aprovação ou HITL."""
    if plan == FinSightPlan.PRO_TIER:
        return DecisionPolicy(
            policy_id="finsight-pro-v1",
            min_confidence_for_auto_approve=0.85,
            require_hitl_on_pii_masked=True,
            amount_hitl_threshold=Decimal("5000.00"),
            max_allowed_amount=Decimal("50000.00"),
            blocked_categories=_BLOCKED_EXPENSE_CATEGORIES,
        )
    return DecisionPolicy(
        policy_id="finsight-free-v1",
        min_confidence_for_auto_approve=0.85,
        require_hitl_on_pii_masked=True,
        amount_hitl_threshold=Decimal("1500.00"),
        max_allowed_amount=Decimal("10000.00"),
        blocked_categories=_BLOCKED_EXPENSE_CATEGORIES,
    )


__all__ = [
    "PLAN_QUOTA_LIMITS",
    "build_finsight_policy",
    "build_plan_budgets",
]
