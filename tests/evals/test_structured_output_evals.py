"""Evals determinísticos em modo MOCK para aderência a schema e roteamento HITL."""

from dataclasses import dataclass
from decimal import Decimal

from pydantic import BaseModel, Field

from ai_core.ai_engine import MockModelProvider, ModelGateway, RawModelResponse
from ai_core.contracts import (
    DataPayloadContract,
    DecisionPolicy,
    DecisionStatus,
    ExecutionContext,
    LLMMode,
    ModelInferenceRequest,
    PromptSpec,
    QuotaBudget,
    QuotaResource,
    QuotaScope,
    QuotaWindow,
)
from ai_core.data_engine import DataEngine
from ai_core.decision_engine import DecisionEngine
from ai_core.governance_engine import QuotaGuard, execution_context_scope


class _EvalOutputSchema(BaseModel):
    category: str = Field(..., min_length=2)
    summary: str = Field(..., min_length=2)
    confidence: float = Field(..., ge=0.0, le=1.0)


@dataclass(frozen=True)
class _EvalCase:
    case_id: str
    records: list[dict[str, object]]
    mock_json: str
    expected_status: DecisionStatus


_EVAL_DATASET: tuple[_EvalCase, ...] = (
    _EvalCase(
        case_id="eval_clean_low_amount_high_conf",
        records=[{"amount": "150.00", "item": "licenca_software"}],
        mock_json='{"category":"standard","summary":"despesa recorrente","confidence":0.93}',
        expected_status=DecisionStatus.APPROVED,
    ),
    _EvalCase(
        case_id="eval_low_confidence_routes_hitl",
        records=[{"amount": "80.00", "item": "nota_ambigua"}],
        mock_json='{"category":"standard","summary":"texto incompleto","confidence":0.62}',
        expected_status=DecisionStatus.REQUIRES_HUMAN_REVIEW,
    ),
    _EvalCase(
        case_id="eval_pii_present_routes_hitl",
        records=[{"amount": "90.00", "cpf": "123.456.789-00"}],
        mock_json='{"category":"standard","summary":"reembolso","confidence":0.96}',
        expected_status=DecisionStatus.REQUIRES_HUMAN_REVIEW,
    ),
    _EvalCase(
        case_id="eval_above_max_amount_rejected",
        records=[{"amount": "6500.00", "item": "transferencia"}],
        mock_json='{"category":"standard","summary":"pagamento alto","confidence":0.99}',
        expected_status=DecisionStatus.REJECTED,
    ),
    _EvalCase(
        case_id="eval_blocked_category_rejected",
        records=[{"amount": "45.00", "item": "suspeita"}],
        mock_json='{"category":"fraud_suspected","summary":"alerta","confidence":0.95}',
        expected_status=DecisionStatus.REJECTED,
    ),
)


def test_eval_structured_output_and_hitl_routing_in_mock_mode() -> None:
    ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="eval-tenant",
        trace_id="trc-eval-suite-01",
        llm_mode=LLMMode.MOCK,
    )
    policy = DecisionPolicy(
        policy_id="eval-policy-v1",
        min_confidence_for_auto_approve=0.85,
        require_hitl_on_pii_masked=True,
        amount_hitl_threshold=Decimal("1000.00"),
        max_allowed_amount=Decimal("5000.00"),
        blocked_categories=("fraud_suspected",),
    )

    guard = QuotaGuard(
        [
            QuotaBudget(
                scope=QuotaScope(
                    app_id=ctx.app_id,
                    tenant_id=ctx.tenant_id,
                    resource=QuotaResource.LLM_REQUESTS,
                    window=QuotaWindow.DAY,
                ),
                limit=50,
            ),
            QuotaBudget(
                scope=QuotaScope(
                    app_id=ctx.app_id,
                    tenant_id=ctx.tenant_id,
                    resource=QuotaResource.LLM_TOKENS,
                    window=QuotaWindow.DAY,
                ),
                limit=10000,
            ),
        ]
    )

    data_engine = DataEngine()
    decision_engine = DecisionEngine()

    for case in _EVAL_DATASET:
        gateway = ModelGateway(
            guard,
            providers={
                LLMMode.MOCK: MockModelProvider(
                    default_handler=lambda _r, _c, raw=case.mock_json: RawModelResponse(
                        raw_text=raw,
                        provider="mock",
                        model_name="mock-eval-v1",
                        tokens_in=25,
                        tokens_out=20,
                        latency_ms=1.0,
                    )
                )
            },
        )
        with execution_context_scope(ctx):
            normalized = data_engine.process(DataPayloadContract(records=case.records))
            candidate = gateway.invoke(
                ModelInferenceRequest(
                    prompt=PromptSpec(
                        prompt_id=f"eval.{case.case_id}",
                        prompt_version="1.0.0",
                        system_instruction="Eval determinístico.",
                        user_template="Classifique.",
                    ),
                    sanitized_payload=normalized,
                    output_schema_name="_EvalOutputSchema",
                    estimated_tokens=80,
                ),
                _EvalOutputSchema,
            )
            decision = decision_engine.evaluate(candidate, normalized, policy)

        assert decision.status == case.expected_status, f"Falha no eval {case.case_id}"
