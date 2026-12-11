"""RSI mean reversion — buy oversold, sell overbought.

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
class RsiReversalStrategy(Strategy):
    required_indicators = ["close"]
    name = "rsi_reversal"
    description = "RSI mean reversion: buy oversold (<30), sell overbought (>70)"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.period: int = int(self._parameters.get("period", 14))
        self.oversold: float = float(self._parameters.get("oversold", 30))
        self.overbought: float = float(self._parameters.get("overbought", 70))

    def generate_signal(self, data, **kwargs):
        try:
            if not hasattr(data, "iloc") or data is None or data.empty:
                return self._hold("No data")
            if "close" not in set(data.columns):
                return self._hold("Missing close")
            c = data["close"].astype(float)
            if len(c) < self.period + 2:
                return self._hold("Insufficient data")
            delta = c.diff()
            gain = delta.clip(lower=0).ewm(alpha=1.0 / self.period, min_periods=self.period, adjust=False).mean()
            loss = (-delta).clip(lower=0).ewm(alpha=1.0 / self.period, min_periods=self.period, adjust=False).mean()
            rs = gain / (loss + 1e-10)
            rsi = 100.0 - (100.0 / (1.0 + rs))
            cur = float(rsi.iloc[-1])
            if not np.isfinite(cur):
                return self._hold("Non-finite RSI")
            price = float(c.iloc[-1])
            if cur <= self.oversold:
                conf = min((self.oversold - cur) / self.oversold + 0.3, 1.0)
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.BUY, confidence=round(conf, 4), entry_price=round(price, 6),
                    reasoning=f"RSI oversold {cur:.1f} <= {self.oversold}",
                    indicators={"rsi": round(cur, 2)})
            if cur >= self.overbought:
                conf = min((cur - self.overbought) / (100 - self.overbought) + 0.3, 1.0)
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.SELL, confidence=round(conf, 4), entry_price=round(price, 6),
                    reasoning=f"RSI overbought {cur:.1f} >= {self.overbought}",
                    indicators={"rsi": round(cur, 2)})
            return self._hold(f"RSI neutral {cur:.1f}")
        except Exception as exc:
            logger.error("RSI error: %s", exc)
            return self._hold(f"Error: {exc}")

    def _hold(self, reason, indicators=None):
        return StrategySignal(strategy_name=self.name, direction=SignalDirection.HOLD,
            reasoning=reason, indicators=indicators or {})
