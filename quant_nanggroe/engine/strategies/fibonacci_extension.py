"""Fibonacci Extension — target levels beyond swing completions."""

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
class FibonacciExtensionStrategy(Strategy):
    """Fibonacci Extension — target levels beyond swing completions."""
    required_indicators = ["close", "high", "low"]

    name = "fibonacci_extension"
    description = "Fibonacci extension: price target levels"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.lookback: int = int(self._parameters.get("lookback", 50))

    def generate_signal(self, data: Any, **kwargs) -> StrategySignal:
        try:
            if not hasattr(data, "iloc") or data is None or data.empty:
                return self._hold("No data")
            h, l, c = data["high"], data["low"], data["close"]
            if len(c) < self.lookback + 5:
                return self._hold("Insufficient data")
            price = float(c.iloc[-1])
            # Exclude the current (signal) bar. Including it made the swing
            # high/low absorb the tested price, so (price - high) / move was
            # always <= 0 and the extension test could never fire on real
            # data; the strategy reported HOLD on every bar.
            window_h = h.iloc[-self.lookback - 1 : -1]
            window_l = l.iloc[-self.lookback - 1 : -1]
            hh = float(window_h.max())
            ll = float(window_l.min())
            hh_idx = window_h.idxmax()
            ll_idx = window_l.idxmin()
            move = hh - ll
            if hh_idx > ll_idx:
                # Low first, high later: the completed swing is up, so the
                # extension is measured from the swing HIGH. Reading the close
                # at the high bar instead made 0.618 depend on that bar's close
                # rather than on the swing the strategy claims to measure.
                ext = (price - hh) / (move + 1e-10)
                if ext >= 0.618:
                    return StrategySignal(
                        strategy_name=self.name,
                        symbol=kwargs.get("symbol", ""),
                        direction=SignalDirection.SELL,
                        confidence=0.5,
                        entry_price=round(price, 6),
                        reasoning="Price at fib ext 0.618 above prior high",
                        indicators={"extension": round(ext, 3)},
                    )
            else:
                # High first, low later: mirror image, measured from the low.
                ext = (ll - price) / (move + 1e-10)
                if ext >= 0.618:
                    return StrategySignal(
                        strategy_name=self.name,
                        symbol=kwargs.get("symbol", ""),
                        direction=SignalDirection.BUY,
                        confidence=0.5,
                        entry_price=round(price, 6),
                        reasoning="Price at fib ext 0.618 below prior low",
                        indicators={"extension": round(ext, 3)},
                    )
            return self._hold("No fib extension signal")
        except Exception as exc:
            logger.error("FibonacciExtension error: %s", exc)
            return self._hold(f"Error: {exc}")

    def _hold(self, reason: str, indicators: Optional[Dict] = None) -> StrategySignal:
        return StrategySignal(
            strategy_name=self.name,
            direction=SignalDirection.HOLD,
            reasoning=reason,
            indicators=indicators or {},
        )


__all__ = ["FibonacciExtensionStrategy"]
