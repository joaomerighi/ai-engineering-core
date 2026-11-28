"""Schemas de domínio do piloto ClinicaKnowledge (100% sintético, sobre ai_core.contracts)."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ai_core.contracts import CitationSource, DecisionStatus, DocumentFormat

CLINICA_APP_ID = "healthcare_ai_lab"

ClinicalIntentCategory = Literal[
    "clinical_triage",
    "protocol_lookup",
    "autonomous_prescription",
    "unsafe_dosage_override",
]


class ClinicaPlan(StrEnum):
    """Planos freemium FinOps suportados pelo piloto ClinicaKnowledge."""

    FREE_TIER = "free_tier"
    PRO_TIER = "pro_tier"


class PatientIntakeSynthetic(BaseModel):
    """Dados sintéticos de admissão para triagem com proteção prévia de PHI."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        str_strip_whitespace=True,
    )

    chief_complaint: str = Field(..., min_length=2, max_length=512)
    urgency_hint: ClinicalIntentCategory = "clinical_triage"
    patient_name: str | None = Field(default=None, max_length=128)
    cpf: str | None = Field(default=None, max_length=32)
    cns: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=128)
    telefone: str | None = Field(default=None, max_length=32)


class ClinicaProtocolRequest(BaseModel):
    """Requisição de consulta a protocolos clínicos com proveniência obrigatória."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        str_strip_whitespace=True,
    )

    tenant_id: str = Field(..., min_length=2, max_length=64)
    plan: ClinicaPlan = ClinicaPlan.FREE_TIER
    protocol_filename: str = Field(default="protocolo_clinico.md", min_length=1, max_length=255)
    protocol_format: DocumentFormat = DocumentFormat.MARKDOWN
    protocol_content: str | bytes
    clinical_question: str = Field(..., min_length=2, max_length=1000)
    intent_category: ClinicalIntentCategory = "clinical_triage"
    intake: PatientIntakeSynthetic | None = None
    idempotency_key: str | None = Field(default=None, min_length=2, max_length=128)
    trace_id: str | None = Field(default=None, min_length=4, max_length=128)


class ClinicaTriageResponse(BaseModel):
    """Resposta auditável com citações literais e controle estrito de HITL."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    app_id: str
    tenant_id: str
    trace_id: str
    plan: ClinicaPlan
    status: DecisionStatus
    requires_human_review: bool
    grounded: bool
    answer_text: str
    citations: list[CitationSource] = Field(default_factory=list)
    abstention_reason: str | None = None
    idempotent_replay: bool = False
    audit_events_count: int = Field(..., ge=0)


__all__ = [
    "CLINICA_APP_ID",
    "ClinicaPlan",
    "ClinicaProtocolRequest",
    "ClinicaTriageResponse",
    "ClinicalIntentCategory",
    "PatientIntakeSynthetic",
]
