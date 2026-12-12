"""Hawkes self-excitation momentum — intensity bursts predict continuation.

Hawkes processes (arXiv:2610.23619 lineage): return/volume bursts are
self-exciting — clustering of large moves raises conditional intensity and
momentum continuation is strongest inside bursts. Approximate the Hawkes
intensity with a double-exponential kernel over squared returns, then take
momentum only when intensity is elevated.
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


def _hawkes_intensity(squared_returns: np.ndarray, kappa: float = 0.06) -> np.ndarray:
    """EWMA proxy for Hawkes excitation intensity (decay kappa per bar)."""
    intensity = np.empty_like(squared_returns)
    acc = 0.0
    for i, r2 in enumerate(squared_returns):
        acc = kappa * r2 + (1.0 - kappa) * acc
        intensity[i] = acc
    return intensity


@StrategyRegistry.register
class HawkesMomentumStrategy(Strategy):
    """Momentum gated by Hawkes self-excitation intensity."""
    required_indicators = ["close"]

    name = "hawkes_momentum"
    description = "Trend continuation only inside self-exciting intensity bursts"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.lookback: int = int(self._parameters.get("lookback", 100))
        self.kappa: float = float(self._parameters.get("kappa", 0.06))
        self.int_pct: float = float(self._parameters.get("intensity_pct", 75))
        self.z_entry: float = float(self._parameters.get("z_entry", 0.75))

    def generate_signal(self, data: Any, **kwargs) -> StrategySignal:
        try:
            if not hasattr(data, "iloc") or data is None or data.empty:
                return self._hold("No data")
            c = data["close"]
            if len(c) < self.lookback + 10:
                return self._hold("Insufficient data")
            rets = c.pct_change().dropna().iloc[-self.lookback :]
            r2 = rets.values ** 2
            intensity = _hawkes_intensity(r2, self.kappa)
            threshold = float(np.percentile(intensity, self.int_pct))
            excited = bool(intensity[-1] >= threshold and threshold > 0)
            price = float(c.iloc[-1])
            window = c.iloc[-self.lookback :]
            mom = price / float(window.iloc[0]) - 1.0
            mom_std = float(rets.std() * np.sqrt(self.lookback)) + 1e-10
            z = mom / mom_std
            if not excited:
                return self._hold(f"No excitation burst (intensity {intensity[-1]:.2e} < p{self.int_pct:g})")
            conf = min(abs(z) / 3.0, 1.0)
            if z > self.z_entry:
                return StrategySignal(
                    strategy_name=self.name,
                    symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.BUY,
                    confidence=conf,
                    entry_price=round(price, 6),
                    reasoning=f"Hawkes burst + momentum: z={z:.2f}",
                    indicators={"zscore": round(z, 3), "intensity": float(intensity[-1]), "threshold": round(threshold, 8)},
                )
            if z < -self.z_entry:
                return StrategySignal(
                    strategy_name=self.name,
                    symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.SELL,
                    confidence=conf,
                    entry_price=round(price, 6),
                    reasoning=f"Hawkes burst + momentum: z={z:.2f}",
                    indicators={"zscore": round(z, 3), "intensity": float(intensity[-1]), "threshold": round(threshold, 8)},
                )
            return self._hold(f"Burst present but z={z:.2f} within threshold")
        except Exception as exc:
            logger.error("HawkesMomentum error: %s", exc)
            return self._hold(f"Error: {exc}")

    def _hold(self, reason: str, indicators: Optional[dict] = None) -> StrategySignal:
        return StrategySignal(
            strategy_name=self.name,
            direction=SignalDirection.HOLD,
            reasoning=reason,
            indicators=indicators or {},
        )
