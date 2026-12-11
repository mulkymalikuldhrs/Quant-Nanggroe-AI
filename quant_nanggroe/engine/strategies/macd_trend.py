"""MACD trend — buy on bullish crossover, sell on bearish crossover.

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
class MacdTrendStrategy(Strategy):
    required_indicators = ["close"]
    name = "macd_trend"
    description = "MACD trend: bullish/bearish crossover"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.fast: int = int(self._parameters.get("fast", 12))
        self.slow: int = int(self._parameters.get("slow", 26))
        self.signal: int = int(self._parameters.get("signal", 9))

    def generate_signal(self, data, **kwargs):
        try:
            if not hasattr(data, "iloc") or data is None or data.empty:
                return self._hold("No data")
            if "close" not in set(data.columns):
                return self._hold("Missing close")
            c = data["close"].astype(float)
            if len(c) < self.slow + self.signal + 2:
                return self._hold("Insufficient data")
            ema_fast = c.ewm(span=self.fast, adjust=False).mean()
            ema_slow = c.ewm(span=self.slow, adjust=False).mean()
            macd = ema_fast - ema_slow
            sig = macd.ewm(span=self.signal, adjust=False).mean()
            hist = macd - sig
            cur_hist = float(hist.iloc[-1])
            prev_hist = float(hist.iloc[-2])
            price = float(c.iloc[-1])
            if not np.isfinite(cur_hist) or not np.isfinite(prev_hist):
                return self._hold("Non-finite MACD")
            if prev_hist <= 0 < cur_hist:
                conf = min(abs(cur_hist) * 100.0 + 0.3, 1.0)
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.BUY, confidence=round(conf, 4), entry_price=round(price, 6),
                    reasoning="MACD bullish crossover",
                    indicators={"macd": round(float(macd.iloc[-1]), 4), "signal": round(float(sig.iloc[-1]), 4), "hist": round(cur_hist, 4)})
            if prev_hist >= 0 > cur_hist:
                conf = min(abs(cur_hist) * 100.0 + 0.3, 1.0)
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.SELL, confidence=round(conf, 4), entry_price=round(price, 6),
                    reasoning="MACD bearish crossover",
                    indicators={"macd": round(float(macd.iloc[-1]), 4), "signal": round(float(sig.iloc[-1]), 4), "hist": round(cur_hist, 4)})
            return self._hold(f"MACD no crossover (hist {cur_hist:.4f})")
        except Exception as exc:
            logger.error("MACD error: %s", exc)
            return self._hold(f"Error: {exc}")

    def _hold(self, reason, indicators=None):
        return StrategySignal(strategy_name=self.name, direction=SignalDirection.HOLD,
            reasoning=reason, indicators=indicators or {})
