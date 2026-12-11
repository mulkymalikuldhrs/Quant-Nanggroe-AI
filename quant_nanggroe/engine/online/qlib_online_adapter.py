"""Qlib online inference adapter for QNA.

Adapts Qlib `OnlineManager` concepts to QNA rolling inference workflow.
Provides prepare/get-signals hooks compatible with QNA live engine.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import pandas as pd

from quant_nanggroe.engine.strategies.base import (
    SignalDirection,
    SignalStrength,
    StrategySignal,
)


class QlibOnlineError(Exception):
    """Raised when Qlib online adapter cannot proceed."""


class QlibOnlineAdapter:
    """Rolling inference adapter with Qlib-style prepare/signal hooks."""

    name = "qlib_online_adapter"

    def __init__(self, window: int = 30, step: int = 1) -> None:
        self.window = int(window)
        self.step = int(step)
        self._models: Dict[str, Any] = {}

    def prepare(self, ohlcv: pd.DataFrame, models: Optional[Dict[str, Any]] = None) -> None:
        """Prepare rolling windows and optional model registry.

        Fail-closed: if Qlib is unavailable, raises clear error.
        """
        try:
            import qlib  # noqa: F401 - optional dependency gate
            from qlib.workflow.online.manager import OnlineManager

            self._manager = OnlineManager()
        except Exception as exc:
            raise QlibOnlineError(f"Qlib online dependency unavailable: {exc}") from exc

        self._ohlcv = ohlcv
        self._models = models or {}

    def get_signals(self, symbol: str) -> list[StrategySignal]:
        """Extract signals for a symbol from prepared rolling inference state."""
        try:
            manager = getattr(self, "_manager", None)
            if manager is None:
                raise QlibOnlineError("Online adapter not prepared")

            decisions = manager.get_signals(symbol) if hasattr(manager, "get_signals") else []
        except QlibOnlineError:
            raise
        except Exception as exc:
            raise QlibOnlineError(f"Signal extraction failed: {exc}") from exc

        signals: list[StrategySignal] = []
        for decision in decisions or []:
            action = str(getattr(decision, "action", getattr(decision, "direction", "hold"))).lower()
            direction = SignalDirection.HOLD
            if action in ("buy", "long"):
                direction = SignalDirection.BUY
            elif action in ("sell", "short"):
                direction = SignalDirection.SELL

            confidence = 0.0
            try:
                confidence = float(getattr(decision, "confidence", 0.0))
            except Exception:
                confidence = 0.0

            signals.append(
                StrategySignal(
                    strategy_name=self.name,
                    symbol=str(symbol),
                    direction=direction,
                    strength=SignalStrength.MODERATE if confidence > 0 else SignalStrength.WEAK,
                    confidence=confidence,
                    indicators={"source": "qlib_online_adapter", "decision": str(decision)},
                )
            )
        return signals


__all__ = ["QlibOnlineAdapter", "QlibOnlineError"]
