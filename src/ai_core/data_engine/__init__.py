"""Data Engine — Validação, normalização determinística e mascaramento prévio LGPD/PII."""

from ai_core.data_engine.masking import mask_records
from ai_core.data_engine.pipeline import DataEngine, DataEngineConfig

__all__ = [
    "DataEngine",
    "DataEngineConfig",
    "mask_records",
]
