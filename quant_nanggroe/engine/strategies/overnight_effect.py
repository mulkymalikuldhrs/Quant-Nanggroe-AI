"""Overnight effect — gap between close and next open.

Buy when overnight gap is positive with volume; fail-closed.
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
class OvernightEffectStrategy(Strategy):
    required_indicators = ["open", "close", "volume"]
    name = "overnight_effect"
    description = "Overnight effect: trade close-to-open gap"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.lookback: int = int(self._parameters.get("lookback", 20))
        self.min_gap_pct: float = float(self._parameters.get("min_gap_pct", 0.2))

    def generate_signal(self, data, **kwargs):
        try:
            if not hasattr(data, "iloc") or data is None or data.empty:
                return self._hold("No data")
            need = {"open", "close", "volume"}
            if not need.issubset(set(data.columns)):
                return self._hold("Missing OHLCV")
            o = data["open"].astype(float)
            c = data["close"].astype(float)
            v = data["volume"].astype(float)
            if len(c) < self.lookback + 2:
                return self._hold("Insufficient data")
            prev_close = float(c.iloc[-2])
            cur_open = float(o.iloc[-1])
            if prev_close <= 0:
                return self._hold("Invalid prev close")
            gap_pct = (cur_open / prev_close - 1.0) * 100.0
            if abs(gap_pct) < self.min_gap_pct:
                return self._hold(f"Gap {gap_pct:.2f}% below min")
            avg_vol = float(v.iloc[-self.lookback:-1].mean())
            rel_vol = float(v.iloc[-1]) / avg_vol if avg_vol > 0 else 0.0
            if rel_vol < 1.0:
                return self._hold(f"Low volume: rel_vol {rel_vol:.2f}")
            price = float(c.iloc[-1])
            conf = min(abs(gap_pct) / 2.0 + 0.2, 1.0)
            if gap_pct > 0:
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.BUY, confidence=round(conf, 4), entry_price=round(price, 6),
                    reasoning=f"Overnight gap up {gap_pct:.2f}% with volume",
                    indicators={"gap_pct": round(gap_pct, 4), "rel_vol": round(rel_vol, 4)})
            return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                direction=SignalDirection.SELL, confidence=round(conf, 4), entry_price=round(price, 6),
                reasoning=f"Overnight gap down {gap_pct:.2f}% with volume",
                indicators={"gap_pct": round(gap_pct, 4), "rel_vol": round(rel_vol, 4)})
        except Exception as exc:
            logger.error("Overnight error: %s", exc)
            return self._hold(f"Error: {exc}")

    def _hold(self, reason, indicators=None):
        return StrategySignal(strategy_name=self.name, direction=SignalDirection.HOLD,
            reasoning=reason, indicators=indicators or {})
