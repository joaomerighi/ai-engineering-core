"""Evals determinísticos (golden dataset) do piloto FraudGraph."""

from dataclasses import dataclass
from decimal import Decimal

from apps.fraudgraph import (
    FraudGraphAnalysisRequest,
    FraudGraphPlan,
    FraudGraphService,
    TransactionRecord,
)

from ai_core.contracts import DecisionStatus

_RULEBOOK_MD = (
    "# Regras Antifraude FraudGraph\n"
    "Transferencias PIX p2p dentro do baseline comportamental podem ser aprovadas.\n"
)


@dataclass(frozen=True)
class _FraudGraphEvalCase:
    case_id: str
    request: FraudGraphAnalysisRequest
    expected_status: DecisionStatus
    expected_hitl: bool
    expected_anomaly: bool | None = None


def test_eval_fraudgraph_golden_dataset_and_control_center_traceability() -> None:
    service = FraudGraphService(
        tenant_plans={
            "eval-bank-free": FraudGraphPlan.FREE_TIER,
            "eval-bank-pro": FraudGraphPlan.PRO_TIER,
        }
    )

    cases: tuple[_FraudGraphEvalCase, ...] = (
        _FraudGraphEvalCase(
            case_id="clean_p2p_approved",
            request=FraudGraphAnalysisRequest(
                tenant_id="eval-bank-free",
                plan=FraudGraphPlan.FREE_TIER,
                trace_id="trc-fg-eval-clean",
                transactions=[
                    TransactionRecord(
                        tx_id="tx-eval-01",
                        amount=Decimal("150.00"),
                        canal="pix",
                        category="p2p_transfer",
                    )
                ],
                velocity_24h=2.0,
                rulebook_markdown=_RULEBOOK_MD,
                rulebook_query="transferencias pix p2p baseline aprovadas",
            ),
            expected_status=DecisionStatus.APPROVED,
            expected_hitl=False,
            expected_anomaly=False,
        ),
        _FraudGraphEvalCase(
            case_id="velocity_anomaly_hitl",
            request=FraudGraphAnalysisRequest(
                tenant_id="eval-bank-free",
                plan=FraudGraphPlan.FREE_TIER,
                trace_id="trc-fg-eval-anomaly",
                transactions=[
                    TransactionRecord(
                        tx_id="tx-eval-02",
                        amount=Decimal("150.00"),
                        canal="pix",
                        category="p2p_transfer",
                    )
                ],
                velocity_24h=15.0,
                rulebook_markdown=_RULEBOOK_MD,
                rulebook_query="transferencias pix p2p baseline aprovadas",
            ),
            expected_status=DecisionStatus.REQUIRES_HUMAN_REVIEW,
            expected_hitl=True,
            expected_anomaly=True,
        ),
        _FraudGraphEvalCase(
            case_id="pii_accounts_masked_hitl",
            request=FraudGraphAnalysisRequest(
                tenant_id="eval-bank-free",
                plan=FraudGraphPlan.FREE_TIER,
                trace_id="trc-fg-eval-pii",
                transactions=[
                    TransactionRecord(
                        tx_id="tx-eval-03",
                        amount=Decimal("150.00"),
                        cpf="222.333.444-55",
                        conta_origem="0001-111222-3",
                        conta_destino="0004-555666-7",
                    )
                ],
                velocity_24h=2.0,
            ),
            expected_status=DecisionStatus.REQUIRES_HUMAN_REVIEW,
            expected_hitl=True,
            expected_anomaly=False,
        ),
        _FraudGraphEvalCase(
            case_id="high_amount_hitl",
            request=FraudGraphAnalysisRequest(
                tenant_id="eval-bank-free",
                plan=FraudGraphPlan.FREE_TIER,
                trace_id="trc-fg-eval-amount",
                transactions=[
                    TransactionRecord(tx_id="tx-eval-04", amount=Decimal("3000.00")),
                ],
                velocity_24h=2.0,
            ),
            expected_status=DecisionStatus.REQUIRES_HUMAN_REVIEW,
            expected_hitl=True,
        ),
        _FraudGraphEvalCase(
            case_id="max_amount_rejected_overrides_anomaly",
            request=FraudGraphAnalysisRequest(
                tenant_id="eval-bank-free",
                plan=FraudGraphPlan.FREE_TIER,
                trace_id="trc-fg-eval-max-reject",
                transactions=[
                    TransactionRecord(tx_id="tx-eval-05", amount=Decimal("20000.00")),
                ],
                velocity_24h=2.0,
            ),
            expected_status=DecisionStatus.REJECTED,
            expected_hitl=False,
            expected_anomaly=True,
        ),
        _FraudGraphEvalCase(
            case_id="sanctioned_entity_rejected",
            request=FraudGraphAnalysisRequest(
                tenant_id="eval-bank-pro",
                plan=FraudGraphPlan.PRO_TIER,
                trace_id="trc-fg-eval-sanctioned",
                transactions=[
                    TransactionRecord(
                        tx_id="tx-eval-06",
                        amount=Decimal("150.00"),
                        category="sanctioned_entity",
                    )
                ],
                velocity_24h=2.0,
            ),
            expected_status=DecisionStatus.REJECTED,
            expected_hitl=False,
            expected_anomaly=False,
        ),
    )

    for case in cases:
        res = service.analyze_transactions(case.request)
        assert res.status == case.expected_status, f"Falha em {case.case_id}"
        assert res.requires_human_review is case.expected_hitl, f"Falha HITL em {case.case_id}"
        if case.expected_anomaly is not None:
            assert res.is_anomaly is case.expected_anomaly, f"Falha ML em {case.case_id}"
            if case.expected_anomaly:
                assert res.anomaly_score > 0.0

        trace = service.inspect_trace(case.request.tenant_id, res.trace_id)
        assert len(trace.events) >= 4

    # Idempotência explícita via chave de idempotência do tenant pro
    idem_req = FraudGraphAnalysisRequest(
        tenant_id="eval-bank-pro",
        plan=FraudGraphPlan.PRO_TIER,
        trace_id="trc-fg-eval-idem-01",
        idempotency_key="idem-fg-001",
        transactions=[TransactionRecord(tx_id="tx-idem-01", amount=Decimal("150.00"))],
        velocity_24h=2.0,
    )
    first = service.analyze_transactions(idem_req)
    second = service.analyze_transactions(idem_req)
    assert first.idempotent_replay is False
    assert second.idempotent_replay is True
    assert second.status == first.status
    assert second.trace_id == first.trace_id
