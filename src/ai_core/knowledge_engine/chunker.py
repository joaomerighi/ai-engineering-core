"""Chunking determinístico com preservação de offsets e seções."""

import hashlib
import re
from dataclasses import dataclass

from ai_core.contracts import DocumentChunk, ExtractedDocument

_HEADING_LINE_RE = re.compile(r"^#{1,6}\s+(.+?)\s*$")


@dataclass(frozen=True, slots=True)
class ChunkingConfig:
    """Parâmetros determinísticos de particionamento de texto."""

    chunk_size: int = 400
    chunk_overlap: int = 60

    def __post_init__(self) -> None:
        if self.chunk_size <= 0:
            raise ValueError("chunk_size deve ser positivo.")
        if self.chunk_overlap < 0 or self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap deve satisfazer 0 <= chunk_overlap < chunk_size.")


def _active_section_for_offset(text: str, offset: int) -> str:
    line_end = text.find("\n", offset)
    scan_end = len(text) if line_end == -1 else line_end + 1
    prefix = text[:scan_end]
    active = "root"
    for line in prefix.split("\n"):
        match = _HEADING_LINE_RE.match(line.strip())
        if match:
            active = match.group(1).strip()
    return active


def chunk_document(
    doc: ExtractedDocument,
    *,
    config: ChunkingConfig | None = None,
) -> list[DocumentChunk]:
    """Fragmenta um ExtractedDocument de forma determinística preservando proveniência."""
    cfg = config if config is not None else ChunkingConfig()
    text = doc.normalized_text
    if not text.strip():
        return []

    chunks: list[DocumentChunk] = []
    step = cfg.chunk_size - cfg.chunk_overlap
    cursor = 0
    chunk_idx = 0
    text_len = len(text)

    while cursor < text_len:
        raw_end = min(text_len, cursor + cfg.chunk_size)
        end = raw_end
        if raw_end < text_len:
            newline_break = text.rfind("\n", cursor, raw_end)
            space_break = text.rfind(" ", cursor, raw_end)
            best_break = max(newline_break, space_break)
            if best_break > cursor + (cfg.chunk_size // 3):
                end = best_break

        slice_text = text[cursor:end].strip()
        if slice_text:
            chunk_sha = hashlib.sha256(slice_text.encode("utf-8")).hexdigest()
            chunk_id = f"chk-{doc.doc_id}-{chunk_idx:04d}-{chunk_sha[:8]}"
            section_title = _active_section_for_offset(text, cursor)
            chunks.append(
                DocumentChunk(
                    chunk_id=chunk_id,
                    doc_id=doc.doc_id,
                    app_id=doc.app_id,
                    tenant_id=doc.tenant_id,
                    filename=doc.filename,
                    chunk_index=chunk_idx,
                    section_title=section_title,
                    start_offset=cursor,
                    end_offset=end,
                    text=slice_text,
                    chunk_sha256=chunk_sha,
                )
            )
            chunk_idx += 1

        if end >= text_len:
            break
        cursor = max(cursor + 1, end - cfg.chunk_overlap if end < raw_end else cursor + step)

    return chunks


__all__ = ["ChunkingConfig", "chunk_document"]
