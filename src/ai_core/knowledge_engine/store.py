"""Armazenamento isolado por (app_id, tenant_id) para chunks do knowledge_engine."""

from collections.abc import Sequence
from threading import RLock
from typing import Protocol

from ai_core.contracts import DocumentChunk


class KnowledgeIndexStore(Protocol):
    """Protocolo de índice estritamente particionado por (app_id, tenant_id)."""

    def upsert_chunks(
        self,
        app_id: str,
        tenant_id: str,
        chunks: Sequence[DocumentChunk],
    ) -> int:
        """Indexa ou substitui chunks exclusivamente dentro do namespace do tenant."""

    def list_chunks(self, app_id: str, tenant_id: str) -> list[DocumentChunk]:
        """Lista exclusivamente chunks pertencentes ao namespace (app_id, tenant_id)."""


class InMemoryKnowledgeStore:
    """Índice em memória thread-safe com isolamento físico por chave (app_id, tenant_id)."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._namespaces: dict[tuple[str, str], dict[str, DocumentChunk]] = {}

    def upsert_chunks(
        self,
        app_id: str,
        tenant_id: str,
        chunks: Sequence[DocumentChunk],
    ) -> int:
        with self._lock:
            ns_key = (app_id, tenant_id)
            bucket = self._namespaces.setdefault(ns_key, {})
            for chunk in chunks:
                if chunk.app_id != app_id or chunk.tenant_id != tenant_id:
                    raise ValueError("Chunk diverge do namespace (app_id, tenant_id) de destino.")
                bucket[chunk.chunk_id] = chunk
            return len(chunks)

    def list_chunks(self, app_id: str, tenant_id: str) -> list[DocumentChunk]:
        with self._lock:
            bucket = self._namespaces.get((app_id, tenant_id), {})
            return list(bucket.values())


__all__ = ["InMemoryKnowledgeStore", "KnowledgeIndexStore"]
