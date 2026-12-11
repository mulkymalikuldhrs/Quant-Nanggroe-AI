"""Qlib strategy adapter for QNA.

Implements QNA strategy interface expected by `@StrategyRegistry.register`.
Delegates signal generation to Qlib `BaseStrategy.generate_trade_decision`-style behavior.
Translates Qlib decisions into QNA signals/orders.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from quant_nanggroe.engine.strategies.base import (
    SignalDirection,
    SignalStrength,
    Strategy,
    StrategyParameters,
    StrategySignal,
)
from quant_nanggroe.engine.strategies.registry import StrategyRegistry


class QlibStrategyError(Exception):
    """Raised when Qlib strategy adapter cannot proceed."""


@StrategyRegistry.register
class QlibStrategyAdapter(Strategy):
    """Wraps a Qlib-style strategy with QNA's Strategy interface."""

    name = "qlib_adapter"
    description = "Qlib strategy interface adapter"

    def __init__(self, parameters: Optional[StrategyParameters] = None, wrapped: Optional[Any] = None) -> None:
        params = parameters or StrategyParameters()
        super().__init__(parameters=params)
        self.wrapped = wrapped

    def generate_signal(self, data: Any, symbol: str = "", **kwargs: Any) -> StrategySignal:
        try:
            wrapped = self.wrapped
            if wrapped is None:
                return self._hold("No wrapped Qlib strategy provided", symbol=symbol)

            generate_trade_decision = getattr(wrapped, "generate_trade_decision", None)
            if generate_trade_decision is None:
                return self._hold("Wrapped strategy missing generate_trade_decision()", symbol=symbol)

            decision = generate_trade_decision(data)

            action = str(getattr(decision, "action", getattr(decision, "direction", "hold"))).lower()
            if action in ("buy", "long"):
                direction = SignalDirection.BUY
            elif action in ("sell", "short"):
                direction = SignalDirection.SELL
            else:
                direction = SignalDirection.HOLD

            confidence = 0.0
            try:
                confidence = float(getattr(decision, "confidence", 0.0))
            except Exception:
                confidence = 0.0

            return StrategySignal(
                strategy_name=self.name,
                symbol=str(symbol),
                direction=direction,
                strength=SignalStrength.MODERATE if confidence > 0 else SignalStrength.WEAK,
                confidence=confidence,
                indicators={"source": "qlib_adapter", "decision": str(decision)},
            )
        except QlibStrategyError:
            raise
        except Exception as exc:  # pragma: no cover - safety net
            return self._hold(f"Qlib error: {exc}", symbol=symbol)

    def _hold(self, reason: str, symbol: str = "") -> StrategySignal:
        return StrategySignal(
            strategy_name=self.name,
            symbol=symbol,
            direction=SignalDirection.HOLD,
            strength=SignalStrength.WEAK,
            confidence=0.0,
            reasoning=reason,
            indicators={"source": "qlib_adapter"},
        )


__all__ = ["QlibStrategyAdapter", "QlibStrategyError"]
