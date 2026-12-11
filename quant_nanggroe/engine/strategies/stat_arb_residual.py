"""Residual stat-arb — mean reversion of residual vs a benchmark.

Uses price ratio to a rolling mean of itself as a residual proxy. Buy when
ratio is below mean (oversold residual), sell when above. Fail-closed.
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
class StatArbResidualStrategy(Strategy):
    required_indicators = ["close"]
    name = "stat_arb_residual"
    description = "Residual stat-arb: mean reversion of price vs rolling mean"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.lookback: int = int(self._parameters.get("lookback", 60))
        self.z_threshold: float = float(self._parameters.get("z_threshold", 1.5))

    def generate_signal(self, data, **kwargs):
        try:
            if not hasattr(data, "iloc") or data is None or data.empty:
                return self._hold("No data")
            if "close" not in set(data.columns):
                return self._hold("Missing close")
            c = data["close"].astype(float)
            if len(c) < self.lookback + 2:
                return self._hold("Insufficient data")
            mean = c.rolling(self.lookback).mean()
            std = c.rolling(self.lookback).std()
            m = float(mean.iloc[-1])
            s = float(std.iloc[-1])
            price = float(c.iloc[-1])
            if not (np.isfinite(m) and np.isfinite(s)) or s <= 0:
                return self._hold("Non-finite stats")
            z = (price - m) / s
            if not np.isfinite(z):
                return self._hold("Non-finite z")
            if z <= -self.z_threshold:
                conf = min(abs(z) / (self.z_threshold * 2), 1.0)
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.BUY, confidence=round(conf, 4), entry_price=round(price, 6),
                    reasoning=f"Residual oversold z={z:.2f} <= -{self.z_threshold}",
                    indicators={"z": round(z, 4), "mean": round(m, 4)})
            if z >= self.z_threshold:
                conf = min(abs(z) / (self.z_threshold * 2), 1.0)
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.SELL, confidence=round(conf, 4), entry_price=round(price, 6),
                    reasoning=f"Residual overbought z={z:.2f} >= {self.z_threshold}",
                    indicators={"z": round(z, 4), "mean": round(m, 4)})
            return self._hold(f"Residual neutral z={z:.2f}")
        except Exception as exc:
            logger.error("StatArbResidual error: %s", exc)
            return self._hold(f"Error: {exc}")

    def _hold(self, reason, indicators=None):
        return StrategySignal(strategy_name=self.name, direction=SignalDirection.HOLD,
            reasoning=reason, indicators=indicators or {})
