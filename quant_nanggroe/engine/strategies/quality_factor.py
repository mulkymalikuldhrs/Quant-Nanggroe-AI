"""Quality factor — prefer stable, low-drawdown assets.

Proxy: low return volatility over lookback = high quality. Buy when realized
vol is below baseline (quality). Fail-closed.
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
class QualityFactorStrategy(Strategy):
    required_indicators = ["close"]
    name = "quality_factor"
    description = "Quality factor: buy low-volatility (stable) assets"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.lookback: int = int(self._parameters.get("lookback", 63))
        self.baseline: int = int(self._parameters.get("baseline", 252))
        self.threshold: float = float(self._parameters.get("threshold", 0.8))

    def generate_signal(self, data, **kwargs):
        try:
            if not hasattr(data, "iloc") or data is None or data.empty:
                return self._hold("No data")
            if "close" not in set(data.columns):
                return self._hold("Missing close")
            c = data["close"].astype(float)
            if len(c) < self.baseline + 2:
                return self._hold("Insufficient data")
            rets = c.pct_change().dropna()
            sv = float(rets.iloc[-self.lookback:].std() * np.sqrt(252))
            bv = float(rets.iloc[-self.baseline:].std() * np.sqrt(252))
            if not np.isfinite(sv) or not np.isfinite(bv) or bv <= 0:
                return self._hold("Non-finite vol")
            ratio = sv / bv
            price = float(c.iloc[-1])
            if ratio <= self.threshold:
                conf = min((1.0 - ratio) * 2.0, 1.0)
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.BUY, confidence=round(conf, 4), entry_price=round(price, 6),
                    reasoning=f"Quality: vol ratio {ratio:.2f} <= {self.threshold}",
                    indicators={"short_vol": round(sv, 4), "baseline_vol": round(bv, 4), "ratio": round(ratio, 4)})
            return self._hold(f"Not quality: ratio {ratio:.2f} > {self.threshold}")
        except Exception as exc:
            logger.error("QualityFactor error: %s", exc)
            return self._hold(f"Error: {exc}")

    def _hold(self, reason, indicators=None):
        return StrategySignal(strategy_name=self.name, direction=SignalDirection.HOLD,
            reasoning=reason, indicators=indicators or {})
