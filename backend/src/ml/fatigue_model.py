from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import joblib
import lightgbm as lgb
import numpy as np
from sklearn.calibration import CalibratedClassifierCV


@dataclass
class ModelArtifacts:
    model: CalibratedClassifierCV
    feature_names: list[str]
    version: str


class FatigueModel:
    def __init__(self, artifacts: ModelArtifacts):
        self.artifacts = artifacts

    @staticmethod
    def train(features: np.ndarray, labels: np.ndarray, feature_names: list[str], version: str) -> FatigueModel:
        base_model = lgb.LGBMClassifier(
            n_estimators=300,
            learning_rate=0.05,
            max_depth=-1,
            class_weight="balanced",
        )
        calibrated = CalibratedClassifierCV(base_model, method="sigmoid", cv=3)
        calibrated.fit(features, labels)
        return FatigueModel(ModelArtifacts(model=calibrated, feature_names=feature_names, version=version))

    def predict_risk_scores(self, features: np.ndarray) -> np.ndarray:
        probabilities = self.artifacts.model.predict_proba(features)[:, 1]
        return np.round(probabilities * 100, 2)

    def save(self, path: str) -> None:
        joblib.dump(self.artifacts, path)

    @staticmethod
    def load(path: str) -> FatigueModel:
        artifacts = joblib.load(path)
        return FatigueModel(artifacts)

    def feature_schema(self) -> Iterable[str]:
        return self.artifacts.feature_names
