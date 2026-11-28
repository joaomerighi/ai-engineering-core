"""Modelos determinísticos e reprodutíveis em Python puro para o ml_engine."""

import hashlib
import json
import math
import random
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from ai_core.contracts import MLTaskType


@dataclass(frozen=True, slots=True)
class ModelOutput:
    """Saída interna padronizada de um modelo clássico."""

    score: float
    label: str
    is_anomaly: bool
    feature_contributions: dict[str, float]


class ReproducibleModel(Protocol):
    """Protocolo para modelos clássicos versionados e reproduzíveis."""

    @property
    def model_id(self) -> str: ...

    @property
    def model_version(self) -> str: ...

    @property
    def task_type(self) -> MLTaskType: ...

    @property
    def deterministic_seed(self) -> int: ...

    @property
    def artifact_sha256(self) -> str: ...

    def predict(self, features: Mapping[str, float]) -> ModelOutput:
        """Executa inferência determinística sobre features validadas."""


class DeterministicLinearScorer:
    """Classificador/scorer logístico determinístico com pesos versionados."""

    def __init__(
        self,
        *,
        model_id: str,
        model_version: str,
        weights: Mapping[str, float],
        bias: float = 0.0,
        threshold: float = 0.5,
        positive_label: str = "high_risk",
        negative_label: str = "low_risk",
        task_type: MLTaskType = MLTaskType.CLASSIFICATION,
        deterministic_seed: int = 42,
    ) -> None:
        self._model_id = model_id
        self._model_version = model_version
        self._weights = {str(k): float(v) for k, v in sorted(weights.items())}
        self._bias = float(bias)
        self._threshold = float(threshold)
        self._positive_label = positive_label
        self._negative_label = negative_label
        self._task_type = task_type
        self._seed = deterministic_seed
        artifact_payload = json.dumps(
            {
                "model_id": self._model_id,
                "model_version": self._model_version,
                "weights": self._weights,
                "bias": self._bias,
                "threshold": self._threshold,
                "seed": self._seed,
            },
            sort_keys=True,
        )
        self._artifact_sha256 = hashlib.sha256(artifact_payload.encode("utf-8")).hexdigest()

    @classmethod
    def fit_synthetic(
        cls,
        *,
        model_id: str = "synthetic_linear_v1",
        model_version: str = "1.0.0",
        feature_names: tuple[str, ...] = ("amount_norm", "velocity_24h", "account_age_inv"),
        seed: int = 42,
    ) -> "DeterministicLinearScorer":
        """Calibra pesos deterministicamente em dataset sintético offline (custo $0.00)."""
        rng = random.Random(seed)
        weights = {name: round(rng.uniform(0.4, 1.6), 4) for name in feature_names}
        return cls(
            model_id=model_id,
            model_version=model_version,
            weights=weights,
            bias=-1.25,
            threshold=0.55,
            deterministic_seed=seed,
        )

    @property
    def model_id(self) -> str:
        return self._model_id

    @property
    def model_version(self) -> str:
        return self._model_version

    @property
    def task_type(self) -> MLTaskType:
        return self._task_type

    @property
    def deterministic_seed(self) -> int:
        return self._seed

    @property
    def artifact_sha256(self) -> str:
        return self._artifact_sha256

    def predict(self, features: Mapping[str, float]) -> ModelOutput:
        contributions: dict[str, float] = {}
        linear_sum = self._bias
        for fname, weight in self._weights.items():
            val = float(features.get(fname, 0.0))
            contrib = round(val * weight, 6)
            contributions[fname] = contrib
            linear_sum += val * weight

        # Sigmóide estável numericamente
        if linear_sum >= 0:
            score = 1.0 / (1.0 + math.exp(-min(linear_sum, 60.0)))
        else:
            exp_val = math.exp(max(linear_sum, -60.0))
            score = exp_val / (1.0 + exp_val)
        score = round(score, 6)
        is_positive = score >= self._threshold
        return ModelOutput(
            score=score,
            label=self._positive_label if is_positive else self._negative_label,
            is_anomaly=False,
            feature_contributions=contributions,
        )


class DeterministicAnomalyDetector:
    """Detector de anomalias estatístico (Z-score) calibrado offline com seed fixa."""

    def __init__(
        self,
        *,
        model_id: str,
        model_version: str,
        baselines: Mapping[str, tuple[float, float]],
        z_threshold: float = 2.5,
        deterministic_seed: int = 42,
    ) -> None:
        self._model_id = model_id
        self._model_version = model_version
        self._baselines = {
            str(k): (float(mean), max(1e-6, float(std)))
            for k, (mean, std) in sorted(baselines.items())
        }
        self._z_threshold = float(z_threshold)
        self._seed = deterministic_seed
        artifact_payload = json.dumps(
            {
                "model_id": self._model_id,
                "model_version": self._model_version,
                "baselines": self._baselines,
                "z_threshold": self._z_threshold,
                "seed": self._seed,
            },
            sort_keys=True,
        )
        self._artifact_sha256 = hashlib.sha256(artifact_payload.encode("utf-8")).hexdigest()

    @classmethod
    def fit_synthetic(
        cls,
        *,
        model_id: str = "financial_anomaly_detector_v1",
        model_version: str = "1.0.0",
        seed: int = 42,
    ) -> "DeterministicAnomalyDetector":
        """Gera baseline sintético offline determinístico sem dependência externa."""
        rng = random.Random(seed)
        samples_amount = [rng.gauss(150.0, 35.0) for _ in range(100)]
        samples_vel = [rng.gauss(2.0, 0.8) for _ in range(100)]
        mean_a = sum(samples_amount) / len(samples_amount)
        std_a = math.sqrt(sum((x - mean_a) ** 2 for x in samples_amount) / len(samples_amount))
        mean_v = sum(samples_vel) / len(samples_vel)
        std_v = math.sqrt(sum((x - mean_v) ** 2 for x in samples_vel) / len(samples_vel))
        return cls(
            model_id=model_id,
            model_version=model_version,
            baselines={
                "amount_norm": (round(mean_a, 4), round(std_a, 4)),
                "velocity_24h": (round(mean_v, 4), round(std_v, 4)),
            },
            z_threshold=2.5,
            deterministic_seed=seed,
        )

    @property
    def model_id(self) -> str:
        return self._model_id

    @property
    def model_version(self) -> str:
        return self._model_version

    @property
    def task_type(self) -> MLTaskType:
        return MLTaskType.ANOMALY_DETECTION

    @property
    def deterministic_seed(self) -> int:
        return self._seed

    @property
    def artifact_sha256(self) -> str:
        return self._artifact_sha256

    def predict(self, features: Mapping[str, float]) -> ModelOutput:
        z_scores: dict[str, float] = {}
        max_z = 0.0
        for fname, (mean, std) in self._baselines.items():
            val = float(features.get(fname, mean))
            z = abs(val - mean) / std
            z_scores[fname] = round(z, 6)
            if z > max_z:
                max_z = z

        normalized_score = round(min(1.0, max_z / (self._z_threshold * 2.0)), 6)
        is_anomaly = max_z >= self._z_threshold
        return ModelOutput(
            score=normalized_score,
            label="anomaly" if is_anomaly else "normal",
            is_anomaly=is_anomaly,
            feature_contributions=z_scores,
        )


__all__ = [
    "DeterministicAnomalyDetector",
    "DeterministicLinearScorer",
    "ModelOutput",
    "ReproducibleModel",
]
