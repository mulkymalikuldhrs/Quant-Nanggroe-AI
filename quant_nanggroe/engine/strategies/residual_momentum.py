"""Residual momentum — momentum on residual returns (Blitz et al.).

Proxy: subtract a rolling mean (market) from returns; rank by cumulative
residual. Buy when cumulative residual positive, sell when negative.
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
class ResidualMomentumStrategy(Strategy):
    required_indicators = ["close"]
    name = "residual_momentum"
    description = "Residual momentum: momentum on market-adjusted returns"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.lookback: int = int(self._parameters.get("lookback", 252))
        self.skip: int = int(self._parameters.get("skip", 21))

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
            rets = c.pct_change().dropna()
            mkt = rets.rolling(self.lookback).mean()
            resid = rets - mkt
            cum = float(resid.iloc[-self.lookback:-self.skip].sum() if self.skip > 0 else resid.iloc[-self.lookback:].sum())
            if not np.isfinite(cum):
                return self._hold("Non-finite residual")
            price = float(c.iloc[-1])
            conf = min(abs(cum) * 5.0, 1.0)
            if cum > 0:
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.BUY, confidence=round(conf, 4), entry_price=round(price, 6),
                    reasoning=f"Residual momentum {cum:.2%}",
                    indicators={"cum_residual": round(cum, 4)})
            if cum < 0:
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.SELL, confidence=round(conf, 4), entry_price=round(price, 6),
                    reasoning=f"Residual momentum {cum:.2%}",
                    indicators={"cum_residual": round(cum, 4)})
            return self._hold("Flat residual")
        except Exception as exc:
            logger.error("ResidualMomentum error: %s", exc)
            return self._hold(f"Error: {exc}")

    def _hold(self, reason, indicators=None):
        return StrategySignal(strategy_name=self.name, direction=SignalDirection.HOLD,
            reasoning=reason, indicators=indicators or {})
