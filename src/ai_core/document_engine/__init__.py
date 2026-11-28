"""Document Engine — Extração determinística offline, hash e qualidade documental."""

from ai_core.document_engine.extractor import DocumentEngine, DocumentEngineConfig
from ai_core.document_engine.parsers import PdfTextExtractor, SafeOfflinePdfExtractor

__all__ = [
    "DocumentEngine",
    "DocumentEngineConfig",
    "PdfTextExtractor",
    "SafeOfflinePdfExtractor",
]
