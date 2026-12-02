from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.infrastructure.database.models import ModelRecord


@dataclass(frozen=True, slots=True)
class InferenceResult:
    status: str
    probability: float | None
    model_id: int | None
    model_version: int | None
    feature_version: str | None
    reason: str


class AIInferenceAgent:
    name = "AI_INFERENCE_AGENT"

    def predict(self, db: Session, features: dict[str, Any], *, scope: str = "SWING") -> InferenceResult:
        model = db.scalar(select(ModelRecord).where(
            ModelRecord.status == "PAPER_ACTIVE", ModelRecord.model_scope == scope
        ).order_by(ModelRecord.id.desc()).limit(1))
        if model is None:
            return InferenceResult("MODEL_UNAVAILABLE", None, None, None, None, "NO_ACTIVE_MODEL")
        artifact = model.artifact_json or {}
        names = artifact.get("feature_names") or []
        weights = artifact.get("weights") or []
        means = artifact.get("means") or [0.0] * len(names)
        scales = artifact.get("scales") or [1.0] * len(names)
        if not names or len(names) != len(weights):
            return InferenceResult("MODEL_ARTIFACT_INVALID", None, model.id, model.version,
                                   model.feature_version, "MISSING_WEIGHTS_OR_FEATURES")
        try:
            values = [float(features[name]) for name in names]
        except (KeyError, TypeError, ValueError):
            return InferenceResult("FEATURES_UNAVAILABLE", None, model.id, model.version,
                                   model.feature_version, "REQUIRED_FEATURE_MISSING")
        normalized = [
            (value - float(mean)) / (float(scale) if float(scale) else 1.0)
            for value, mean, scale in zip(values, means, scales, strict=True)
        ]
        score = float(artifact.get("intercept", 0.0)) + sum(
            value * float(weight) for value, weight in zip(normalized, weights, strict=True)
        )
        probability = 1.0 / (1.0 + math.exp(-max(-40.0, min(40.0, score))))
        return InferenceResult("OK", probability, model.id, model.version,
                               model.feature_version, "ACTIVE_MODEL_INFERENCE")
