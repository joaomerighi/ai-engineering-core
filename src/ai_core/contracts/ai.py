"""Contratos imutáveis do Model Gateway centralizado (ai_engine)."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ai_core.contracts.data import NormalizedDataContract


class PromptSpec(BaseModel):
    """Especificação versionada de prompt consumida pelo Model Gateway."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        str_strip_whitespace=True,
    )

    prompt_id: str = Field(
        ...,
        min_length=2,
        max_length=128,
        pattern=r"^[a-z0-9][a-z0-9_.-]{1,127}$",
    )
    prompt_version: str = Field(..., min_length=1, max_length=32)
    system_instruction: str = Field(..., min_length=1, max_length=4000)
    user_template: str = Field(..., min_length=1, max_length=8000)


class ModelInferenceRequest(BaseModel):
    """Requisição tipada de inferência usando exclusivamente payload já sanitizado."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        str_strip_whitespace=True,
    )

    prompt: PromptSpec
    sanitized_payload: NormalizedDataContract
    output_schema_name: str = Field(..., min_length=2, max_length=128)
    max_output_tokens: int = Field(default=512, ge=16, le=8192)
    temperature: float = Field(default=0.0, ge=0.0, le=1.0)
    estimated_tokens: int = Field(default=256, gt=0)


class ModelUsageMetrics(BaseModel):
    """Telemetria de consumo e latência por invocação do Model Gateway."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    provider: str = Field(..., min_length=2, max_length=64)
    model_name: str = Field(..., min_length=2, max_length=128)
    tokens_in: int = Field(..., ge=0)
    tokens_out: int = Field(..., ge=0)
    latency_ms: float = Field(..., ge=0.0)
    simulated: bool
    attempts: int = Field(..., ge=1)


class ModelInferenceCandidate(BaseModel):
    """Candidato probabilístico validado contra Pydantic v2 (untrusted até decision_engine)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    app_id: str = Field(..., min_length=2, max_length=64)
    tenant_id: str = Field(..., min_length=2, max_length=64)
    trace_id: str = Field(..., min_length=4, max_length=128)
    parsed_output: dict[str, Any]
    confidence: float = Field(..., ge=0.0, le=1.0)
    prompt_id: str = Field(..., min_length=2, max_length=128)
    prompt_version: str = Field(..., min_length=1, max_length=32)
    usage: ModelUsageMetrics
    raw_response_sha256: str = Field(..., min_length=64, max_length=64)
    warnings: list[str] = Field(default_factory=list)


__all__ = [
    "ModelInferenceCandidate",
    "ModelInferenceRequest",
    "ModelUsageMetrics",
    "PromptSpec",
]
