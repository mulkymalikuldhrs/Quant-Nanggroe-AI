"""CRITICAL regression: MaxPositionGuard notional must include contract size.

Audit finding (critical, qna_main-FINDINGS-2026-12-11): ``max_position.py:50``
computed ``abs(order.quantity * (order.price or 0.0))``. ``quantity`` is in
LOTS on every live path, so a 1.0-lot EURUSD order read as ~$1.10 of exposure
instead of $110,000 and the per-symbol concentration cap never fired. A
priceless MARKET order also read as zero exposure. Both must be refused /
measured at real notional.
"""

from __future__ import annotations

from quant_nanggroe.engine.execution.base import Order, OrderSide, OrderType
from quant_nanggroe.engine.execution.guards.max_position import MaxPositionGuard


def _guard(max_pct: float = 0.10, portfolio: float = 10_000.0) -> MaxPositionGuard:
    guard = MaxPositionGuard(max_pct=max_pct)  # 10% of 10k = 1,000 allowed
    guard.update_portfolio_value(portfolio)
    return guard


def _fx_order(quantity: float, price, contract_size=100_000.0) -> Order:
    return Order(
        id="fx",
        symbol="EURUSD",
        side=OrderSide.BUY,
        order_type=OrderType.MARKET,
        quantity=quantity,
        price=price,
        metadata={"contract_size": contract_size},
    )


def test_one_lot_eurusd_breaches_the_cap_at_real_notional():
    """1 lot @ 1.10 with contract 100,000 is $110,000 exposure, not $1.10."""
    result = _guard().check(_fx_order(1.0, 1.10))
    assert result["allowed"] is False, result
    assert "110000" in result["reason"], result


def test_small_fx_lot_within_cap_is_allowed():
    """0.001 lot @ 1.10 is $110, inside the $1,000 cap."""
    result = _guard().check(_fx_order(0.001, 1.10))
    assert result["allowed"] is True, result


def test_unpriced_market_order_is_refused_not_measured_at_zero():
    """Negative control: no price => unmeasured exposure => refuse."""
    result = _guard().check(_fx_order(5.0, None))
    assert result["allowed"] is False, result
    assert "UNMEASURED" in result["reason"], result


def test_invalid_contract_size_is_refused():
    """Negative control: a non-numeric contract size cannot be measured."""
    order = _fx_order(0.01, 1.10, contract_size="bogus")
    result = _guard().check(order)
    assert result["allowed"] is False, result
    assert "UNMEASURED" in result["reason"], result


def test_unit_quantity_without_contract_metadata_keeps_unit_semantics():
    """Callers sizing in units (no FX lot) keep quantity*price semantics."""
    order = Order(
        id="btc",
        symbol="BTCUSD",
        side=OrderSide.BUY,
        order_type=OrderType.MARKET,
        quantity=0.01,
        price=81_108.2,
    )
    result = _guard().check(order)  # 811.08 < 1,000
    assert result["allowed"] is True, result
