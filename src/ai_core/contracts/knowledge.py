"""Contratos imutáveis de chunking, citações e recuperação do knowledge_engine."""

from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field

from ai_core.contracts.ai import PromptSpec


class DocumentChunk(BaseModel):
    """Fragmento determinístico e rastreável indexado no knowledge_engine."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    chunk_id: str = Field(..., min_length=4, max_length=128)
    doc_id: str = Field(..., min_length=2, max_length=128)
    app_id: str = Field(..., min_length=2, max_length=64)
    tenant_id: str = Field(..., min_length=2, max_length=64)
    filename: str = Field(..., min_length=1, max_length=255)
    chunk_index: int = Field(..., ge=0)
    section_title: str = Field(default="root", min_length=1, max_length=255)
    start_offset: int = Field(..., ge=0)
    end_offset: int = Field(..., ge=0)
    text: str = Field(..., min_length=1)
    chunk_sha256: str = Field(..., min_length=64, max_length=64)


class CitationSource(BaseModel):
    """Proveniência obrigatória associada a cada evidência recuperada."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    doc_id: str = Field(..., min_length=2, max_length=128)
    chunk_id: str = Field(..., min_length=4, max_length=128)
    filename: str = Field(..., min_length=1, max_length=255)
    section_title: str = Field(..., min_length=1, max_length=255)
    excerpt: str = Field(..., min_length=1)
    score: float = Field(..., ge=0.0, le=1.0)


class KnowledgeQuery(BaseModel):
    """Consulta isolada por (app_id, tenant_id) no knowledge_engine."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        str_strip_whitespace=True,
    )

    query_text: str = Field(..., min_length=2, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=20)
    min_score: float = Field(default=0.15, ge=0.0, le=1.0)
    synthesize_with_ai: bool = False
    prompt_spec: PromptSpec | None = None


class KnowledgeAnswer(BaseModel):
    """Resposta com citações obrigatórias ou abstenção explícita quando sem suporte."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    app_id: str = Field(..., min_length=2, max_length=64)
    tenant_id: str = Field(..., min_length=2, max_length=64)
    trace_id: str = Field(..., min_length=4, max_length=128)
    query_text: str = Field(..., min_length=2, max_length=1000)
    grounded: bool
    answer_text: str
    citations: list[CitationSource] = Field(default_factory=list)
    abstention_reason: str | None = None
    simulated: bool = True
    answered_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


__all__ = [
    "CitationSource",
    "DocumentChunk",
    "KnowledgeAnswer",
    "KnowledgeQuery",
]
