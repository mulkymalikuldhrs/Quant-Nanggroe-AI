"""Low-volatility anomaly — buy assets with low realized volatility.

Betting against beta: lower vol assets outperform risk-adjusted. Buy when
trailing realized vol is in the lowest quantile. Fail-closed.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

import numpy as np
import pandas as pd

from quant_nanggroe.engine.strategies.base import (
    SignalDirection,
    Strategy,
    StrategyParameters,
    StrategySignal,
)
from quant_nanggroe.engine.strategies.registry import StrategyRegistry

logger = logging.getLogger(__name__)


@StrategyRegistry.register
class LowVolAnomalyStrategy(Strategy):
    required_indicators = ["close"]
    name = "low_vol_anomaly"
    description = "Low-volatility anomaly: buy when trailing vol is low"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.lookback: int = int(self._parameters.get("lookback", 63))
        self.percentile: float = float(self._parameters.get("percentile", 30))

    def generate_signal(self, data, **kwargs):
        try:
            if not hasattr(data, "iloc") or data is None or data.empty:
                return self._hold("No data")
            if "close" not in set(data.columns):
                return self._hold("Missing close")
            c = data["close"].astype(float)
            if len(c) < self.lookback + 2:
                return self._hold("Insufficient data")
            rets = c.pct_change().dropna()
            vol = float(rets.iloc[-self.lookback:].std() * np.sqrt(252))
            hist_vol = rets.rolling(self.lookback).std().dropna() * np.sqrt(252)
            if len(hist_vol) < 10:
                return self._hold("Insufficient history")
            threshold = float(np.nanpercentile(hist_vol, self.percentile))
            if not np.isfinite(vol) or not np.isfinite(threshold):
                return self._hold("Non-finite vol")
            price = float(c.iloc[-1])
            if vol <= threshold:
                conf = min((threshold - vol) / threshold if threshold > 0 else 0.0, 1.0)
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.BUY, confidence=round(max(conf, 0.1), 4), entry_price=round(price, 6),
                    reasoning=f"Low vol: {vol:.2%} <= {threshold:.2%} (p{self.percentile})",
                    indicators={"vol": round(vol, 4), "threshold": round(threshold, 4)})
            return self._hold(f"High vol: {vol:.2%} > {threshold:.2%}")
        except Exception as exc:
            logger.error("LowVol error: %s", exc)
            return self._hold(f"Error: {exc}")

    def _hold(self, reason, indicators=None):
        return StrategySignal(strategy_name=self.name, direction=SignalDirection.HOLD,
            reasoning=reason, indicators=indicators or {})
