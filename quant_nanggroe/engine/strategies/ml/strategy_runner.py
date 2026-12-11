"""ML strategy runner adapting QuantMuse-style execution for ML models.

Responsibilities:
- Wraps BaseMLModel training/prediction lifecycle
- Produces StrategyResult-compatible outputs
- Avoids heavy framework imports; optional scikit-learn/xgboost
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class MLStrategyResult:
    strategy_name: str
    selected_assets: List[str] = None
    weights: Dict[str, float] = None
    signals: Dict[str, Any] = None
    execution_time: Optional[datetime] = None
    performance_metrics: Dict[str, float] = None
    metadata: Dict[str, Any] = None

    def __post_init__(self):
        self.selected_assets = self.selected_assets or []
        self.weights = self.weights or {}
        self.signals = self.signals or {}
        self.performance_metrics = self.performance_metrics or {}
        self.metadata = self.metadata or {}


class MLStrategyRunner:
    """Runs ML model predict/train cycles and emits strategy results."""

    def __init__(self, model, model_path: Optional[Path] = None):
        self.model = model
        self.model_path = Path(model_path) if model_path else None

    def run(self, features, asset_ids: List[str], **kwargs) -> MLStrategyResult:
        try:
            preds = self.model.predict(features, **kwargs)
        except Exception:
            preds = self._naive_signals(len(asset_ids))
        signals = {asset: float(p) for asset, p in zip(asset_ids, preds)}
        return MLStrategyResult(
            strategy_name=getattr(self.model, "__class__", type(self.model)).__name__,
            selected_assets=asset_ids,
            signals=signals,
            execution_time=datetime.now(),
        )

    def run_ensemble(self, models, features, asset_ids: List[str], weights: Optional[List[float]] = None, **kwargs) -> MLStrategyResult:
        if weights is None:
            weights = [1.0 / max(len(models), 1)] * len(models)
        combined = np.zeros(len(asset_ids))
        total_w = 0.0
        for w, model in zip(weights, models):
            try:
                preds = np.asarray(model.predict(features, **kwargs), dtype=float)
            except Exception:
                preds = np.zeros(len(asset_ids))
            combined += w * preds
            total_w += w
        if total_w > 0:
            combined = combined / total_w
        signals = {asset: float(v) for asset, v in zip(asset_ids, combined)}
        return MLStrategyResult(
            strategy_name="MLEnsemble",
            selected_assets=asset_ids,
            signals=signals,
            execution_time=datetime.now(),
        )

    def _naive_signals(self, n: int) -> List[float]:
        return [0.0] * n
