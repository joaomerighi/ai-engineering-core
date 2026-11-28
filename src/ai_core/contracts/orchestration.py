"""Contratos imutáveis de workflows, etapas e rastros do orchestration_engine."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ai_core.contracts.ai import PromptSpec
from ai_core.contracts.data import DataPayloadContract
from ai_core.contracts.decision import AuditedDecisionContract, DecisionPolicy, DecisionStatus
from ai_core.contracts.document import DocumentInput
from ai_core.contracts.knowledge import KnowledgeAnswer, KnowledgeQuery
from ai_core.contracts.ml import FeatureVectorContract, MLPredictionResult


class WorkflowStepStatus(StrEnum):
    """Estado determinístico de execução de uma etapa de workflow."""

    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"
    REQUIRES_HUMAN_REVIEW = "requires_human_review"


class WorkflowStepSpec(BaseModel):
    """Especificação declarativa de uma etapa dentro de um workflow."""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    step_id: str = Field(..., min_length=2, max_length=64)
    engine_name: str = Field(..., min_length=2, max_length=64)
    max_retries: int = Field(default=0, ge=0, le=2)
    condition_key: str | None = Field(default=None, max_length=64)


class WorkflowStepTrace(BaseModel):
    """Registro auditável da execução de uma etapa pelo orchestration_engine."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    step_id: str = Field(..., min_length=2, max_length=64)
    engine_name: str = Field(..., min_length=2, max_length=64)
    status: WorkflowStepStatus
    attempts: int = Field(..., ge=0)
    duration_ms: float = Field(..., ge=0.0)
    detail: str = Field(..., min_length=1, max_length=512)


class WorkflowRunRequest(BaseModel):
    """Requisição unificada para execução de workflow no orchestration_engine."""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    workflow_id: str = Field(..., min_length=2, max_length=128)
    idempotency_key: str | None = Field(default=None, min_length=2, max_length=128)
    data_payload: DataPayloadContract | None = None
    document_input: DocumentInput | None = None
    knowledge_query: KnowledgeQuery | None = None
    feature_vector: FeatureVectorContract | None = None
    prompt_spec: PromptSpec | None = None
    decision_policy: DecisionPolicy = Field(default_factory=DecisionPolicy)


class WorkflowRunResult(BaseModel):
    """Resultado consolidado e auditável de um workflow multi-motor."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    workflow_id: str = Field(..., min_length=2, max_length=128)
    app_id: str = Field(..., min_length=2, max_length=64)
    tenant_id: str = Field(..., min_length=2, max_length=64)
    trace_id: str = Field(..., min_length=4, max_length=128)
    status: DecisionStatus | Literal["COMPLETED", "FAILED"]
    step_traces: list[WorkflowStepTrace]
    final_decision: AuditedDecisionContract | None = None
    knowledge_answer: KnowledgeAnswer | None = None
    ml_result: MLPredictionResult | None = None
    requires_human_review: bool
    idempotent_replay: bool = False
    total_duration_ms: float = Field(..., ge=0.0)
    completed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


__all__ = [
    "WorkflowRunRequest",
    "WorkflowRunResult",
    "WorkflowStepSpec",
    "WorkflowStepStatus",
    "WorkflowStepTrace",
]
