"""Volatility-Managed Momentum — TSMOM scaled by inverse realized volatility.

Vol-managed momentum (Novy-Marx; Barroso & Santa-Clara 2015): scale the
time-series momentum position by inverse realized volatility so the
strategy risks a constant volatility budget. Raw TSMOM concentrates risk
in high-vol regimes; the vol-scaling improves risk-adjusted OOS returns.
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
class VolManagedMomentumStrategy(Strategy):
    """Volatility-managed time-series momentum."""
    required_indicators = ["close"]

    name = "vol_managed_momentum"
    description = "TSMOM scaled by inverse realized volatility (constant vol budget)"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.lookback: int = int(self._parameters.get("lookback", 120))
        self.vol_lookback: int = int(self._parameters.get("vol_lookback", 20))
        self.vol_target: float = float(self._parameters.get("vol_target", 0.10))
        self.z_entry: float = float(self._parameters.get("z_entry", 0.75))

    def generate_signal(self, data: Any, **kwargs) -> StrategySignal:
        try:
            if not hasattr(data, "iloc") or data is None or data.empty:
                return self._hold("No data")
            c = data["close"]
            need = max(self.lookback, self.vol_lookback) + 10
            if len(c) < need:
                return self._hold("Insufficient data")
            rets = c.pct_change().dropna()
            mom = float(c.iloc[-1] / c.iloc[-self.lookback] - 1.0)
            mom_std = float(rets.iloc[-self.lookback :].std() * np.sqrt(self.lookback)) + 1e-10
            z = mom / mom_std
            realized_vol = float(rets.iloc[-self.vol_lookback :].std() * np.sqrt(252))
            if realized_vol <= 0 or not np.isfinite(realized_vol):
                return self._hold("Unmeasurable volatility")
            scale = min(self.vol_target / realized_vol, 2.0)
            conf = min(abs(z) * scale / 3.0, 1.0)
            price = float(c.iloc[-1])
            if z > self.z_entry:
                return StrategySignal(
                    strategy_name=self.name,
                    symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.BUY,
                    confidence=conf,
                    entry_price=round(price, 6),
                    reasoning=f"Vol-managed momentum: z={z:.2f} vol-scaled x{scale:.2f}",
                    indicators={"zscore": round(z, 3), "scale": round(scale, 3), "realized_vol": round(realized_vol, 4)},
                )
            if z < -self.z_entry:
                return StrategySignal(
                    strategy_name=self.name,
                    symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.SELL,
                    confidence=conf,
                    entry_price=round(price, 6),
                    reasoning=f"Vol-managed momentum: z={z:.2f} vol-scaled x{scale:.2f}",
                    indicators={"zscore": round(z, 3), "scale": round(scale, 3), "realized_vol": round(realized_vol, 4)},
                )
            return self._hold(f"Vol-managed momentum z={z:.2f} within threshold")
        except Exception as exc:
            logger.error("VolManagedMomentum error: %s", exc)
            return self._hold(f"Error: {exc}")

    def _hold(self, reason: str, indicators: Optional[dict] = None) -> StrategySignal:
        return StrategySignal(
            strategy_name=self.name,
            direction=SignalDirection.HOLD,
            reasoning=reason,
            indicators=indicators or {},
        )
