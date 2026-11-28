"""Contratos imutáveis de inferência determinística e detecção de anomalias do ml_engine."""

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class MLTaskType(StrEnum):
    """Tipos de tarefa suportados pelo ml_engine."""

    CLASSIFICATION = "classification"
    REGRESSION = "regression"
    ANOMALY_DETECTION = "anomaly_detection"


class FeatureVectorContract(BaseModel):
    """Vetor de features numéricas validado para inferência clássica."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    features: dict[str, float]
    entity_id: str | None = Field(default=None, min_length=1, max_length=128)
    feature_schema_version: str = Field(default="1.0", min_length=1, max_length=32)


class MLPredictionRequest(BaseModel):
    """Requisição de predição ou detecção de anomalias no ml_engine."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        str_strip_whitespace=True,
    )

    model_id: str = Field(..., min_length=2, max_length=128)
    task_type: MLTaskType
    feature_vector: FeatureVectorContract


class MLPredictionResult(BaseModel):
    """Resultado reprodutível e explicável emitido pelo ml_engine."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    app_id: str = Field(..., min_length=2, max_length=64)
    tenant_id: str = Field(..., min_length=2, max_length=64)
    trace_id: str = Field(..., min_length=4, max_length=128)
    model_id: str = Field(..., min_length=2, max_length=128)
    model_version: str = Field(..., min_length=1, max_length=32)
    task_type: MLTaskType
    score: float = Field(..., ge=0.0, le=1.0)
    label: str = Field(..., min_length=1, max_length=64)
    is_anomaly: bool
    feature_contributions: dict[str, float] = Field(default_factory=dict)
    artifact_sha256: str = Field(..., min_length=64, max_length=64)
    deterministic_seed: int = Field(..., ge=0)
    predicted_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


__all__ = [
    "FeatureVectorContract",
    "MLPredictionRequest",
    "MLPredictionResult",
    "MLTaskType",
]
