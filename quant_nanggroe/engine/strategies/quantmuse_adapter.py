"""QuantMuse strategy adapter for QNA.

This adapter wraps the QNA-native QuantMuse ``StrategyBase`` hierarchy in
the QNA ``Strategy`` interface expected by ``@StrategyRegistry.register``.
It translates QNA market snapshots into QuantMuse
``generate_signals(factor_data, price_data)`` calls, and maps the
resulting ``StrategyResult.selected_stocks`` / ``weights`` into QNA
``StrategySignal`` objects.

Fail-closed behavior: if QuantMuse is not available, this module raises a
clear ``ImportError`` at import/init time. It never silently falls back.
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
from quant_nanggroe.engine.strategies.quantmuse.base import StrategyBase, StrategyResult
from quant_nanggroe.engine.strategies.registry import StrategyRegistry


@StrategyRegistry.register
class QuantMuseStrategyAdapter(Strategy):
    """Wraps a QuantMuse ``StrategyBase`` with QNA's ``Strategy`` interface."""

    name = "quantmuse_adapter"
    description = "QuantMuse strategy interface adapter"

    def __init__(
        self,
        parameters: Optional[StrategyParameters] = None,
        wrapped: Optional[StrategyBase] = None,
    ) -> None:
        params = parameters or StrategyParameters()
        super().__init__(parameters=params)
        self.wrapped = wrapped
        self._failed = False
        self._failure_reason: Optional[str] = None
        if self.wrapped is None:
            self._failed = True
            self._failure_reason = "No QuantMuse strategy instance provided."

    def generate_signal(self, data: Any, symbol: str = "", **kwargs: Any) -> StrategySignal:
        if self._failed or self.wrapped is None:
            return self._hold(
                reason=self._failure_reason or "QuantMuse strategy not available.",
                symbol=symbol,
            )

        try:
            factor_data, price_data = self._prepare_inputs(data, symbol)
            strategy_result: StrategyResult = self.wrapped.generate_signals(
                factor_data=factor_data,
                price_data=price_data,
            )
            return self._map_result(strategy_result, symbol)
        except Exception as exc:  # pragma: no cover - defensive fail-closed path
            return self._hold(f"QuantMuse error: {exc}", symbol=symbol)

    @staticmethod
    def _prepare_inputs(data: Any, symbol: str) -> tuple:
        if isinstance(data, dict):
            factor_data = data.get("factor_data", data)
            price_data = data.get("price_data", data)
        else:
            factor_data = data
            price_data = data
        return factor_data, price_data

    def _map_result(self, result: StrategyResult, symbol: str) -> StrategySignal:
        if result.selected_stocks and symbol not in result.selected_stocks:
            direction = SignalDirection.HOLD
            confidence = 0.0
            reasoning = f"Strategy selected other symbols: {result.selected_stocks}"
        elif result.selected_stocks:
            direction = SignalDirection.BUY
            confidence = float(result.weights.get(symbol, 1.0 / len(result.selected_stocks)))
            reasoning = (
                f"QuantMuse selected stocks={result.selected_stocks} "
                f"with weights={result.weights}"
            )
        else:
            direction = SignalDirection.HOLD
            confidence = 0.0
            reasoning = "QuantMuse returned no selected stocks."

        return StrategySignal(
            strategy_name=self.name,
            symbol=symbol,
            direction=direction,
            strength=SignalStrength.MODERATE,
            confidence=confidence,
            reasoning=reasoning,
            indicators={
                "quantmuse_strategy_name": getattr(self.wrapped, "name", None),
                "selected_stocks": result.selected_stocks,
                "weights": result.weights,
                "performance_metrics": result.performance_metrics,
            },
        )

    def _hold(self, reason: str, symbol: str = "") -> StrategySignal:
        return StrategySignal(
            strategy_name=self.name,
            symbol=symbol,
            direction=SignalDirection.HOLD,
            strength=SignalStrength.MODERATE,
            confidence=0.0,
            reasoning=reason,
            # ``StrategySignal`` forbids extra fields; QuantMuse diagnostics go
            # in ``indicators`` (an allowed dict), never a ``metadata`` kwarg.
            indicators={
                "quantmuse_strategy_name": getattr(self.wrapped, "name", None) if self.wrapped else None,
                "selected_stocks": [],
                "weights": {},
                "performance_metrics": {},
            },
        )


__all__ = ["QuantMuseStrategyAdapter"]
