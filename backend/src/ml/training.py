from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import numpy as np
from sklearn.metrics import brier_score_loss, precision_score, recall_score, roc_auc_score

from src.ml.fatigue_model import FatigueModel


@dataclass
class TrainingMetrics:
    precision: float
    recall: float
    auc_roc: float
    brier_score: float
    calibration_error: float
    trained_at: datetime


def train_model(features: np.ndarray, labels: np.ndarray, feature_names: list[str], version: str) -> tuple[FatigueModel, TrainingMetrics]:
    model = FatigueModel.train(features, labels, feature_names, version)
    predictions = model.predict_risk_scores(features) / 100.0

    precision = precision_score(labels, predictions >= 0.5, zero_division=0)
    recall = recall_score(labels, predictions >= 0.5, zero_division=0)
    auc = roc_auc_score(labels, predictions)
    brier = brier_score_loss(labels, predictions)

    # Simple calibration proxy: absolute gap between mean predicted and observed
    calibration_error = float(abs(predictions.mean() - labels.mean()))

    metrics = TrainingMetrics(
        precision=float(precision),
        recall=float(recall),
        auc_roc=float(auc),
        brier_score=float(brier),
        calibration_error=calibration_error,
        trained_at=datetime.utcnow(),
    )

    return model, metrics
