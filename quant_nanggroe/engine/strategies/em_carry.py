"""Emerging Market Carry — momentum in EM FX/rates."""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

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
class EMCarryStrategy(Strategy):
    """EM Carry — momentum for emerging market currencies."""
    required_indicators = ["close"]

    name = "em_carry"
    description = "EM carry: momentum-based EM currency signal"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.lookback: int = int(self._parameters.get("lookback", 21))

    def generate_signal(self, data: Any, **kwargs) -> StrategySignal:
        try:
            if not hasattr(data, "iloc") or data is None or data.empty:
                return self._hold("No data")
            c = data["close"]
            if len(c) < self.lookback + 5:
                return self._hold("Insufficient data")
            ret = float(c.iloc[-1]) / float(c.iloc[-self.lookback]) - 1.0
            vol = float(c.iloc[-5:].std())
            price = float(c.iloc[-1])
            if ret > 0.01 and vol < 0.05:
                return StrategySignal(
                    strategy_name=self.name,
                    symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.BUY,
                    confidence=0.5,
                    entry_price=round(price, 6),
                    reasoning=f"EM carry: stable uptrend {ret*100:.1f}%",
                    indicators={"ret": round(ret, 4), "vol": round(vol, 4)},
                )
            if ret < -0.01 and vol < 0.05:
                return StrategySignal(
                    strategy_name=self.name,
                    symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.SELL,
                    confidence=0.5,
                    entry_price=round(price, 6),
                    reasoning=f"EM carry: stable downtrend {ret*100:.1f}%",
                    indicators={"ret": round(ret, 4), "vol": round(vol, 4)},
                )
            return self._hold(f"EM carry neutral: ret={ret:.4f} vol={vol:.4f}")
        except Exception as exc:
            logger.error("EMCarry error: %s", exc)
            return self._hold(f"Error: {exc}")

    def _hold(self, reason: str, indicators: Optional[Dict] = None) -> StrategySignal:
        return StrategySignal(
            strategy_name=self.name,
            direction=SignalDirection.HOLD,
            reasoning=reason,
            indicators=indicators or {},
        )


__all__ = ["EMCarryStrategy"]
