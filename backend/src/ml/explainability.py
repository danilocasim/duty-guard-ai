from __future__ import annotations

from typing import Any

import numpy as np
import shap

DEFAULT_LABELS: dict[str, str] = {
    "rolling_7d_hours": "Hours worked in last 7 days",
    "rolling_14d_hours": "Hours worked in last 14 days",
    "rolling_28d_hours": "Hours worked in last 28 days",
    "consecutive_shifts": "Consecutive shifts",
    "min_rest_gap_hours_7d": "Minimum rest gap in last 7 days",
}


def map_feature_label(feature_name: str) -> str:
    return DEFAULT_LABELS.get(feature_name, feature_name.replace("_", " "))


class ExplainabilityEngine:
    def __init__(self, model: Any, feature_names: list[str]):
        self.feature_names = feature_names
        self.explainer = shap.TreeExplainer(model)

    def explain(self, features: np.ndarray, top_n: int = 5) -> list[dict[str, Any]]:
        shap_values = self.explainer.shap_values(features)
        if isinstance(shap_values, list):
            shap_values = shap_values[1]
        shap_values = np.array(shap_values)[0]
        pairs = list(zip(self.feature_names, shap_values, strict=True))
        pairs.sort(key=lambda item: abs(item[1]), reverse=True)
        results = []
        for name, value in pairs[:top_n]:
            results.append(
                {
                    "factor_name": name,
                    "shap_value": float(value),
                    "human_label": map_feature_label(name),
                }
            )
        return results
