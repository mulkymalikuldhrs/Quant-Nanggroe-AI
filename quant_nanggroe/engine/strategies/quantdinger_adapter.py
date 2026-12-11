"""QuantDinger strategy adapter for QNA.

Wraps a QuantDinger Strategy API V2 decision object (the canonical
``strategy_runtime.signals.StrategySignal`` shape produced by QuantDinger
runtimes/scripts) in QNA's ``Strategy`` interface expected by
``@StrategyRegistry.register``.

Adapter-only integration: this module MUST NOT import QuantDinger backend
code (Flask, DB, Celery, TA-Lib, ccxt, ...). The QuantDinger canonical
signal vocabulary is mirrored locally so importing QNA never activates
QuantDinger's dependency stack. QuantDinger is Apache License 2.0; this
adapter reuses its canonical action vocabulary and contract concepts only.

Canonical action vocabulary (QuantDinger ``strategy_runtime/signals.py``):

    open_long / add_long / close_short / reduce_short -> long-side (buy)
    open_short / add_short / close_long / reduce_long -> short-side (sell)

Fail-closed behavior: every failure mode (missing wrapped strategy, missing
``generate_signal`` method, runtime exception, invalid action) returns a safe
``HOLD`` ``StrategySignal`` with zero confidence and actionable reasoning.
"""

from __future__ import annotations

import logging
import math
from typing import Any, Dict, Optional

from quant_nanggroe.engine.strategies.base import (
    SignalDirection,
    SignalStrength,
    Strategy,
    StrategyParameters,
    StrategySignal,
)
from quant_nanggroe.engine.strategies.registry import StrategyRegistry

logger = logging.getLogger(__name__)

# Mirrors QuantDinger's CANONICAL_SIGNAL_ACTIONS — kept local so importing
# this adapter never imports QuantDinger's backend dependency stack.
QUANTDINGER_CANONICAL_ACTIONS = frozenset({
    "open_long",
    "close_long",
    "open_short",
    "close_short",
    "add_long",
    "add_short",
    "reduce_long",
    "reduce_short",
})

# Canonical action -> QNA SignalDirection mapping.
# Long-side actions (open/add long, close/reduce short) map to BUY;
# short-side actions (open/add short, close/reduce long) map to SELL.
_ACTION_DIRECTION_MAP: Dict[str, SignalDirection] = {
    "open_long": SignalDirection.BUY,
    "add_long": SignalDirection.BUY,
    "close_short": SignalDirection.BUY,
    "reduce_short": SignalDirection.BUY,
    "open_short": SignalDirection.SELL,
    "add_short": SignalDirection.SELL,
    "close_long": SignalDirection.SELL,
    "reduce_long": SignalDirection.SELL,
}


class QuantDingerAdapterError(RuntimeError):
    """Raised when QuantDinger integration is explicitly required but unavailable.

    ``generate_signal`` itself never raises — it fail-closes to HOLD. This
    typed error is for callers that explicitly require QuantDinger (e.g.
    wiring/health checks that must fail loudly rather than silently hold).
    """


def _safe_confidence(value: Any) -> float:
    """Clamp a confidence value to [0.0, 1.0]; NaN/garbage -> 0.0."""
    try:
        f = float(value)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(f):
        return 0.0
    return max(0.0, min(1.0, f))


