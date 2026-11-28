"""Contratos imutáveis de contexto de execução multi-app e multi-tenant."""

import re
from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f\u2028\u2029]")


class Environment(StrEnum):
    """Ambientes suportados pelo AI Engineering Core."""

    LOCAL = "local"
    TEST = "test"
    PROD = "prod"


class LLMMode(StrEnum):
    """Modo de operação do Model Gateway conforme ADR-002 e ADR-004."""

    MOCK = "MOCK"
    GEMINI_FREE = "GEMINI_FREE"


def generate_trace_id() -> str:
    """Gera um identificador de rastreamento único ponta-a-ponta."""
    return f"trc-{uuid4().hex}"


class ExecutionContext(BaseModel):
    """Contexto imutável propagado em toda execução do Core."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        str_strip_whitespace=True,
    )

    app_id: str = Field(
        ...,
        min_length=2,
        max_length=64,
        pattern=r"^[a-z0-9][a-z0-9_-]{1,63}$",
        description="Identificador do Product Lab consumidor.",
    )
    tenant_id: str = Field(
        ...,
        min_length=2,
        max_length=64,
        pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._-]{1,63}$",
        description="Identificador da organização/cliente final dentro do Product Lab.",
    )
    trace_id: str = Field(
        ...,
        min_length=4,
        max_length=128,
        pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._:-]{3,127}$",
        description="Identificador único ponta-a-ponta para logs e auditoria.",
    )
    environment: Environment = Environment.TEST
    llm_mode: LLMMode = LLMMode.MOCK
    actor_id: str | None = Field(default=None, max_length=128)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @field_validator("actor_id")
    @classmethod
    def _validate_actor_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not value:
            raise ValueError("actor_id não pode ser string vazia.")
        if _CONTROL_CHAR_RE.search(value):
            raise ValueError("actor_id não pode conter caracteres de controle.")
        return value


__all__ = [
    "Environment",
    "ExecutionContext",
    "LLMMode",
    "generate_trace_id",
]
