"""Calendar month effect — turn-of-month and month-end windows.

Fail-closed on missing date index.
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
class CalendarMonthEffectStrategy(Strategy):
    required_indicators = ["close"]
    name = "calendar_month_effect"
    description = "Calendar month effect: turn-of-month window"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.tom_days: int = int(self._parameters.get("tom_days", 4))
        self.momentum_bars: int = int(self._parameters.get("momentum_bars", 5))

    def generate_signal(self, data, **kwargs):
        try:
            if not hasattr(data, "iloc") or data is None or data.empty:
                return self._hold("No data")
            if "close" not in set(data.columns):
                return self._hold("Missing close")
            c = data["close"].astype(float)
            if len(c) < self.momentum_bars + 2:
                return self._hold("Insufficient data")
            idx = getattr(data, "index", None)
            if idx is None or len(idx) == 0:
                return self._hold("No date index")
            try:
                dom = int(pd.to_datetime(idx[-1]).day)
            except Exception:
                return self._hold("Bad date index")
            in_window = (dom <= self.tom_days) or (dom >= 28)
            if not in_window:
                return self._hold(f"Outside TOM window (dom={dom})")
            move = float(c.iloc[-1] / c.iloc[-1 - self.momentum_bars] - 1.0)
            price = float(c.iloc[-1])
            if move > 0:
                conf = min(abs(move) * 5.0 + 0.2, 1.0)
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.BUY, confidence=round(conf, 4), entry_price=round(price, 6),
                    reasoning=f"TOM window (dom={dom}) + up momentum {move:.2%}",
                    indicators={"dom": dom, "move": round(move, 4)})
            if move < 0:
                conf = min(abs(move) * 5.0 + 0.2, 1.0)
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.SELL, confidence=round(conf, 4), entry_price=round(price, 6),
                    reasoning=f"TOM window (dom={dom}) + down momentum {move:.2%}",
                    indicators={"dom": dom, "move": round(move, 4)})
            return self._hold("TOM window but flat")
        except Exception as exc:
            logger.error("CalendarMonth error: %s", exc)
            return self._hold(f"Error: {exc}")

    def _hold(self, reason, indicators=None):
        return StrategySignal(strategy_name=self.name, direction=SignalDirection.HOLD,
            reasoning=reason, indicators=indicators or {})
