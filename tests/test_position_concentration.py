"""Concentration must be measured on exposure, not on the last fill.

Seventeen BTCUSD positions opened inside three seconds on 2026-09-20 and closed
on 2026-09-21 for a combined **-1,436.98** — 727x the entire measured book's
net profit of +197.69. The journal shows the shape exactly:

    open 09-20 19:12:47 .. 19:12:50   (four seconds)
    all 17:  side=sell  sl=None  magic=0  strategy=unknown
    entry ~81,108 .. 81,114

Two defects in ``MaxPositionGuard`` made that invisible to the guard:

  1. ``update_position`` ASSIGNED. ``execute_order`` calls it once per fill
     with that fill's own notional, so after each fill the tracker reported the
     size of the most recent fill rather than the open position. The second
     through seventeenth same-symbol order were each validated against a
     position that was not actually open.

  2. A SELL computed ``new_notional = max(0.0, current_notional -
     order_notional)``. With a position that never accumulated, every SELL saw
     zero exposure and every one passed. A short is not an absence of risk.

These tests reproduce both, using the recorded ladder's own numbers.
"""

from __future__ import annotations

import pytest

from quant_nanggroe.engine.execution.base import Order, OrderSide, OrderType
from quant_nanggroe.engine.execution.guards.max_position import MaxPositionGuard


def _order(side: OrderSide, price: float = 81_108.2, quantity: float = 0.01) -> Order:
    return Order(
        id="ladder",
        symbol="BTCUSD.vx",
        side=side,
        order_type=OrderType.MARKET,
        quantity=quantity,
        price=price,
    )


def _guard(max_pct: float = 0.10, portfolio: float = 10_000.0) -> MaxPositionGuard:
    guard = MaxPositionGuard(max_pct=max_pct)
    guard.update_portfolio_value(portfolio)
    return guard


# ── 1. a short is exposure ────────────────────────────────────────────


def test_a_sell_position_is_not_treated_as_zero_exposure():
    """The core arithmetic defect: a SELL reduced notional toward zero.

    With the recorded geometry (portfolio 10,000, 5% cap = 500 allowed), each
    0.01 BTC fill is ~811 of exposure, so the very first sell already breaches.
    Pre-fix, every sell computed ``max(0.0, 0.0 - 811) = 0.0`` and passed.
    """
    guard = _guard(max_pct=0.05)

    first = guard.check(_order(OrderSide.SELL))
    assert first["allowed"] is False, (
        "the first 811-of-500 sell was allowed — a SELL must count as "
        f"exposure: {first}"
    )


def test_repeated_sells_on_one_symbol_eventually_breach_the_cap():
    """17 same-side fills cannot all pass. This is the recorded ladder."""
    guard = _guard(max_pct=0.05)

    allowed = sum(
        1 for _ in range(17) if guard.check(_order(OrderSide.SELL))["allowed"]
    )

    assert allowed == 0, (
        f"{allowed}/17 same-symbol sells were allowed — the ladder is still "
        "possible; each 811 fill exceeds the 500 cap on its own"
    )


def test_a_long_then_a_short_on_the_same_symbol_keeps_net_exposure():
    """Mixing sides must not let exposure unwind to zero.

    The guard holds a SIGNED notional and measures concentration on its
    magnitude. A 700 long against an 811 short leaves 111 of NET exposure
    -- not 1,511 of gross and not zero. With a 100 cap that net still
    breaches, so the guard must refuse: the old ``max(0.0, current -
    order)`` arithmetic computed 0.0 here and passed, which is the defect
    this file exists to close.
    """
    guard = _guard(max_pct=0.10, portfolio=1_000.0)  # 100 allowed
    guard.add_to_position("BTCUSD.vx", 700.0, OrderSide.BUY)

    result = guard.check(_order(OrderSide.SELL, price=81_108.2, quantity=0.01))

    assert result["allowed"] is False, (
        "a short against an existing long reported no exposure: " f"{result}"
    )


# ── 2. the tracker must accumulate, not assign ───────────────────────


def test_fill_tracking_accumulates_instead_of_overwriting():
    """Ten 100-unit fills are 1,000 of exposure, not 100."""
    guard = _guard()

    for _ in range(10):
        guard.add_to_position("EURUSD", 100.0, OrderSide.BUY)

    assert guard._current_positions["EURUSD"] == pytest.approx(1000.0), (
        "the tracker reported "
        f"{guard._current_positions['EURUSD']}, so every order after the first "
        "was checked against the last fill rather than the open position"
    )


def test_sells_accumulate_as_negative_exposure():
    guard = _guard()

    guard.add_to_position("BTCUSD.vx", 500.0, OrderSide.SELL)
    guard.add_to_position("BTCUSD.vx", 300.0, OrderSide.SELL)

    assert guard._current_positions["BTCUSD.vx"] == pytest.approx(-800.0)


def test_update_position_still_replaces_for_authoritative_reads():
    """A broker-reported position size must still be settable outright."""
    guard = _guard()
    guard.add_to_position("EURUSD", 100.0, OrderSide.BUY)

    guard.update_position("EURUSD", 4_250.0)

    assert guard._current_positions["EURUSD"] == pytest.approx(4_250.0)


def test_the_accumulated_position_actually_blocks_the_next_order():
    """End to end: track, then prove the guard acts on the total."""
    guard = _guard(max_pct=0.50, portfolio=10_000.0)   # 5,000 allowed
    guard.add_to_position("BTCUSD.vx", 4_900.0, OrderSide.BUY)

    result = guard.check(_order(OrderSide.BUY, quantity=0.01))

    assert result["allowed"] is False, (
        "4,900 of tracked exposure did not constrain a further 811 order: "
        f"{result}"
    )
    assert "exceed" in result["reason"].lower()