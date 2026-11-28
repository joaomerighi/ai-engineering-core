"""Executor determinístico do ml_engine com validação estrita de features."""

import math
from collections.abc import Mapping
from typing import Any

from ai_core.contracts import (
    AuditEvent,
    AuditOutcome,
    ExecutionContext,
    MLInferenceError,
    MLPredictionRequest,
    MLPredictionResult,
)
from ai_core.governance_engine import emit_audit_event, get_execution_context, get_logger
from ai_core.ml_engine.models import (
    DeterministicAnomalyDetector,
    DeterministicLinearScorer,
    ReproducibleModel,
)


def _default_models() -> dict[str, ReproducibleModel]:
    scorer = DeterministicLinearScorer.fit_synthetic(
        model_id="financial_risk_scorer_v1",
        model_version="1.0.0",
        seed=42,
    )
    anomaly = DeterministicAnomalyDetector.fit_synthetic(
        model_id="financial_anomaly_detector_v1",
        model_version="1.0.0",
        seed=42,
    )
    return {
        scorer.model_id: scorer,
        anomaly.model_id: anomaly,
    }


def _validate_features(features: Mapping[str, float], *, trace_id: str) -> dict[str, float]:
    if not features:
        raise MLInferenceError(
            "Vetor de features vazio não permitido (fail-closed).",
            details={"trace_id": trace_id},
        )
    cleaned: dict[str, float] = {}
    for k, v in features.items():
        if isinstance(v, bool):
            raise MLInferenceError(
                f"Feature '{k}' possui valor booleano inválido.",
                details={"trace_id": trace_id, "feature": k},
            )
        num = float(v)
        if not math.isfinite(num):
            raise MLInferenceError(
                f"Feature '{k}' contém valor não finito ({v!r}) — bloqueado (fail-closed).",
                details={"trace_id": trace_id, "feature": k},
            )
        cleaned[str(k)] = num
    return cleaned


class MLEngine:
    """Motor de inferência ML clássica reproduzível e auditável."""

    def __init__(
        self,
        *,
        models: Mapping[str, ReproducibleModel] | None = None,
        logger: Any | None = None,
        audit_sink: list[AuditEvent] | None = None,
    ) -> None:
        self._models: dict[str, ReproducibleModel] = (
            dict(models) if models is not None else _default_models()
        )
        self._logger = logger if logger is not None else get_logger("ml_engine")
        self._audit_sink = audit_sink

    def predict(
        self,
        request: MLPredictionRequest,
        *,
        context: ExecutionContext | None = None,
    ) -> MLPredictionResult:
        """Valida contexto/features e executa predição determinística."""
        ctx = context if context is not None else get_execution_context()
        clean_features = _validate_features(
            request.feature_vector.features,
            trace_id=ctx.trace_id,
        )

        model = self._models.get(request.model_id)
        if model is None:
            raise MLInferenceError(
                f"Modelo '{request.model_id}' não registrado no ml_engine.",
                details={"trace_id": ctx.trace_id, "model_id": request.model_id},
            )
        if model.task_type != request.task_type:
            raise MLInferenceError(
                f"TaskType '{request.task_type.value}' incompatível com modelo "
                f"'{model.model_id}' ({model.task_type.value}).",
                details={"trace_id": ctx.trace_id, "model_id": model.model_id},
            )

        output = model.predict(clean_features)
        result = MLPredictionResult(
            app_id=ctx.app_id,
            tenant_id=ctx.tenant_id,
            trace_id=ctx.trace_id,
            model_id=model.model_id,
            model_version=model.model_version,
            task_type=model.task_type,
            score=output.score,
            label=output.label,
            is_anomaly=output.is_anomaly,
            feature_contributions=output.feature_contributions,
            artifact_sha256=model.artifact_sha256,
            deterministic_seed=model.deterministic_seed,
        )

        event = AuditEvent(
            event_type="ml_predicted",
            app_id=ctx.app_id,
            tenant_id=ctx.tenant_id,
            trace_id=ctx.trace_id,
            component="ml_engine.engine",
            outcome=AuditOutcome.ALLOWED,
            reason=(
                f"Predição '{model.model_id}'={output.label} "
                f"(score={output.score}, anomaly={output.is_anomaly})."
            ),
            metadata={
                "model_id": model.model_id,
                "model_version": model.model_version,
                "task_type": model.task_type.value,
                "score": output.score,
                "label": output.label,
                "is_anomaly": output.is_anomaly,
                "artifact_sha256": model.artifact_sha256,
            },
        )
        if self._audit_sink is not None:
            self._audit_sink.append(event)
        emit_audit_event(self._logger, event)
        return result


__all__ = ["MLEngine"]
