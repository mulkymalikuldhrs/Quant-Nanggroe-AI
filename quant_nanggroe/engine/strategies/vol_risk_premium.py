"""Volatility risk premium — short implied/realized vol when VRP positive.

Proxy: compare short-term realized vol to a longer baseline; sell vol when
realized vol is below its recent average (premium collection). Fail-closed.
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
class VolRiskPremiumStrategy(Strategy):
    required_indicators = ["close"]
    name = "vol_risk_premium"
    description = "Volatility risk premium: collect premium when realized vol below baseline"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.short_window: int = int(self._parameters.get("short_window", 5))
        self.long_window: int = int(self._parameters.get("long_window", 63))
        self.threshold: float = float(self._parameters.get("threshold", 0.8))

    def generate_signal(self, data, **kwargs):
        try:
            if not hasattr(data, "iloc") or data is None or data.empty:
                return self._hold("No data")
            if "close" not in set(data.columns):
                return self._hold("Missing close")
            c = data["close"].astype(float)
            if len(c) < self.long_window + 2:
                return self._hold("Insufficient data")
            rets = c.pct_change().dropna()
            sv = float(rets.iloc[-self.short_window:].std() * np.sqrt(252))
            lv = float(rets.iloc[-self.long_window:].std() * np.sqrt(252))
            if not np.isfinite(sv) or not np.isfinite(lv) or lv <= 0:
                return self._hold("Non-finite vol")
            ratio = sv / lv
            price = float(c.iloc[-1])
            if ratio <= self.threshold:
                conf = min((1.0 - ratio) * 2.0, 1.0)
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.SELL, confidence=round(conf, 4), entry_price=round(price, 6),
                    reasoning=f"VRP positive: short vol (sv/lv {ratio:.2f} <= {self.threshold})",
                    indicators={"short_vol": round(sv, 4), "long_vol": round(lv, 4), "ratio": round(ratio, 4)})
            return self._hold(f"No VRP: ratio {ratio:.2f} > {self.threshold}")
        except Exception as exc:
            logger.error("VRP error: %s", exc)
            return self._hold(f"Error: {exc}")

    def _hold(self, reason, indicators=None):
        return StrategySignal(strategy_name=self.name, direction=SignalDirection.HOLD,
            reasoning=reason, indicators=indicators or {})
