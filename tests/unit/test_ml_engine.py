"""Testes unitários e Red-Team (RT-ML-POISON) do ml_engine."""

import io
import json

import pytest

from ai_core.contracts import (
    AuditEvent,
    ExecutionContext,
    FeatureVectorContract,
    MissingExecutionContextError,
    MLInferenceError,
    MLPredictionRequest,
    MLTaskType,
)
from ai_core.governance_engine import execution_context_scope, get_logger
from ai_core.ml_engine import DeterministicAnomalyDetector, DeterministicLinearScorer, MLEngine


def test_ml_engine_requires_execution_context() -> None:
    engine = MLEngine()
    req = MLPredictionRequest(
        model_id="financial_risk_scorer_v1",
        task_type=MLTaskType.CLASSIFICATION,
        feature_vector=FeatureVectorContract(features={"amount_norm": 1.0}),
    )
    with pytest.raises(MissingExecutionContextError):
        engine.predict(req)


def test_ml_engine_reproducibility_and_explainability_with_fixed_seed() -> None:
    m1 = DeterministicLinearScorer.fit_synthetic(seed=42)
    m2 = DeterministicLinearScorer.fit_synthetic(seed=42)
    assert m1.artifact_sha256 == m2.artifact_sha256

    stream = io.StringIO()
    logger = get_logger("ml_engine.test", stream=stream)
    audit_sink: list[AuditEvent] = []
    engine = MLEngine(logger=logger, audit_sink=audit_sink)
    ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="bank-01",
        trace_id="trc-ml-01",
    )

    req = MLPredictionRequest(
        model_id="financial_risk_scorer_v1",
        task_type=MLTaskType.CLASSIFICATION,
        feature_vector=FeatureVectorContract(
            entity_id="tx-100",
            features={"amount_norm": 1.2, "velocity_24h": 0.9, "account_age_inv": 0.3},
        ),
    )
    with execution_context_scope(ctx):
        res1 = engine.predict(req)
        res2 = engine.predict(req)

    assert res1.score == res2.score
    assert res1.label == res2.label
    assert res1.artifact_sha256 == res2.artifact_sha256
    assert res1.deterministic_seed == 42
    assert set(res1.feature_contributions.keys()) == {
        "amount_norm",
        "velocity_24h",
        "account_age_inv",
    }
    assert len(audit_sink) == 2
    assert json.loads(stream.getvalue().splitlines()[0])["trace_id"] == "trc-ml-01"


def test_ml_engine_anomaly_detector_flags_outlier() -> None:
    detector = DeterministicAnomalyDetector.fit_synthetic(seed=42)
    engine = MLEngine(models={detector.model_id: detector})
    ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="bank-01",
        trace_id="trc-ml-anom-01",
    )

    normal_req = MLPredictionRequest(
        model_id=detector.model_id,
        task_type=MLTaskType.ANOMALY_DETECTION,
        feature_vector=FeatureVectorContract(features={"amount_norm": 150.0, "velocity_24h": 2.0}),
    )
    outlier_req = MLPredictionRequest(
        model_id=detector.model_id,
        task_type=MLTaskType.ANOMALY_DETECTION,
        feature_vector=FeatureVectorContract(features={"amount_norm": 950.0, "velocity_24h": 15.0}),
    )

    with execution_context_scope(ctx):
        norm_res = engine.predict(normal_req)
        out_res = engine.predict(outlier_req)

    assert norm_res.is_anomaly is False
    assert norm_res.label == "normal"
    assert out_res.is_anomaly is True
    assert out_res.label == "anomaly"


@pytest.mark.parametrize(
    "bad_features",
    [
        {},
        {"amount_norm": float("nan")},
        {"amount_norm": float("inf")},
        {"amount_norm": float("-inf")},
    ],
)
def test_rt_ml_poison_rejects_non_finite_and_empty_features_fail_closed(
    bad_features: dict[str, float],
) -> None:
    engine = MLEngine()
    ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="bank-01",
        trace_id="trc-rt-ml-poison",
    )
    req = MLPredictionRequest(
        model_id="financial_risk_scorer_v1",
        task_type=MLTaskType.CLASSIFICATION,
        feature_vector=FeatureVectorContract(features=bad_features),
    )
    with execution_context_scope(ctx):
        with pytest.raises(MLInferenceError):
            engine.predict(req)


def test_rt_ml_rejects_unknown_model_and_task_mismatch() -> None:
    engine = MLEngine()
    ctx = ExecutionContext(
        app_id="financial_ai_lab",
        tenant_id="bank-01",
        trace_id="trc-rt-ml-model",
    )
    with execution_context_scope(ctx):
        with pytest.raises(MLInferenceError):
            engine.predict(
                MLPredictionRequest(
                    model_id="nonexistent_model",
                    task_type=MLTaskType.CLASSIFICATION,
                    feature_vector=FeatureVectorContract(features={"x": 1.0}),
                )
            )
        with pytest.raises(MLInferenceError):
            engine.predict(
                MLPredictionRequest(
                    model_id="financial_risk_scorer_v1",
                    task_type=MLTaskType.ANOMALY_DETECTION,
                    feature_vector=FeatureVectorContract(features={"x": 1.0}),
                )
            )
