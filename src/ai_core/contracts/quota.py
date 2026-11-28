"""Contratos de orçamento, requisição e resultado de verificação de cotas FinOps."""

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from ai_core.contracts.context import LLMMode
from ai_core.contracts.errors import GovernanceErrorCode


class QuotaResource(StrEnum):
    """Recursos monitorados pelo QuotaGuard (ADR-004)."""

    LLM_REQUESTS = "llm_requests"
    LLM_TOKENS = "llm_tokens"
    DATASTORE_OPS = "datastore_ops"


class QuotaWindow(StrEnum):
    """Janelas temporais suportadas para contabilização de cotas."""

    MINUTE = "minute"
    DAY = "day"


class QuotaScope(BaseModel):
    """Chave composta que isola orçamento por Product Lab, tenant, recurso e janela."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        str_strip_whitespace=True,
    )

    app_id: str = Field(..., min_length=2, max_length=64, pattern=r"^[a-z0-9][a-z0-9_-]{1,63}$")
    tenant_id: str = Field(
        ...,
        min_length=2,
        max_length=64,
        pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._-]{1,63}$",
    )
    resource: QuotaResource
    window: QuotaWindow = QuotaWindow.DAY

    @property
    def key(self) -> str:
        """Retorna a chave determinística de particionamento da cota."""
        return f"{self.app_id}:{self.tenant_id}:{self.resource.value}:{self.window.value}"


class QuotaBudget(BaseModel):
    """Teto máximo permitido para um escopo específico de cota."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    scope: QuotaScope
    limit: int = Field(..., ge=0)


class QuotaCheckRequest(BaseModel):
    """Solicitação de reserva/consumo de unidades de cota antes de uma operação."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        str_strip_whitespace=True,
    )

    resource: QuotaResource
    units: int = Field(..., gt=0)
    window: QuotaWindow = QuotaWindow.DAY
    operation: str = Field(..., min_length=1, max_length=128)


class QuotaCheckResult(BaseModel):
    """Resultado auditável da avaliação de cota pelo QuotaGuard."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    allowed: bool
    scope: QuotaScope
    units_requested: int = Field(..., ge=0)
    units_consumed: int = Field(..., ge=0)
    limit: int = Field(..., ge=0)
    remaining: int = Field(..., ge=0)
    llm_mode: LLMMode
    simulated: bool = False
    reason: str = Field(..., min_length=1, max_length=256)
    error_code: GovernanceErrorCode | None = None
    checked_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


__all__ = [
    "QuotaBudget",
    "QuotaCheckRequest",
    "QuotaCheckResult",
    "QuotaResource",
    "QuotaScope",
    "QuotaWindow",
]
