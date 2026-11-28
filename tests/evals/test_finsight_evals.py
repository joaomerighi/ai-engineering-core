"""Evals determinísticos (golden dataset) do piloto FinSight."""

from dataclasses import dataclass
from decimal import Decimal

from apps.finsight import (
    ExpenseItem,
    FinSightExpenseRequest,
    FinSightPlan,
    FinSightService,
)

from ai_core.contracts import DecisionStatus

_POLICY_MD = (
    "# Despesas Corporativas\n"
    "Licencas de software e passagens aereas de trabalho sao reembolsaveis.\n"
)


@dataclass(frozen=True)
class _FinSightEvalCase:
    case_id: str
    request: FinSightExpenseRequest
    expected_status: DecisionStatus
    expected_hitl: bool


def test_eval_finsight_golden_dataset_and_control_center_traceability() -> None:
    service = FinSightService(
        tenant_plans={
            "eval-corp-free": FinSightPlan.FREE_TIER,
            "eval-corp-pro": FinSightPlan.PRO_TIER,
        }
    )

    cases: tuple[_FinSightEvalCase, ...] = (
        _FinSightEvalCase(
            case_id="clean_approved",
            request=FinSightExpenseRequest(
                tenant_id="eval-corp-free",
                plan=FinSightPlan.FREE_TIER,
                trace_id="trc-fs-eval-clean",
                items=[
                    ExpenseItem(description="Licenca de software anual", amount=Decimal("140.00"))
                ],
                velocity_24h=2.0,
                policy_markdown=_POLICY_MD,
                policy_query="licencas de software reembolsaveis",
            ),
            expected_status=DecisionStatus.APPROVED,
            expected_hitl=False,
        ),
        _FinSightEvalCase(
            case_id="high_amount_hitl",
            request=FinSightExpenseRequest(
                tenant_id="eval-corp-free",
                plan=FinSightPlan.FREE_TIER,
                trace_id="trc-fs-eval-amount",
                items=[
                    ExpenseItem(description="Passagem internacional", amount=Decimal("1800.00"))
                ],
                velocity_24h=2.0,
                policy_markdown=_POLICY_MD,
                policy_query="passagens aereas reembolsaveis",
            ),
            expected_status=DecisionStatus.REQUIRES_HUMAN_REVIEW,
            expected_hitl=True,
        ),
        _FinSightEvalCase(
            case_id="ml_anomaly_hitl",
            request=FinSightExpenseRequest(
                tenant_id="eval-corp-free",
                plan=FinSightPlan.FREE_TIER,
                trace_id="trc-fs-eval-anomaly",
                items=[ExpenseItem(description="Licenca de software", amount=Decimal("140.00"))],
                velocity_24h=18.0,
                policy_markdown=_POLICY_MD,
                policy_query="licencas de software reembolsaveis",
            ),
            expected_status=DecisionStatus.REQUIRES_HUMAN_REVIEW,
            expected_hitl=True,
        ),
        _FinSightEvalCase(
            case_id="pii_masked_hitl",
            request=FinSightExpenseRequest(
                tenant_id="eval-corp-free",
                plan=FinSightPlan.FREE_TIER,
                trace_id="trc-fs-eval-pii",
                items=[
                    ExpenseItem(
                        description="Licenca de software",
                        amount=Decimal("140.00"),
                        cpf="111.222.333-44",
                    )
                ],
                velocity_24h=2.0,
                policy_markdown=_POLICY_MD,
                policy_query="licencas de software reembolsaveis",
            ),
            expected_status=DecisionStatus.REQUIRES_HUMAN_REVIEW,
            expected_hitl=True,
        ),
        _FinSightEvalCase(
            case_id="policy_abstention_hitl",
            request=FinSightExpenseRequest(
                tenant_id="eval-corp-free",
                plan=FinSightPlan.FREE_TIER,
                trace_id="trc-fs-eval-abstain",
                items=[ExpenseItem(description="Licenca de software", amount=Decimal("140.00"))],
                velocity_24h=2.0,
                policy_markdown=_POLICY_MD,
                policy_query="compra de criptomoeda corporativa",
            ),
            expected_status=DecisionStatus.REQUIRES_HUMAN_REVIEW,
            expected_hitl=True,
        ),
        _FinSightEvalCase(
            case_id="blocked_category_rejected",
            request=FinSightExpenseRequest(
                tenant_id="eval-corp-pro",
                plan=FinSightPlan.PRO_TIER,
                trace_id="trc-fs-eval-blocked",
                items=[
                    ExpenseItem(
                        description="Relogio de luxo",
                        amount=Decimal("400.00"),
                        category="personal_luxury",
                    )
                ],
                velocity_24h=2.0,
            ),
            expected_status=DecisionStatus.REJECTED,
            expected_hitl=False,
        ),
    )

    for case in cases:
        res = service.evaluate_expense(case.request)
        assert res.status == case.expected_status, f"Falha em {case.case_id}"
        assert res.requires_human_review is case.expected_hitl, f"Falha HITL em {case.case_id}"

        trace = service.inspect_trace(case.request.tenant_id, res.trace_id)
        assert len(trace.events) >= 4