@StrategyRegistry.register
class QuantDingerStrategyAdapter(Strategy):
    """Wraps a QuantDinger Strategy API V2 decision source in QNA's ``Strategy``.

    The wrapped object may be any object exposing ``generate_signal(data,
    symbol, **kwargs)`` (or a QuantDinger-style ``handle_data(context, data)``)
    that returns either:

    * a dict mapping with an ``"action"`` key (canonical action vocabulary), or
    * a duck-typed object with an ``action`` attribute (mirrors QuantDinger's
      canonical ``StrategySignal`` dataclass).

    The adapter never imports QuantDinger at import time. If QuantDinger itself
    is required but unavailable, callers may catch ``QuantDingerAdapterError``
    from ``require_quantdinger()``; ``generate_signal`` always fail-closes.
    """

    name = "quantdinger_adapter"
    description = "QuantDinger Strategy API V2 canonical-signal adapter"

    def __init__(
        self,
        parameters: Optional[StrategyParameters] = None,
        wrapped: Optional[Any] = None,
    ) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.wrapped = wrapped

    def generate_signal(self, data: Any, symbol: str = "", **kwargs: Any) -> StrategySignal:
        """Generate a QNA signal from market data via the wrapped QuantDinger source."""
        try:
            if self.wrapped is None:
                return self._hold("No QuantDinger strategy provided", symbol=symbol)

            handler = self._resolve_handler()
            if handler is None:
                return self._hold(
                    "Wrapped QuantDinger strategy missing generate_signal()/handle_data()",
                    symbol=symbol,
                )

            decision = self._invoke(handler, data, symbol, kwargs)
            return self._map_decision(decision, symbol)
        except QuantDingerAdapterError:
            raise
        except Exception as exc:  # pragma: no cover - defensive fail-closed path
            logger.debug("QuantDinger adapter error: %s", exc)
            return self._hold(f"QuantDinger error: {exc}", symbol=symbol)

    # ── QuantDinger availability contract ────────────────────────

    def require_quantdinger(self) -> None:
        """Explicitly verify QuantDinger is importable.

        Adapter-only integration means this check is opt-in: ``generate_signal``
        never depends on QuantDinger being importable. Callers that require the
        real QuantDinger runtime (health checks, wiring tests) call this and
        receive a typed ``QuantDingerAdapterError`` when unavailable.
        """
        try:
            import importlib

            importlib.import_module("quantdinger")  # noqa: F401 — availability probe only
        except Exception as exc:
            raise QuantDingerAdapterError(
                f"QuantDinger is unavailable: {exc}. "
                "Install QuantDinger (Apache-2.0) or pass a wrapped strategy."
            ) from exc

    # ── Wrapped-object dispatch ──────────────────────────────────

    def _resolve_handler(self) -> Optional[Any]:
        wrapped = self.wrapped
        for candidate in ("generate_signal", "handle_data"):
            handler = getattr(wrapped, candidate, None)
            if callable(handler):
                return handler
        if callable(wrapped):
            return wrapped
        return None

    def _invoke(self, handler: Any, data: Any, symbol: str, kwargs: Dict[str, Any]) -> Any:
        # Prefer the QNA-shaped call; fall back to QuantDinger's
        # handle_data(data) and handle_data(context, data) shapes.
        try:
            return handler(data, symbol=symbol, **kwargs)
        except TypeError:
            pass
        try:
            return handler(data)
        except TypeError:
            return handler(None, data)

    # ── Decision translation ─────────────────────────────────────

    @staticmethod
    def _extract_action(decision: Any) -> Optional[str]:
        if isinstance(decision, dict):
            raw = decision.get("action")
        else:
            raw = getattr(decision, "action", None)
        if raw is None:
            return None
        return str(raw).strip().lower()

    def _map_decision(self, decision: Any, symbol: str) -> StrategySignal:
        if decision is None:
            return self._hold("QuantDinger strategy returned no decision", symbol=symbol)

        action = self._extract_action(decision)
        if action is None:
            return self._hold("QuantDinger decision missing 'action'", symbol=symbol)

        direction = _ACTION_DIRECTION_MAP.get(action)
        if direction is None:
            return self._hold(
                f"Unsupported QuantDinger action: {action!r} "
                f"(expected one of {sorted(QUANTDINGER_CANONICAL_ACTIONS)})",
                symbol=symbol,
            )

        confidence = _safe_confidence(
            self._decision_field(decision, "confidence")
        )

        reasoning = self._decision_field(decision, "reason") or str(decision)
        reasoning = str(reasoning).strip() or f"QuantDinger action={action}"

        indicators: Dict[str, Any] = {
            "quantdinger_action": action,
            "quantdinger_position_side": _position_side(action),
            "quantdinger_reduce_only": action.startswith(("close_", "reduce_")),
        }

        for field in ("amount", "quote_amount", "price_hint", "target_weight"):
            value = self._decision_field(decision, field)
            if value is not None:
                indicators[f"quantdinger_{field}"] = value

        return StrategySignal(
            strategy_name=self.name,
            symbol=str(symbol or ""),
            direction=direction,
            strength=SignalStrength.MODERATE if confidence >= 0.5 else SignalStrength.WEAK,
            confidence=confidence,
            reasoning=reasoning,
            indicators=indicators,
        )

    @staticmethod
    def _decision_field(decision: Any, field: str) -> Any:
        if isinstance(decision, dict):
            return decision.get(field)
        return getattr(decision, field, None)

    def _hold(self, reason: str, symbol: str = "") -> StrategySignal:
        return StrategySignal(
            strategy_name=self.name,
            symbol=str(symbol or ""),
            direction=SignalDirection.HOLD,
            strength=SignalStrength.WEAK,
            confidence=0.0,
            reasoning=reason,
            indicators={"quantdinger_action": None},
        )


def _position_side(action: str) -> str:
    if "long" in action:
        return "long"
    if "short" in action:
        return "short"
    return ""


__all__ = ["QuantDingerStrategyAdapter", "QuantDingerAdapterError", "QUANTDINGER_CANONICAL_ACTIONS"]
