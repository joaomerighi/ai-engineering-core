"""Testes unitários de domínio, planos e políticas em Decimal do piloto FinSight."""

from decimal import Decimal

import pytest
from apps.finsight import (
    FINSIGHT_APP_ID,
    ExpenseItem,
    FinSightExpenseRequest,
    FinSightPlan,
    build_finsight_policy,
    build_plan_budgets,
    build_workflow_request,
)
from pydantic import ValidationError

from ai_core.contracts import QuotaResource


def test_finsight_plan_budgets_free_and_pro_tiers() -> None:
    free_budgets = {
        b.scope.resource: b for b in build_plan_budgets("acme-free", FinSightPlan.FREE_TIER)
    }
    pro_budgets = {
        b.scope.resource: b for b in build_plan_budgets("acme-pro", FinSightPlan.PRO_TIER)
    }

    assert free_budgets[QuotaResource.LLM_REQUESTS].limit == 20
    assert free_budgets[QuotaResource.LLM_TOKENS].limit == 15_000
    assert free_budgets[QuotaResource.DATASTORE_OPS].limit == 100
    assert free_budgets[QuotaResource.LLM_REQUESTS].scope.app_id == FINSIGHT_APP_ID

    assert pro_budgets[QuotaResource.LLM_REQUESTS].limit == 500
    assert pro_budgets[QuotaResource.LLM_TOKENS].limit == 250_000
    assert pro_budgets[QuotaResource.DATASTORE_OPS].limit == 5_000


def test_finsight_decimal_policies_and_blocked_categories() -> None:
    free_pol = build_finsight_policy(FinSightPlan.FREE_TIER)
    pro_pol = build_finsight_policy(FinSightPlan.PRO_TIER)

    assert free_pol.amount_hitl_threshold == Decimal("1500.00")
    assert free_pol.max_allowed_amount == Decimal("10000.00")
    assert pro_pol.amount_hitl_threshold == Decimal("5000.00")
    assert pro_pol.max_allowed_amount == Decimal("50000.00")
    assert "personal_luxury" in free_pol.blocked_categories
    assert free_pol.require_hitl_on_pii_masked is True


def test_finsight_workflow_mapping_and_input_validation() -> None:
    with pytest.raises(ValidationError):
        ExpenseItem(description="Invalido", amount=Decimal("0"))

    with pytest.raises(ValidationError):
        FinSightExpenseRequest(tenant_id="acme", items=[])

    req = FinSightExpenseRequest(
        tenant_id="acme-01",
        plan=FinSightPlan.FREE_TIER,
        items=[
            ExpenseItem(description="Passagem aerea", amount=Decimal("0.10")),
            ExpenseItem(description="Taxi aeroporto", amount=Decimal("0.20")),
        ],
        policy_markdown="# Viagens\nPassagem aerea e taxi sao reembolsaveis.\n",
        policy_query="passagem aerea taxi",
    )
    wf_req = build_workflow_request(req)
    assert wf_req.workflow_id == "financial_triage_v1"
    assert wf_req.data_payload is not None
    assert wf_req.data_payload.records[0]["amount"] == "0.10"
    assert wf_req.document_input is not None
    assert wf_req.knowledge_query is not None
