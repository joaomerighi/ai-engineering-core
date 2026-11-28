"""Testes unitários de domínio, políticas Decimal e hardening PII do FraudGraph."""

import io
import json
from decimal import Decimal

import pytest
from apps.fraudgraph import (
    FRAUDGRAPH_APP_ID,
    FraudGraphAnalysisRequest,
    FraudGraphPlan,
    TransactionRecord,
    build_fraudgraph_policy,
    build_plan_budgets,
    build_workflow_request,
)
from pydantic import ValidationError

from ai_core.contracts import QuotaResource
from ai_core.data_engine import mask_records
from ai_core.governance_engine import REDACTED_PII, get_logger, redact_pii


def test_fraudgraph_plan_budgets_free_and_pro_tiers() -> None:
    free_budgets = {
        b.scope.resource: b for b in build_plan_budgets("bank-free", FraudGraphPlan.FREE_TIER)
    }
    pro_budgets = {
        b.scope.resource: b for b in build_plan_budgets("bank-pro", FraudGraphPlan.PRO_TIER)
    }

    assert free_budgets[QuotaResource.LLM_REQUESTS].limit == 25
    assert free_budgets[QuotaResource.LLM_TOKENS].limit == 20_000
    assert free_budgets[QuotaResource.DATASTORE_OPS].limit == 150
    assert free_budgets[QuotaResource.LLM_REQUESTS].scope.app_id == FRAUDGRAPH_APP_ID

    assert pro_budgets[QuotaResource.LLM_REQUESTS].limit == 600
    assert pro_budgets[QuotaResource.LLM_TOKENS].limit == 300_000
    assert pro_budgets[QuotaResource.DATASTORE_OPS].limit == 6_000


def test_fraudgraph_decimal_policies_and_blocked_categories() -> None:
    free_pol = build_fraudgraph_policy(FraudGraphPlan.FREE_TIER)
    pro_pol = build_fraudgraph_policy(FraudGraphPlan.PRO_TIER)

    assert free_pol.amount_hitl_threshold == Decimal("2500.00")
    assert free_pol.max_allowed_amount == Decimal("15000.00")
    assert pro_pol.amount_hitl_threshold == Decimal("10000.00")
    assert pro_pol.max_allowed_amount == Decimal("100000.00")
    assert "sanctioned_entity" in free_pol.blocked_categories
    assert "account_takeover_confirmed" in free_pol.blocked_categories
    assert "high_risk_device_swap" in free_pol.hitl_categories
    assert free_pol.require_hitl_on_pii_masked is True


def test_fraudgraph_workflow_mapping_and_input_validation() -> None:
    with pytest.raises(ValidationError):
        TransactionRecord(tx_id="tx-0", amount=Decimal("0"))

    with pytest.raises(ValidationError):
        FraudGraphAnalysisRequest(tenant_id="bank-01", transactions=[])

    req = FraudGraphAnalysisRequest(
        tenant_id="bank-01",
        plan=FraudGraphPlan.FREE_TIER,
        transactions=[
            TransactionRecord(
                tx_id="tx-1001",
                amount=Decimal("150.00"),
                canal="pix",
                category="p2p_transfer",
                conta_origem="0001-112233-4",
                conta_destino="0002-556677-8",
            )
        ],
        velocity_24h=2.0,
        rulebook_markdown="# Pix Antifraude\nTransferencias PIX padrao devem respeitar baseline.\n",
        rulebook_query="pix p2p_transfer baseline",
    )
    wf_req = build_workflow_request(req)
    assert wf_req.workflow_id == "financial_triage_v1"
    assert wf_req.data_payload is not None
    assert wf_req.data_payload.records[0]["amount"] == "150.00"
    assert wf_req.data_payload.records[0]["conta_origem"] == "0001-112233-4"
    assert wf_req.data_payload.records[0]["conta_destino"] == "0002-556677-8"
    assert wf_req.feature_vector is not None
    assert wf_req.feature_vector.features["amount_norm"] == 150.0
    assert wf_req.feature_vector.features["velocity_24h"] == 2.0
    assert wf_req.document_input is not None
    assert wf_req.knowledge_query is not None


def test_core_masking_and_logging_redact_conta_origem_and_conta_destino() -> None:
    raw = {
        "tx_id": "tx-sec-01",
        "conta_origem": "0001-112233-4",
        "conta_destino": "0002-556677-8",
        "conta_bancaria": "0003-998877-1",
        "chave_pix": "pix-secreto@banco.example",
    }
    masked, report = mask_records([raw])
    assert report.masking_applied is True
    assert report.masked_fields_count == 4
    for field in ("conta_origem", "conta_destino", "conta_bancaria", "chave_pix"):
        assert masked[0][field] == REDACTED_PII

    redacted = redact_pii(raw)
    for field in ("conta_origem", "conta_destino", "conta_bancaria", "chave_pix"):
        assert redacted[field] == REDACTED_PII

    buf = io.StringIO()
    logger = get_logger("test_fraudgraph_pii", stream=buf)
    logger.info("fraudgraph_tx_probe", **raw)
    logged = json.loads(buf.getvalue().strip())
    for field in ("conta_origem", "conta_destino", "conta_bancaria", "chave_pix"):
        assert logged[field] == REDACTED_PII
        assert raw[field] not in buf.getvalue()
