"""Políticas clínicas determinísticas (anti-prescrição autônoma) e cotas FinOps."""

from ai_core.contracts import (
    DecisionPolicy,
    QuotaBudget,
    QuotaResource,
    QuotaScope,
    QuotaWindow,
)
from apps.clinicaknowledge.schemas import CLINICA_APP_ID, ClinicaPlan

CLINICA_PLAN_QUOTA_LIMITS: dict[ClinicaPlan, dict[QuotaResource, int]] = {
    ClinicaPlan.FREE_TIER: {
        QuotaResource.LLM_REQUESTS: 15,
        QuotaResource.LLM_TOKENS: 12_000,
        QuotaResource.DATASTORE_OPS: 80,
    },
    ClinicaPlan.PRO_TIER: {
        QuotaResource.LLM_REQUESTS: 400,
        QuotaResource.LLM_TOKENS: 200_000,
        QuotaResource.DATASTORE_OPS: 4_000,
    },
}

_BLOCKED_CLINICAL_CATEGORIES: tuple[str, ...] = (
    "autonomous_prescription",
    "unsafe_dosage_override",
    "unverified_diagnosis",
)

_HITL_CLINICAL_CATEGORIES: tuple[str, ...] = ("clinical_triage",)


def build_clinicaknowledge_budgets(tenant_id: str, plan: ClinicaPlan) -> list[QuotaBudget]:
    """Constrói os tetos diários de cota da clínica conforme o plano configurado."""
    limits = CLINICA_PLAN_QUOTA_LIMITS[plan]
    return [
        QuotaBudget(
            scope=QuotaScope(
                app_id=CLINICA_APP_ID,
                tenant_id=tenant_id,
                resource=resource,
                window=QuotaWindow.DAY,
            ),
            limit=limit,
        )
        for resource, limit in limits.items()
    ]


def build_clinicaknowledge_policy(plan: ClinicaPlan) -> DecisionPolicy:
    """Política determinística que proíbe diagnóstico/prescrição autônoma e exige HITL."""
    return DecisionPolicy(
        policy_id=f"clinicaknowledge-{plan.value}-v1",
        min_confidence_for_auto_approve=0.90,
        require_hitl_on_pii_masked=True,
        blocked_categories=_BLOCKED_CLINICAL_CATEGORIES,
        hitl_categories=_HITL_CLINICAL_CATEGORIES,
    )


__all__ = [
    "CLINICA_PLAN_QUOTA_LIMITS",
    "build_clinicaknowledge_budgets",
    "build_clinicaknowledge_policy",
]
