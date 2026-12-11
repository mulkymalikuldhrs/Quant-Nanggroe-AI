"""Bollinger band mean reversion — buy at lower band, sell at upper band.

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
class BollingerMrStrategy(Strategy):
    required_indicators = ["close"]
    name = "bollinger_mr"
    description = "Bollinger band mean reversion"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.period: int = int(self._parameters.get("period", 20))
        self.num_std: float = float(self._parameters.get("num_std", 2.0))

    def generate_signal(self, data, **kwargs):
        try:
            if not hasattr(data, "iloc") or data is None or data.empty:
                return self._hold("No data")
            if "close" not in set(data.columns):
                return self._hold("Missing close")
            c = data["close"].astype(float)
            if len(c) < self.period + 2:
                return self._hold("Insufficient data")
            mid = c.rolling(self.period).mean()
            sd = c.rolling(self.period).std()
            upper = mid + self.num_std * sd
            lower = mid - self.num_std * sd
            price = float(c.iloc[-1])
            u = float(upper.iloc[-1])
            lo = float(lower.iloc[-1])
            m = float(mid.iloc[-1])
            if not (np.isfinite(u) and np.isfinite(lo) and np.isfinite(m)):
                return self._hold("Non-finite bands")
            if price <= lo:
                conf = min((lo - price) / (sd.iloc[-1] + 1e-10) * 0.5 + 0.3, 1.0)
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.BUY, confidence=round(conf, 4), entry_price=round(price, 6),
                    reasoning=f"Price {price:.4f} at/below lower band {lo:.4f}",
                    indicators={"upper": round(u, 4), "lower": round(lo, 4), "mid": round(m, 4)})
            if price >= u:
                conf = min((price - u) / (sd.iloc[-1] + 1e-10) * 0.5 + 0.3, 1.0)
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.SELL, confidence=round(conf, 4), entry_price=round(price, 6),
                    reasoning=f"Price {price:.4f} at/above upper band {u:.4f}",
                    indicators={"upper": round(u, 4), "lower": round(lo, 4), "mid": round(m, 4)})
            return self._hold(f"Inside bands [{lo:.4f}, {u:.4f}]")
        except Exception as exc:
            logger.error("BollingerMR error: %s", exc)
            return self._hold(f"Error: {exc}")

    def _hold(self, reason, indicators=None):
        return StrategySignal(strategy_name=self.name, direction=SignalDirection.HOLD,
            reasoning=reason, indicators=indicators or {})
