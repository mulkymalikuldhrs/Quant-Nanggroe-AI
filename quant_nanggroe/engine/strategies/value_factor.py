"""Value factor — buy cheap assets by trailing earnings/price proxy.

Uses a price-to-recent-high ratio as a cheapness proxy (lower = cheaper).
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
class ValueFactorStrategy(Strategy):
    required_indicators = ["close"]
    name = "value_factor"
    description = "Value factor: buy when price is cheap vs recent high"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.lookback: int = int(self._parameters.get("lookback", 252))
        self.cheap_threshold: float = float(self._parameters.get("cheap_threshold", 0.7))

    def generate_signal(self, data, **kwargs):
        try:
            if not hasattr(data, "iloc") or data is None or data.empty:
                return self._hold("No data")
            if "close" not in set(data.columns):
                return self._hold("Missing close")
            c = data["close"].astype(float)
            if len(c) < self.lookback + 2:
                return self._hold("Insufficient data")
            high = float(c.iloc[-self.lookback:].max())
            price = float(c.iloc[-1])
            if high <= 0:
                return self._hold("Invalid high")
            ratio = price / high
            if not np.isfinite(ratio):
                return self._hold("Non-finite ratio")
            if ratio <= self.cheap_threshold:
                conf = min((1.0 - ratio) * 2.0, 1.0)
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.BUY, confidence=round(conf, 4), entry_price=round(price, 6),
                    reasoning=f"Cheap: price/high {ratio:.2f} <= {self.cheap_threshold}",
                    indicators={"price_high_ratio": round(ratio, 4)})
            return self._hold(f"Not cheap: ratio {ratio:.2f} > {self.cheap_threshold}")
        except Exception as exc:
            logger.error("ValueFactor error: %s", exc)
            return self._hold(f"Error: {exc}")

    def _hold(self, reason, indicators=None):
        return StrategySignal(strategy_name=self.name, direction=SignalDirection.HOLD,
            reasoning=reason, indicators=indicators or {})
