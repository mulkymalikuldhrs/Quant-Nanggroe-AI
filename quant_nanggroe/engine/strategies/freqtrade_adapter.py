"""Freqtrade-style strategy interface adapter for QNA.

Provides a compatibility path so freqtrade-like strategies can be wrapped
without copying freqtrade source and without importing freqtrade at runtime.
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


class FreqtradeStrategyAdapter(Strategy):
    """Wraps a freqtrade-style strategy class with QNA's Strategy interface.

    This is an adapter-only integration; it does not import freqtrade code.
    Subclasses or factory callers should supply the wrapped methods or pass
    a thin shim object via ``wrapped``.
    """

    name = "freqtrade_adapter"
    description = "Freqtrade-style strategy interface adapter"

    def __init__(self, parameters: Optional[StrategyParameters] = None, wrapped: Optional[Any] = None) -> None:
        params = parameters or StrategyParameters()
        super().__init__(parameters=params)
        self.wrapped = wrapped

    @staticmethod
    def _coerce_indicators(value: Any) -> Dict[str, Any]:
        if value is None:
            return {}
        if isinstance(value, dict):
            return value
        if hasattr(value, "to_dict"):
            if hasattr(value, "iloc"):
                try:
                    return value.iloc[-1].to_dict()
                except Exception:
                    pass
            try:
                return value.to_dict()
            except Exception:
                pass
        return {}

    def generate_signal(self, data: Any, symbol: str = "", **kwargs: Any) -> StrategySignal:
        try:
            if self.wrapped is None:
                return self._hold("No wrapped freqtrade strategy provided", symbol=symbol)

            indicators = self._coerce_indicators(
                self.wrapped.populate_indicators(data, {}) if hasattr(self.wrapped, "populate_indicators") else None
            )

            entry_signal = None
            if hasattr(self.wrapped, "populate_entry_trend"):
                entry_signal = self.wrapped.populate_entry_trend(data, indicators)

            direction = self._entry_direction(entry_signal)
            if direction == SignalDirection.HOLD and hasattr(self.wrapped, "populate_exit_trend"):
                exit_signal = self.wrapped.populate_exit_trend(data, indicators)
                if self._exit_signaled(exit_signal):
                    direction = SignalDirection.SELL

            return StrategySignal(
                strategy_name=self.name,
                symbol=symbol,
                direction=direction,
                strength=SignalStrength.WEAK,
                confidence=0.5 if direction != SignalDirection.HOLD else 0.0,
                reasoning="freqtrade adapter signal",
                indicators=indicators,
            )
        except Exception as exc:
            return self._hold(f"Error: {exc}", symbol=symbol)

    @staticmethod
    def _entry_direction(entry_signal: Any) -> SignalDirection:
        """Map a freqtrade entry-trend frame to a direction.

        Only the ``enter_long``/``enter_short`` columns carry entry intent;
        indicator columns added by ``populate_indicators`` must not be read
        as entry signals.
        """
        if entry_signal is None:
            return SignalDirection.HOLD
        if getattr(entry_signal, "iloc", None) is not None:
            row = entry_signal.iloc[-1]
            enter_long = bool(row.get("enter_long", 0)) if hasattr(row, "get") else False
            enter_short = bool(row.get("enter_short", 0)) if hasattr(row, "get") else False
            if enter_long:
                return SignalDirection.BUY
            if enter_short:
                return SignalDirection.SELL
            return SignalDirection.HOLD
        if isinstance(entry_signal, dict):
            if entry_signal.get("enter_long"):
                return SignalDirection.BUY
            if entry_signal.get("enter_short"):
                return SignalDirection.SELL
            return SignalDirection.HOLD
        return SignalDirection.BUY if entry_signal else SignalDirection.HOLD

    @staticmethod
    def _exit_signaled(exit_signal: Any) -> bool:
        if exit_signal is None:
            return False
        if getattr(exit_signal, "iloc", None) is not None:
            row = exit_signal.iloc[-1]
            if hasattr(row, "get"):
                return bool(row.get("exit_long", 0) or row.get("exit_short", 0))
            return bool(exit_signal.iloc[-1].any())
        if isinstance(exit_signal, dict):
            return bool(exit_signal.get("exit_long") or exit_signal.get("exit_short"))
        return bool(exit_signal)

    def _hold(self, reason: str, symbol: str = "") -> StrategySignal:
        return StrategySignal(
            strategy_name=self.name,
            symbol=symbol,
            direction=SignalDirection.HOLD,
            strength=SignalStrength.WEAK,
            confidence=0.0,
            reasoning=reason,
        )


__all__ = ["FreqtradeStrategyAdapter"]
