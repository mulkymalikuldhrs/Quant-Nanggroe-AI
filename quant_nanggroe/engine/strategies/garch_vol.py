"""GARCH volatility — volatility regime from GARCH(1,1)."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

import numpy as np

from quant_nanggroe.engine.strategies.base import (
    SignalDirection,
    Strategy,
    StrategyParameters,
    StrategySignal,
)
from quant_nanggroe.engine.strategies.registry import StrategyRegistry
from quant_nanggroe.engine.strategies.risk_mixin import RiskMixin

logger = logging.getLogger(__name__)


@StrategyRegistry.register
class GARCHVolStrategy(Strategy):
    """GARCH vol — volatility regime from simplified GARCH(1,1)."""
    required_indicators = ["close"]

    name = "garch_vol"
    description = "GARCH(1,1) volatility regime detection"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.period: int = int(self._parameters.get("period", 50))
        self.mult: float = float(self._parameters.get("mult", 2.0))

    def generate_signal(self, data: Any, **kwargs) -> StrategySignal:
        try:
            if not hasattr(data, "iloc") or data is None or data.empty:
                return self._hold("No data")
            c = data["close"]
            if len(c) < self.period + 10:
                return self._hold("Insufficient data")
            rets = c.pct_change().dropna().values[-self.period:]
            if len(rets) < 10:
                return self._hold("Insufficient returns")
            omega = np.var(rets) * 0.05
            alpha, beta = 0.1, 0.85
            sigma2 = np.var(rets)
            for r in rets:
                sigma2 = omega + alpha * r ** 2 + beta * sigma2
            garch_vol = np.sqrt(sigma2)
            # Baseline excludes the last twenty returns; including them let a
            # spike raise its own yardstick and never clear `mult`.
            hist_vol = float(np.std(rets[:-20])) if len(rets) > 20 else float(np.std(rets))
            price = float(c.iloc[-1])
            # Both branches used to return HOLD. A vol regime needs a
            # direction: trade the EMA trend while GARCH vol is elevated.
            closes = c.astype(float)
            trend = closes.ewm(span=self.period, adjust=False).mean()
            is_buy = price > float(trend.iloc[-1])
            if garch_vol > hist_vol * self.mult and garch_vol > 0:
                return StrategySignal(
                    strategy_name=self.name,
                    symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.BUY if is_buy else SignalDirection.SELL,
                    confidence=0.6,
                    entry_price=round(price, 6),
                    reasoning=(
                        f"GARCH vol high {garch_vol:.4f} > "
                        f"{hist_vol*self.mult:.4f}; trade the EMA trend"
                    ),
                    indicators={"garch_vol": round(garch_vol, 6), "hist_vol": round(hist_vol, 6)},
                )
            return self._hold(f"GARCH vol normal: {garch_vol:.4f}")
        except Exception as exc:
            logger.error("GARCHVol error: %s", exc)
            return self._hold(f"Error: {exc}")

    def _hold(self, reason: str, indicators: Optional[Dict] = None) -> StrategySignal:
        return StrategySignal(
            strategy_name=self.name,
            direction=SignalDirection.HOLD,
            reasoning=reason,
            indicators=indicators or {},
        )


__all__ = ["GARCHVolStrategy"]
