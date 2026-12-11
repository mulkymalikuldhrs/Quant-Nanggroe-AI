"""Cross-sectional momentum — rank assets by trailing return, long top, short bottom.

Fail-closed: requires close series; emits HOLD on insufficient data. Single-asset
proxy: emits BUY when trailing return positive and rising, SELL when negative.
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
class CrossSectionalMomentumStrategy(Strategy):
    required_indicators = ["close"]
    name = "cross_sectional_momentum"
    description = "Cross-sectional momentum: trailing-return sign with vol scaling"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.lookback: int = int(self._parameters.get("lookback", 252))
        self.skip: int = int(self._parameters.get("skip", 21))
        self.vol_lookback: int = int(self._parameters.get("vol_lookback", 63))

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
            # trailing return skipping last month
            tr = float(c.iloc[-1 - self.skip] / c.iloc[-1 - self.skip - self.lookback] - 1.0)
            vol = float(c.pct_change().iloc[-self.vol_lookback:].std() * np.sqrt(252))
            if not np.isfinite(tr) or not np.isfinite(vol) or vol <= 0:
                return self._hold("Non-finite momentum/vol")
            score = tr / vol
            price = float(c.iloc[-1])
            conf = min(abs(score) / 2.0, 1.0)
            if score > 0:
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.BUY, confidence=round(conf, 4), entry_price=round(price, 6),
                    reasoning=f"XSMOM score {score:.3f} (tr {tr:.2%}, vol {vol:.2%})",
                    indicators={"score": round(score, 4), "trailing_return": round(tr, 4)})
            if score < 0:
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.SELL, confidence=round(conf, 4), entry_price=round(price, 6),
                    reasoning=f"XSMOM score {score:.3f} (tr {tr:.2%}, vol {vol:.2%})",
                    indicators={"score": round(score, 4), "trailing_return": round(tr, 4)})
            return self._hold("Flat momentum")
        except Exception as exc:
            logger.error("XSMOM error: %s", exc)
            return self._hold(f"Error: {exc}")

    def _hold(self, reason, indicators=None):
        return StrategySignal(strategy_name=self.name, direction=SignalDirection.HOLD,
            reasoning=reason, indicators=indicators or {})
