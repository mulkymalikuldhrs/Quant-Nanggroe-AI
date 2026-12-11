"""Partial moment momentum — momentum sensitive to upside/downside risk.

Uses partial moments: buy when upper partial moment dominates, sell when
lower partial moment dominates. Fail-closed.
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
class PartialMomentMomentumStrategy(Strategy):
    required_indicators = ["close"]
    name = "partial_moment_momentum"
    description = "Partial moment momentum: upside/downside risk-sensitive"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.lookback: int = int(self._parameters.get("lookback", 63))

    def generate_signal(self, data, **kwargs):
        try:
            if not hasattr(data, "iloc") or data is None or data.empty:
                return self._hold("No data")
            if "close" not in set(data.columns):
                return self._hold("Missing close")
            c = data["close"].astype(float)
            if len(c) < self.lookback + 2:
                return self._hold("Insufficient data")
            rets = c.pct_change().dropna().iloc[-self.lookback:]
            up = rets[rets > 0]
            down = rets[rets < 0]
            upm = float((up ** 2).mean()) if len(up) else 0.0
            downm = float((down ** 2).mean()) if len(down) else 0.0
            if not (np.isfinite(upm) and np.isfinite(downm)):
                return self._hold("Non-finite moments")
            price = float(c.iloc[-1])
            if upm > downm * 1.2:
                conf = min((upm / (downm + 1e-10) - 1.0) * 0.5, 1.0)
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.BUY, confidence=round(max(conf, 0.1), 4), entry_price=round(price, 6),
                    reasoning=f"Upper partial moment {upm:.4f} > lower {downm:.4f}",
                    indicators={"up_moment": round(upm, 4), "down_moment": round(downm, 4)})
            if downm > upm * 1.2:
                conf = min((downm / (upm + 1e-10) - 1.0) * 0.5, 1.0)
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.SELL, confidence=round(max(conf, 0.1), 4), entry_price=round(price, 6),
                    reasoning=f"Lower partial moment {downm:.4f} > upper {upm:.4f}",
                    indicators={"up_moment": round(upm, 4), "down_moment": round(downm, 4)})
            return self._hold("Balanced partial moments")
        except Exception as exc:
            logger.error("PartialMoment error: %s", exc)
            return self._hold(f"Error: {exc}")

    def _hold(self, reason, indicators=None):
        return StrategySignal(strategy_name=self.name, direction=SignalDirection.HOLD,
            reasoning=reason, indicators=indicators or {})
