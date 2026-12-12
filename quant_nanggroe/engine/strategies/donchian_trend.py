"""Donchian channel breakout — trend following on channel highs/lows.

Buy on breakout above N-bar high, sell on breakdown below N-bar low.
Fail-closed on missing data.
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
class DonchianTrendStrategy(Strategy):
    required_indicators = ["high", "low", "close"]
    name = "donchian_trend"
    description = "Donchian channel breakout trend follower"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.period: int = int(self._parameters.get("period", 20))

    def generate_signal(self, data, **kwargs):
        try:
            if not hasattr(data, "iloc") or data is None or data.empty:
                return self._hold("No data")
            need = {"high", "low", "close"}
            if not need.issubset(set(data.columns)):
                return self._hold("Missing HLC columns")
            h = data["high"].astype(float)
            l = data["low"].astype(float)
            c = data["close"].astype(float)
            if len(c) < self.period + 2:
                return self._hold("Insufficient data")
            upper = float(h.iloc[-self.period - 1:-1].max())
            lower = float(l.iloc[-self.period - 1:-1].min())
            price = float(c.iloc[-1])
            if not np.isfinite(upper) or not np.isfinite(lower):
                return self._hold("Non-finite channel")
            if price > upper:
                conf = min((price / upper - 1.0) * 10.0 + 0.3, 1.0)
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.BUY, confidence=round(conf, 4), entry_price=round(price, 6),
                    reasoning=f"Donchian breakout up: {price:.4f} > {upper:.4f}",
                    indicators={"upper": round(upper, 4), "lower": round(lower, 4)})
            if price < lower:
                conf = min((lower / price - 1.0) * 10.0 + 0.3, 1.0)
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.SELL, confidence=round(conf, 4), entry_price=round(price, 6),
                    reasoning=f"Donchian breakdown: {price:.4f} < {lower:.4f}",
                    indicators={"upper": round(upper, 4), "lower": round(lower, 4)})
            return self._hold(f"Inside channel [{lower:.4f}, {upper:.4f}]")
        except Exception as exc:
            logger.error("Donchian error: %s", exc)
            return self._hold(f"Error: {exc}")

    def _hold(self, reason, indicators=None):
        return StrategySignal(strategy_name=self.name, direction=SignalDirection.HOLD,
            reasoning=reason, indicators=indicators or {})
