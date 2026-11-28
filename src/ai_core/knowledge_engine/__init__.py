"""Knowledge Engine — Chunking determinístico, índice por tenant e RAG auditável."""

from ai_core.knowledge_engine.chunker import ChunkingConfig, chunk_document
from ai_core.knowledge_engine.retriever import KnowledgeEngine
from ai_core.knowledge_engine.store import InMemoryKnowledgeStore, KnowledgeIndexStore

__all__ = [
    "ChunkingConfig",
    "InMemoryKnowledgeStore",
    "KnowledgeEngine",
    "KnowledgeIndexStore",
    "chunk_document",
]
