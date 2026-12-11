"""Opening range breakout (ORB) — Zarattini et al.

Breakout above/below the first N minutes range with volume confirmation.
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
class OpeningRangeBreakoutStrategy(Strategy):
    required_indicators = ["open", "high", "low", "close", "volume"]
    name = "opening_range_breakout"
    description = "Opening range breakout with volume confirmation"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.range_bars: int = int(self._parameters.get("range_bars", 5))
        self.vol_mult: float = float(self._parameters.get("vol_mult", 1.3))

    def generate_signal(self, data, **kwargs):
        try:
            if not hasattr(data, "iloc") or data is None or data.empty:
                return self._hold("No data")
            need = {"open", "high", "low", "close", "volume"}
            if not need.issubset(set(data.columns)):
                return self._hold("Missing OHLCV")
            h = data["high"].astype(float)
            l = data["low"].astype(float)
            c = data["close"].astype(float)
            v = data["volume"].astype(float)
            if len(c) < self.range_bars + 2:
                return self._hold("Insufficient data")
            rng_high = float(h.iloc[:self.range_bars].max())
            rng_low = float(l.iloc[:self.range_bars].min())
            avg_vol = float(v.iloc[:self.range_bars].mean())
            cur_vol = float(v.iloc[-1])
            rel_vol = cur_vol / avg_vol if avg_vol > 0 else 0.0
            price = float(c.iloc[-1])
            if rel_vol < self.vol_mult:
                return self._hold(f"Low volume: rel_vol {rel_vol:.2f}")
            if price > rng_high:
                conf = min((price / rng_high - 1.0) * 10.0 + 0.3, 1.0)
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.BUY, confidence=round(conf, 4), entry_price=round(price, 6),
                    reasoning=f"ORB breakout up: {price:.4f} > {rng_high:.4f}",
                    indicators={"range_high": round(rng_high, 4), "range_low": round(rng_low, 4), "rel_vol": round(rel_vol, 4)})
            if price < rng_low:
                conf = min((rng_low / price - 1.0) * 10.0 + 0.3, 1.0)
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.SELL, confidence=round(conf, 4), entry_price=round(price, 6),
                    reasoning=f"ORB breakdown: {price:.4f} < {rng_low:.4f}",
                    indicators={"range_high": round(rng_high, 4), "range_low": round(rng_low, 4), "rel_vol": round(rel_vol, 4)})
            return self._hold(f"Inside range [{rng_low:.4f}, {rng_high:.4f}]")
        except Exception as exc:
            logger.error("ORB error: %s", exc)
            return self._hold(f"Error: {exc}")

    def _hold(self, reason, indicators=None):
        return StrategySignal(strategy_name=self.name, direction=SignalDirection.HOLD,
            reasoning=reason, indicators=indicators or {})
