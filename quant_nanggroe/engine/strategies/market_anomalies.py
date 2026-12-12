"""Market anomalies strategy — calendar/structural statistical edges.

Implements turn-of-month and day-of-week windows as candidate anomalies.
Fail-closed: requires date index and sufficient history; emits HOLD otherwise.
"""

from __future__ import annotations

import logging
from datetime import datetime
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
class MarketAnomaliesStrategy(Strategy):
    """Calendar/structural anomaly windows (turn-of-month, day-of-week)."""
    required_indicators = ["close"]

    name = "market_anomalies"
    description = "Calendar anomalies: turn-of-month and day-of-week windows"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.lookback: int = int(self._parameters.get("lookback", 60))
        self.tom_window: int = int(self._parameters.get("tom_window", 3))  # turn-of-month days
        self.momentum_bars: int = int(self._parameters.get("momentum_bars", 5))

    def _day_of_month(self, data: Any) -> Optional[int]:
        idx = getattr(data, "index", None)
        if idx is None or len(idx) == 0:
            return None
        last = idx[-1]
        try:
            if hasattr(last, "day"):
                return int(last.day)
            dt = pd.to_datetime(last)
            return int(dt.day)
        except Exception:
            return None

    def _weekday(self, data: Any) -> Optional[int]:
        idx = getattr(data, "index", None)
        if idx is None or len(idx) == 0:
            return None
        last = idx[-1]
        try:
            if hasattr(last, "weekday"):
                return int(last.weekday())
            dt = pd.to_datetime(last)
            return int(dt.weekday())
        except Exception:
            return None

    def generate_signal(self, data: Any, **kwargs) -> StrategySignal:
        try:
            if not hasattr(data, "iloc") or data is None or data.empty:
                return self._hold("No data")
            if "close" not in set(data.columns):
                return self._hold("Missing close column")
            c = data["close"].astype(float)
            if len(c) < self.lookback + self.momentum_bars + 2:
                return self._hold("Insufficient data")
            dom = self._day_of_month(data)
            wd = self._weekday(data)
            if dom is None:
                return self._hold("No date index")
            move = float(c.iloc[-1] / c.iloc[-1 - self.momentum_bars] - 1.0)
            price = float(c.iloc[-1])
            # Turn-of-month window: first/last `tom_window` days
            tom = (dom <= self.tom_window) or (dom >= 28)  # approximate month end
            # Monday (0) / Friday (4) windows
            dow_window = (wd in (0, 4))
            if not (tom or dow_window):
                return self._hold(f"No anomaly window (dom={dom}, wd={wd})")
            reason_tag = "TOM" if tom else "DOW"
            conf = min(abs(move) * 5.0 + 0.2, 1.0)
            if move > 0:
                return StrategySignal(
                    strategy_name=self.name,
                    symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.BUY,
                    confidence=round(conf, 4),
                    entry_price=round(price, 6),
                    reasoning=f"{reason_tag} window + up momentum {move:.2%}",
                    indicators={"dom": dom, "weekday": wd, "move": round(move, 4), "tom": tom},
                )
            if move < 0:
                return StrategySignal(
                    strategy_name=self.name,
                    symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.SELL,
                    confidence=round(conf, 4),
                    entry_price=round(price, 6),
                    reasoning=f"{reason_tag} window + down momentum {move:.2%}",
                    indicators={"dom": dom, "weekday": wd, "move": round(move, 4), "tom": tom},
                )
            return self._hold(f"{reason_tag} window but flat momentum")
        except Exception as exc:
            logger.error("MarketAnomalies error: %s", exc)
            return self._hold(f"Error: {exc}")

    def _hold(self, reason: str, indicators: Optional[dict] = None) -> StrategySignal:
        return StrategySignal(
            strategy_name=self.name,
            direction=SignalDirection.HOLD,
            reasoning=reason,
            indicators=indicators or {},
        )
