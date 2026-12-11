"""ML strategy integrating QNA base contract with FreqAI-like training hooks."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np
import pandas as pd

from quant_nanggroe.engine.strategies.base import (
    SignalDirection,
    SignalStrength,
    Strategy,
    StrategyParameters,
    StrategySignal,
)
from quant_nanggroe.engine.strategies.ml.model_interface import BaseMLModel, ModelArtifact
from quant_nanggroe.engine.strategies.ml.models import XGBoostReturnModel
from quant_nanggroe.engine.strategies.registry import StrategyRegistry

logger = logging.getLogger(__name__)


def _to_frame(X) -> pd.DataFrame:
    if isinstance(X, pd.DataFrame):
        return X
    if hasattr(X, "to_frame"):
        return X.to_frame()
    return pd.DataFrame(X)


@StrategyRegistry.register
class XGBoostAlphaMLStrategy(Strategy):
    required_indicators = ["close", "high", "low", "volume"]
    name = "xgboost_alpha_ml"
    description = "XGBoost return-regression strategy with engineered features"
    strategy_type = "ml"

    def __init__(self, parameters=None, **kwargs):
        super().__init__(parameters=parameters, **kwargs)
        self.model = XGBoostReturnModel()
        self._feature_cols = ["close", "high", "low", "volume"]

    def train(self, data: Dict[str, Any]) -> ModelArtifact:
        frame = self._build_feature_frame(data)
        target = self._build_target(data)
        # Label at bar i is the return i -> i+1 (build_target), so feature row i
        # must be the bar-i features.  Align explicitly on the label index rather
        # than truncating positionally, which silently assumes labels start at 0
        # and stay contiguous (see tests/test_ml_label_alignment.py).
        common = frame.index.intersection(target.index)
        if len(common) < 2:
            raise ValueError("not enough aligned history to train XGBoostAlphaMLStrategy")
        frame = frame.loc[common]
        target = target.loc[common]
        X = frame[self._feature_cols]
        y = target
        self.model.fit(X, y)
        save_path = Path("data") / "models" / f"{self.name}.json"
        self.model.save(save_path)
        return self.model.build_artifact()

    def generate_signal(self, data: Dict[str, Any], model_path: Optional[Path] = None, **kwargs) -> StrategySignal:
        if model_path:
            try:
                meta_path = model_path.with_suffix(".meta.json")
                self.model.load(ModelArtifact(model_path=model_path, metadata_path=meta_path))
            except Exception:
                logger.debug("ML model load failed; using current instance")
        frame = self._build_feature_frame(data)
        X = frame[self._feature_cols]
        try:
            preds = np.asarray(self.model.predict(X))
        except Exception:
            preds = np.zeros(len(X))
        latest = float(preds[-1]) if len(preds) else 0.0
        direction = (
            SignalDirection.BUY if latest > 0
            else SignalDirection.SELL if latest < 0
            else SignalDirection.HOLD
        )
        strength = (
            SignalStrength.STRONG if abs(latest) > 0.05
            else SignalStrength.MODERATE if abs(latest) > 0
            else SignalStrength.WEAK
        )
        return StrategySignal(
            strategy_name=self.name,
            symbol=str(data.get("symbol", "")),
            direction=direction,
            strength=strength,
            confidence=min(abs(latest), 1.0),
            indicators={"prediction": latest},
        )

    def _build_feature_frame(self, data: Dict[str, Any]) -> pd.DataFrame:
        close = pd.Series(data.get("close", []))
        high = pd.Series(data.get("high", []))
        low = pd.Series(data.get("low", []))
        volume = pd.Series(data.get("volume", []))
        frame = pd.DataFrame(
            {
                "close": close,
                "high": high,
                "low": low,
                "volume": volume,
            }
        ).dropna()
        return frame

    def _build_target(self, data: Dict[str, Any]) -> pd.Series:
        close = pd.Series(data.get("close", [])).dropna()
        if len(close) < 2:
            return pd.Series([], dtype=float)
        target = close.pct_change().shift(-1)
        return target.dropna()
