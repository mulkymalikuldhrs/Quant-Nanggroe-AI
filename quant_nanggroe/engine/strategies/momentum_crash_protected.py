"""Momentum crash protection — scale down momentum in volatile regimes.

Emits momentum direction only when trailing vol is below a threshold; else HOLD.
Fail-closed.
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
class MomentumCrashProtectedStrategy(Strategy):
    required_indicators = ["close"]
    name = "momentum_crash_protected"
    description = "Momentum with crash protection: skip when vol too high"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.lookback: int = int(self._parameters.get("lookback", 252))
        self.skip: int = int(self._parameters.get("skip", 21))
        self.vol_threshold: float = float(self._parameters.get("vol_threshold", 0.4))

    def generate_signal(self, data, **kwargs):
        try:
            if not hasattr(data, "iloc") or data is None or data.empty:
                return self._hold("No data")
            if "close" not in set(data.columns):
                return self._hold("Missing close")
            c = data["close"].astype(float)
            need = self.lookback + self.skip + 2
            if len(c) < need:
                return self._hold("Insufficient data")
            tr = float(c.iloc[-1 - self.skip] / c.iloc[-1 - self.skip - self.lookback] - 1.0)
            vol = float(c.pct_change().iloc[-63:].std() * np.sqrt(252))
            if not np.isfinite(tr) or not np.isfinite(vol):
                return self._hold("Non-finite")
            if vol > self.vol_threshold:
                return self._hold(f"Crash protection: vol {vol:.2%} > {self.vol_threshold:.2%}")
            price = float(c.iloc[-1])
            conf = min(abs(tr) * 2.0, 1.0)
            if tr > 0:
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.BUY, confidence=round(conf, 4), entry_price=round(price, 6),
                    reasoning=f"Momentum {tr:.2%} with vol {vol:.2%} ok",
                    indicators={"trailing_return": round(tr, 4), "vol": round(vol, 4)})
            if tr < 0:
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.SELL, confidence=round(conf, 4), entry_price=round(price, 6),
                    reasoning=f"Momentum {tr:.2%} with vol {vol:.2%} ok",
                    indicators={"trailing_return": round(tr, 4), "vol": round(vol, 4)})
            return self._hold("Flat momentum")
        except Exception as exc:
            logger.error("MomCrashProt error: %s", exc)
            return self._hold(f"Error: {exc}")

    def _hold(self, reason, indicators=None):
        return StrategySignal(strategy_name=self.name, direction=SignalDirection.HOLD,
            reasoning=reason, indicators=indicators or {})
