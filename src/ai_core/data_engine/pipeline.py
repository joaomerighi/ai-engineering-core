"""Pipeline determinístico de validação, normalização e pré-mascaramento do data_engine."""

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from ai_core.contracts import (
    AuditEvent,
    AuditOutcome,
    DataPayloadContract,
    DataValidationError,
    ExecutionContext,
    NormalizedDataContract,
    QuotaCheckRequest,
    QuotaResource,
    QuotaWindow,
)
from ai_core.data_engine.masking import mask_records
from ai_core.governance_engine import (
    QuotaGuard,
    emit_audit_event,
    get_execution_context,
    get_logger,
)


@dataclass(frozen=True, slots=True)
class DataEngineConfig:
    """Limites determinísticos de ingestão para proteção de memória e cotas."""

    max_records: int = 500
    max_payload_bytes: int = 256_000
    lowercase_keys: bool = True


class DataEngine:
    """Valida, normaliza e mascara dados antes da camada probabilística (ai_engine)."""

    def __init__(
        self,
        *,
        config: DataEngineConfig | None = None,
        quota_guard: QuotaGuard | None = None,
        logger: Any | None = None,
        audit_sink: list[AuditEvent] | None = None,
    ) -> None:
        self._config = config if config is not None else DataEngineConfig()
        self._quota_guard = quota_guard
        self._logger = logger if logger is not None else get_logger("data_engine")
        self._audit_sink = audit_sink

    def process(
        self,
        payload: DataPayloadContract,
        *,
        context: ExecutionContext | None = None,
    ) -> NormalizedDataContract:
        """Executa validação, checagem opcional de cota, normalização e mascaramento LGPD."""
        ctx = context if context is not None else get_execution_context()

        if not payload.records and not payload.allow_empty:
            raise DataValidationError(
                "Payload vazio não permitido quando allow_empty=False.",
                details={"trace_id": ctx.trace_id, "source_type": payload.source_type.value},
            )

        if len(payload.records) > self._config.max_records:
            raise DataValidationError(
                f"Quantidade de registros ({len(payload.records)}) excede o limite "
                f"({self._config.max_records}).",
                details={"trace_id": ctx.trace_id, "record_count": len(payload.records)},
            )

        raw_serialized = json.dumps(
            payload.records,
            sort_keys=True,
            default=str,
            ensure_ascii=False,
        ).encode("utf-8")
        if len(raw_serialized) > self._config.max_payload_bytes:
            raise DataValidationError(
                f"Tamanho do payload ({len(raw_serialized)} bytes) excede o limite "
                f"({self._config.max_payload_bytes} bytes).",
                details={"trace_id": ctx.trace_id, "payload_bytes": len(raw_serialized)},
            )

        if self._quota_guard is not None:
            self._quota_guard.check_and_consume(
                QuotaCheckRequest(
                    resource=QuotaResource.DATASTORE_OPS,
                    units=1,
                    window=QuotaWindow.DAY,
                    operation=f"data_engine.process.{payload.source_type.value}",
                ),
                context=ctx,
            )

        normalized_records, masking_report = mask_records(
            payload.records,
            lowercase_keys=self._config.lowercase_keys,
        )
        canonical_json = json.dumps(
            normalized_records,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        payload_sha256 = hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()

        normalized = NormalizedDataContract(
            app_id=ctx.app_id,
            tenant_id=ctx.tenant_id,
            trace_id=ctx.trace_id,
            source_type=payload.source_type,
            schema_version=payload.schema_version,
            payload_sha256=payload_sha256,
            normalized_records=normalized_records,
            masking_report=masking_report,
        )

        event = AuditEvent(
            event_type="data_normalized",
            app_id=ctx.app_id,
            tenant_id=ctx.tenant_id,
            trace_id=ctx.trace_id,
            component="data_engine.pipeline",
            outcome=AuditOutcome.ALLOWED,
            reason=(
                f"Payload normalizado ({len(normalized_records)} registros, "
                f"masked_fields={masking_report.masked_fields_count})."
            ),
            metadata={
                "source_type": payload.source_type.value,
                "record_count": len(normalized_records),
                "payload_sha256": payload_sha256,
                "masking_applied": masking_report.masking_applied,
                "masked_fields_count": masking_report.masked_fields_count,
                "redacted_categories": list(masking_report.redacted_categories),
            },
        )
        if self._audit_sink is not None:
            self._audit_sink.append(event)
        emit_audit_event(self._logger, event)
        return normalized


__all__ = ["DataEngine", "DataEngineConfig"]
