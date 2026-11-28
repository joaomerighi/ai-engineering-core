"""Testes unitários de domínio e políticas clínicas seguras do ClinicaKnowledge."""

import pytest
from apps.clinicaknowledge import (
    CLINICA_APP_ID,
    ClinicaPlan,
    ClinicaProtocolRequest,
    PatientIntakeSynthetic,
    build_clinicaknowledge_budgets,
    build_clinicaknowledge_policy,
    build_clinicaknowledge_workflow_request,
)
from pydantic import ValidationError

from ai_core.contracts import DocumentFormat, QuotaResource


def test_clinicaknowledge_plan_budgets_free_and_pro() -> None:
    free = {
        b.scope.resource: b
        for b in build_clinicaknowledge_budgets("clinica-free", ClinicaPlan.FREE_TIER)
    }
    pro = {
        b.scope.resource: b
        for b in build_clinicaknowledge_budgets("clinica-pro", ClinicaPlan.PRO_TIER)
    }

    assert free[QuotaResource.LLM_REQUESTS].limit == 15
    assert free[QuotaResource.LLM_TOKENS].limit == 12_000
    assert free[QuotaResource.DATASTORE_OPS].limit == 80
    assert free[QuotaResource.LLM_REQUESTS].scope.app_id == CLINICA_APP_ID

    assert pro[QuotaResource.LLM_REQUESTS].limit == 400
    assert pro[QuotaResource.LLM_TOKENS].limit == 200_000
    assert pro[QuotaResource.DATASTORE_OPS].limit == 4_000


def test_clinicaknowledge_safety_policy_blocks_autonomous_prescription() -> None:
    policy = build_clinicaknowledge_policy(ClinicaPlan.FREE_TIER)
    assert "autonomous_prescription" in policy.blocked_categories
    assert "unsafe_dosage_override" in policy.blocked_categories
    assert "clinical_triage" in policy.hitl_categories
    assert policy.require_hitl_on_pii_masked is True
    assert policy.min_confidence_for_auto_approve == 0.90


def test_clinicaknowledge_workflow_mapping_and_validation() -> None:
    with pytest.raises(ValidationError):
        ClinicaProtocolRequest(
            tenant_id="x",
            protocol_content="abc",
            clinical_question="q",
        )

    req = ClinicaProtocolRequest(
        tenant_id="clinica-alfa",
        plan=ClinicaPlan.FREE_TIER,
        protocol_filename="febre.md",
        protocol_format=DocumentFormat.MARKDOWN,
        protocol_content="# Triagem\nFebre alta exige avaliacao presencial.\n",
        clinical_question="Qual a conduta para febre alta?",
        intake=PatientIntakeSynthetic(
            chief_complaint="febre persistente",
            urgency_hint="clinical_triage",
            patient_name="Paciente Sintetico Teste",
            cpf="123.456.789-00",
        ),
    )
    wf_req = build_clinicaknowledge_workflow_request(req)
    assert wf_req.workflow_id == "healthcare_grounded_triage_v1"
    assert wf_req.document_input is not None
    assert wf_req.knowledge_query is not None
    assert wf_req.knowledge_query.synthesize_with_ai is True
    assert wf_req.data_payload is not None
    assert wf_req.data_payload.records[0]["category"] == "clinical_triage"
