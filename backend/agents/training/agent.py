from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from agents.dataset import ResearchDataset


@dataclass(frozen=True, slots=True)
class ModelCandidate:
    dataset_version: str
    feature_version: str
    feature_names: tuple[str, ...]
    target_horizon_days: int
    weights: tuple[float, ...]
    intercept: float
    metrics: dict[str, float]
    baseline_accuracy: float
    feature_importance: dict[str, float]
    status: str

    def predict_probability(self, features: np.ndarray) -> np.ndarray:
        scores = features @ np.asarray(self.weights) + self.intercept
        return 1 / (1 + np.exp(-np.clip(scores, -30, 30)))


class TrainingAgent:
    name = "TRAINING_AGENT"

    def train(self, dataset: ResearchDataset) -> ModelCandidate:
        if len(dataset.targets) < 30 or len(np.unique(dataset.targets)) < 2:
            return ModelCandidate(
                dataset.version,
                dataset.feature_version,
                dataset.feature_names,
                dataset.target_horizon_days,
                tuple(0.0 for _ in dataset.feature_names),
                0.0,
                {},
                0.0,
                {},
                "REJECTED",
            )
        split = max(1, int(len(dataset.targets) * 0.8))
        x_train, x_valid = dataset.features[:split], dataset.features[split:]
        y_train, y_valid = dataset.targets[:split], dataset.targets[split:]
        means = x_train.mean(axis=0)
        stds = x_train.std(axis=0)
        stds[stds == 0] = 1
        x_train_scaled = (x_train - means) / stds
        x_valid_scaled = (x_valid - means) / stds
        weights = np.zeros(x_train.shape[1])
        intercept = 0.0
        learning_rate = 0.05
        for _ in range(500):
            scores = x_train_scaled @ weights + intercept
            probabilities = 1 / (1 + np.exp(-np.clip(scores, -30, 30)))
            error = probabilities - y_train
            weights -= learning_rate * ((x_train_scaled.T @ error) / len(y_train) + 0.001 * weights)
            intercept -= learning_rate * float(error.mean())
        probabilities = 1 / (
            1 + np.exp(-np.clip(x_valid_scaled @ weights + intercept, -30, 30))
        )
        predictions = (probabilities >= 0.5).astype(int)
        baseline_class = int(y_train.mean() >= 0.5)
        baseline = float((y_valid == baseline_class).mean()) if len(y_valid) else 0.0
        metrics = self._metrics(y_valid, predictions, probabilities)
        # Convert standardized coefficients back to raw-feature coefficients.
        raw_weights = weights / stds
        raw_intercept = intercept - float(np.sum(weights * means / stds))
        status = (
            "VALIDATED"
            if metrics.get("balanced_accuracy", 0) >= 0.52
            and metrics.get("accuracy", 0) >= baseline
            else "REJECTED"
        )
        return ModelCandidate(
            dataset.version,
            dataset.feature_version,
            dataset.feature_names,
            dataset.target_horizon_days,
            tuple(float(value) for value in raw_weights),
            raw_intercept,
            metrics,
            baseline,
            {
                name: abs(float(value))
                for name, value in zip(dataset.feature_names, raw_weights, strict=True)
            },
            status,
        )

    @staticmethod
    def _metrics(
        truth: np.ndarray, predictions: np.ndarray, probabilities: np.ndarray
    ) -> dict[str, float]:
        if len(truth) == 0:
            return {}
        tp = int(((predictions == 1) & (truth == 1)).sum())
        tn = int(((predictions == 0) & (truth == 0)).sum())
        fp = int(((predictions == 1) & (truth == 0)).sum())
        fn = int(((predictions == 0) & (truth == 1)).sum())
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        specificity = tn / (tn + fp) if tn + fp else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        positives = probabilities[truth == 1]
        negatives = probabilities[truth == 0]
        auc = (
            float(np.mean([p > n for p in positives for n in negatives]))
            if len(positives) and len(negatives)
            else 0.5
        )
        return {
            "accuracy": float((truth == predictions).mean()),
            "balanced_accuracy": (recall + specificity) / 2,
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "roc_auc": auc if math.isfinite(auc) else 0.5,
        }

