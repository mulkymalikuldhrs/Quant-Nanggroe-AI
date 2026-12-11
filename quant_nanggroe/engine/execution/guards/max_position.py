"""Max Position Guard — Limit position concentration.

Prevents over-concentration in a single symbol by enforcing
maximum position size limits as a percentage of portfolio.
"""

from __future__ import annotations

import math
from typing import Dict, Optional

from quant_nanggroe.engine.execution.base import Order, OrderSide


class MaxPositionGuard:
    """Max Position Guard.

    Prevents position concentration by enforcing maximum position
    size limits. Can be configured per-symbol or as a global limit.

    Usage:
        guard = MaxPositionGuard(max_pct=0.10)
        result = guard.check(order)
    """

    def __init__(
        self,
        max_pct: float = 0.10,
        max_notional: Optional[float] = None,
    ) -> None:
        """Initialize max position guard.

        Args:
            max_pct: Maximum position size as fraction of portfolio (0.10 = 10%).
            max_notional: Maximum notional value for any single position.
        """
        self._max_pct = max_pct
        self._max_notional = max_notional
        self._current_positions: Dict[str, float] = {}  # symbol -> notional value
        self._portfolio_value: float = 0.0  # FAIL-CLOSED: must be set via update_portfolio_value()

    def check(self, order: Order) -> dict:
        """Check if order passes max position guard.

        Args:
            order: Order to check.

        Returns:
            Dict with 'allowed' (bool) and 'reason' (str).
        """
        # Notional must be quantity * contract_size * price. `quantity` is in
        # LOTS on every live path (manager.py stamps the broker's real
        # contract size into order.metadata before the guard pipeline runs).
        # Omitting contract_size made a 1.0-lot EURUSD order read as ~$1.10
        # of exposure instead of $110,000, so the per-symbol cap never fired.
        # An absent contract_size keeps the unit-quantity semantics callers
        # without an FX lot use. A present-but-invalid one, or an unpriced
        # order, is UNMEASURED exposure: refuse rather than read it as zero.
        _meta = order.metadata if isinstance(order.metadata, dict) else {}
        _cs_raw = _meta.get("contract_size")
        if _cs_raw is None:
            contract_size = 1.0
        else:
            try:
                contract_size = float(_cs_raw)
            except (TypeError, ValueError):
                contract_size = float("nan")
        _price = order.price
        if (
            _price is None
            or not math.isfinite(_price)
            or _price <= 0
            or not math.isfinite(contract_size)
            or contract_size <= 0
            or not math.isfinite(order.quantity)
        ):
            return {
                "allowed": False,
                "reason": (
                    "UNMEASURED notional for "
                    f"{order.symbol}: price={_price!r} "
                    f"contract_size={_cs_raw!r} quantity={order.quantity!r} — "
                    "the concentration cap cannot be evaluated, so the order "
                    "is refused rather than measured at zero exposure"
                ),
            }
        order_notional = abs(order.quantity * contract_size * _price)
        current_notional = self._current_positions.get(order.symbol, 0.0)
        _glog = __import__('logging').getLogger(__name__)
        _glog.debug("MaxPositionGuard.check: symbol=%s side=%s reduce_only=%s current_notional=%s order_notional=%s", order.symbol, order.side, bool((getattr(order, 'metadata', {}) or {}).get('reduce_only', False)), current_notional, order_notional)
        reduce_only = bool((getattr(order, 'metadata', {}) or {}).get('reduce_only', False))
        if reduce_only:
            if abs(current_notional) >= order_notional:
                new_notional = abs(abs(current_notional) - order_notional)
            else:
                new_notional = 0.0
        elif (current_notional > 0 and order.side == OrderSide.SELL) or (current_notional < 0 and order.side == OrderSide.BUY):
            new_notional = abs(abs(current_notional) - order_notional)
        else:
            new_notional = abs(current_notional) + order_notional
        # FAIL-CLOSED: portfolio value must be set before trading
        if self._portfolio_value <= 0:
            return {
                "allowed": False,
                "reason": "Portfolio value not initialized — cannot validate position size",
            }

        # Check percentage limit
        max_allowed = self._portfolio_value * self._max_pct
        if new_notional > max_allowed:
            return {
                "allowed": False,
                "reason": f"Position would exceed {self._max_pct:.0%} of portfolio "
                          f"({new_notional:.0f} > {max_allowed:.0f})",
            }

        # Check notional limit
        if self._max_notional and new_notional > self._max_notional:
            return {
                "allowed": False,
                "reason": f"Position would exceed max notional "
                          f"({new_notional:.0f} > {self._max_notional:.0f})",
            }

        return {"allowed": True, "reason": ""}

    def add_to_position(self, symbol: str, notional: float, side: OrderSide) -> None:
        """Accumulate a fill into the tracked position notional.

        ``update_position`` ASSIGNS. Called once per fill with that fill's own
        notional, it made the tracker report the size of the most recent fill
        rather than the size of the open position — so the second and later
        fills on a symbol were each checked against a position that was not
        actually open. Seventeen same-symbol positions in three seconds is
        what that looks like at scale.

        A SELL adds negative notional, so the tracker holds a signed value and
        concentration is measured on the exposure it represents.
        """
        signed = abs(float(notional)) * (1.0 if side == OrderSide.BUY else -1.0)
        self._current_positions[symbol] = (
            self._current_positions.get(symbol, 0.0) + signed
        )

    def update_position(self, symbol: str, notional: float) -> None:
        """Replace the tracked notional for a symbol.

        For an authoritative value read from the broker. To accumulate a fill,
        use :meth:`add_to_position` — assigning here silently discards the
        size of every prior fill.
        """
        self._current_positions[symbol] = notional

    def update_portfolio_value(self, value: float) -> None:
        """Update the total portfolio value.

        Args:
            value: New portfolio value.
        """
        self._portfolio_value = value

    def remove_position(self, symbol: str) -> None:
        """Remove a position from tracking.

        Args:
            symbol: Trading symbol.
        """
        self._current_positions.pop(symbol, None)
