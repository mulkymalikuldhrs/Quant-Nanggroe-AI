"""Fibonacci strategy family — retracement and fan variants in one module.

Consolidated from ``fibonacci_retracement.py`` and ``fibonacci_fan.py``
(blueprint §10: "do not create one new file per indicator"). Both variants
share the same window/level arithmetic and differ only in the level set and
the indicator key they publish, so the shared base class holds the logic and
each variant declares its levels.

Registry names are unchanged: ``fibonacci_retracement`` and
``fibonacci_fan``. Signal behaviour, confidence, and indicator payloads are
byte-for-byte the pre-consolidation behaviour; ``tests/test_strategy_families.py``
asserts the registry exposes both names and that each variant still emits its
own indicator key.
"""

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

logger = logging.getLogger(__name__)


class _FibonacciLevelsStrategy(Strategy):
    """Shared support/resistance logic for Fibonacci level strategies."""

    required_indicators = ["close", "high", "low"]

    #: Ordered level fractions mapped to their price via ``hh - lvl * (hh - ll)``.
    LEVELS: tuple[float, ...] = ()
    #: Key used in the indicator payload (differs per variant for compatibility).
    LEVEL_KEY: str = "fib_level"
    #: Label used in the human-readable reasoning string.
    LEVEL_LABEL: str = "fib"
    #: HOLD reason when the price sits between levels.
    NO_SIGNAL_REASON: str = "Price between fib levels"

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
            hh = float(h.iloc[-self.lookback:].max())
            ll = float(l.iloc[-self.lookback:].min())
            price = float(c.iloc[-1])
            diff = hh - ll
            levels = {lvl: hh - lvl * diff for lvl in self.LEVELS}
            for lvl, price_lvl in levels.items():
                dist = abs(price - price_lvl) / (diff + 1e-10)
                if dist < 0.02:
                    direction = SignalDirection.BUY if price < price_lvl else SignalDirection.SELL
                    side = "support" if price < price_lvl else "resistance"
                    return StrategySignal(
                        strategy_name=self.name,
                        symbol=kwargs.get("symbol", ""),
                        direction=direction,
                        confidence=0.5,
                        entry_price=round(price, 6),
                        reasoning=f"Price at {self.LEVEL_LABEL} {lvl:.3f} {side}",
                        indicators={self.LEVEL_KEY: lvl, "level_price": round(price_lvl, 4)},
                    )
            return self._hold(self.NO_SIGNAL_REASON)
        except Exception as exc:
            logger.error("%s error: %s", type(self).__name__, exc)
            return self._hold(f"Error: {exc}")

    def _hold(self, reason: str, indicators: Optional[Dict] = None) -> StrategySignal:
        return StrategySignal(
            strategy_name=self.name,
            direction=SignalDirection.HOLD,
            reasoning=reason,
            indicators=indicators or {},
        )


@StrategyRegistry.register
class FibonacciRetracementStrategy(_FibonacciLevelsStrategy):
    """Fibonacci Retracement — support/resistance at retracement levels."""

    name = "fibonacci_retracement"
    description = "Fibonacci retracement: support/resistance levels"

    LEVELS = (0.236, 0.382, 0.5, 0.618, 0.786)
    LEVEL_KEY = "fib_level"
    LEVEL_LABEL = "fib"
    NO_SIGNAL_REASON = "Price between fib levels"


@StrategyRegistry.register
class FibonacciFanStrategy(_FibonacciLevelsStrategy):
    """Fibonacci Fan — trend support/resistance via fan lines."""

    name = "fibonacci_fan"
    description = "Fibonacci fan: trend support/resistance lines"

    LEVELS = (0.382, 0.5, 0.618)
    LEVEL_KEY = "fan_level"
    LEVEL_LABEL = "fib fan"
    NO_SIGNAL_REASON = "No fib fan signal"


__all__ = ["FibonacciFanStrategy", "FibonacciRetracementStrategy"]
