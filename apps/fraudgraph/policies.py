"""Políticas determinísticas antifraude e envelopes FinOps do FraudGraph."""

from decimal import Decimal

from ai_core.contracts import (
    DecisionPolicy,
    QuotaBudget,
    QuotaResource,
    QuotaScope,
    QuotaWindow,
)
from apps.fraudgraph.schemas import FRAUDGRAPH_APP_ID, FraudGraphPlan

PLAN_QUOTA_LIMITS: dict[FraudGraphPlan, dict[QuotaResource, int]] = {
    FraudGraphPlan.FREE_TIER: {
        QuotaResource.LLM_REQUESTS: 25,
        QuotaResource.LLM_TOKENS: 20_000,
        QuotaResource.DATASTORE_OPS: 150,
    },
    FraudGraphPlan.PRO_TIER: {
        QuotaResource.LLM_REQUESTS: 600,
        QuotaResource.LLM_TOKENS: 300_000,
        QuotaResource.DATASTORE_OPS: 6_000,
    },
}

_BLOCKED_FRAUD_CATEGORIES: tuple[str, ...] = (
    "account_takeover_confirmed",
    "money_laundering_pattern",
    "sanctioned_entity",
)

_HITL_FRAUD_CATEGORIES: tuple[str, ...] = (
    "crypto_offramp_unverified",
    "high_risk_device_swap",
)


def build_plan_budgets(tenant_id: str, plan: FraudGraphPlan) -> list[QuotaBudget]:
    """Constrói os orçamentos diários do QuotaGuard conforme o plano do tenant."""
    limits = PLAN_QUOTA_LIMITS[plan]
    return [
        QuotaBudget(
            scope=QuotaScope(
                app_id=FRAUDGRAPH_APP_ID,
                tenant_id=tenant_id,
                resource=resource,
                window=QuotaWindow.DAY,
            ),
            limit=limit,
        )
        for resource, limit in limits.items()
    ]


def build_fraudgraph_policy(plan: FraudGraphPlan) -> DecisionPolicy:
    """Retorna a política determinística em Decimal para bloqueio ou HITL."""
    if plan == FraudGraphPlan.PRO_TIER:
        return DecisionPolicy(
            policy_id="fraudgraph-pro-v1",
            min_confidence_for_auto_approve=0.85,
            require_hitl_on_pii_masked=True,
            amount_hitl_threshold=Decimal("10000.00"),
            max_allowed_amount=Decimal("100000.00"),
            blocked_categories=_BLOCKED_FRAUD_CATEGORIES,
            hitl_categories=_HITL_FRAUD_CATEGORIES,
        )
    return DecisionPolicy(
        policy_id="fraudgraph-free-v1",
        min_confidence_for_auto_approve=0.85,
        require_hitl_on_pii_masked=True,
        amount_hitl_threshold=Decimal("2500.00"),
        max_allowed_amount=Decimal("15000.00"),
        blocked_categories=_BLOCKED_FRAUD_CATEGORIES,
        hitl_categories=_HITL_FRAUD_CATEGORIES,
    )


__all__ = [
    "PLAN_QUOTA_LIMITS",
    "build_fraudgraph_policy",
    "build_plan_budgets",
]
