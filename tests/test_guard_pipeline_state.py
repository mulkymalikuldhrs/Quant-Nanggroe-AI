"""The stateful guards must learn what has already happened.

`CooldownGuard` and `MaxPositionGuard` decide from history -- when this
symbol last traded, what is currently open. Neither can derive that from the
order it is currently judging, so both have to be told after a fill.

Nobody told them. Across the whole repo the only `record_trade` /
`update_position` calls were the definitions themselves, so two of the three
default guards passed every order forever: a cooldown that never started and
a position cap that always saw an empty book. Both read as enforcement.
"""

from __future__ import annotations

import pytest

from quant_nanggroe.exchange.guards import (
    BaseGuard,
    CooldownGuard,
    GuardPipeline,
    GuardResult,
    GuardVerdict,
    MaxPositionGuard,
    build_default_guard_pipeline,
)
from quant_nanggroe.types.orders import Order, OrderSide, OrderStatus, OrderType


def _order(order_id: str = "1", symbol: str = "EURUSD",
           quantity: float = 100.0, price: float = 1.1) -> Order:
    return Order(
        id=order_id,
        client_order_id=f"c{order_id}",
        symbol=symbol,
        side=OrderSide.BUY,
        order_type=OrderType.MARKET,
        quantity=quantity,
        price=price,
        status=OrderStatus.FILLED,
    )


def test_the_default_pipeline_carries_two_stateful_guards():
    """Precondition. If this changes, the tests below stop describing the
    shipped configuration and start describing a hypothetical one."""
    names = [g.name for g in build_default_guard_pipeline(name="t").guards]
    assert "CooldownGuard" in names
    assert "MaxPositionGuard" in names


def test_a_fill_starts_the_cooldown():
    """The defect: nothing recorded the trade, so the second order on the
    same symbol sailed straight through the cooldown window."""
    pipeline = GuardPipeline()
    pipeline.add_guard(CooldownGuard(seconds=60.0))
    pipeline.add_guard(_PassGuard())

    pipeline.on_fill(_order("1"))
    result = pipeline.check(_order("2"))

    assert not result.passed, (
        "a second order on the same symbol passed a 60s cooldown after the "
        "first one filled -- the cooldown is not tracking anything"
    )
    assert any("ooldown" in r for r in result.reasons), (
        f"expected a cooldown reason, got {result.reasons}"
    )


def test_the_cooldown_does_not_block_a_different_symbol():
    """A rule that refuses everything is not enforcement, it is an outage."""
    pipeline = GuardPipeline()
    pipeline.add_guard(CooldownGuard(seconds=60.0))
    pipeline.add_guard(_PassGuard())

    pipeline.on_fill(_order("1", symbol="EURUSD"))
    result = pipeline.check(_order("2", symbol="GBPUSD"))

    assert result.passed, (
        f"a cooldown on EURUSD blocked a first order on GBPUSD: "
        f"{result.reasons}"
    )


def test_the_position_cap_sees_what_is_already_open():
    """The other inert guard. It compared against an empty book, so the cap
    could never bind no matter how large the position grew."""
    pipeline = GuardPipeline()
    pipeline.add_guard(_PassGuard())
    pipeline.add_guard(MaxPositionGuard(max_pct=0.10, portfolio_value=10_000.0))

    # 4 x 100 units @ 1.1 = 440 notional; the cap is 10% of 10,000 = 1,000.
    for i in range(4):
        pipeline.on_fill(_order(str(i)))

    result = pipeline.check(_order("5", quantity=1_000.0))
    assert not result.passed, (
        "an order taking the position past its 10% cap was allowed -- the "
        "cap is still seeing an empty book"
    )


def test_a_fill_below_the_cap_is_still_permitted():
    """Pins that the tracking did not turn the cap into a blanket refusal."""
    pipeline = GuardPipeline()
    pipeline.add_guard(_PassGuard())
    pipeline.add_guard(MaxPositionGuard(max_pct=0.10, portfolio_value=10_000.0))

    pipeline.on_fill(_order("1", quantity=100.0))
    result = pipeline.check(_order("2", quantity=100.0))

    assert result.passed, f"a small order was refused: {result.reasons}"


def test_a_raising_guard_does_not_stop_the_others_hearing_the_fill():
    """The order is already on-chain. A guard that throws here must not
    leave the remaining guards uninformed -- that would re-instate the defect
    for whichever guard happens to sit after the failing one."""
    pipeline = GuardPipeline()
    pipeline.add_guard(_ExplodingGuard())
    pipeline.add_guard(CooldownGuard(seconds=60.0))
    pipeline.add_guard(_PassGuard())

    pipeline.on_fill(_order("1"))  # must not raise

    result = pipeline.check(_order("2"))
    assert not result.passed, (
        "a guard that raised during on_fill swallowed the fill, so the "
        "cooldown downstream never started"
    )
    assert any("ooldown" in r for r in result.reasons), (
        f"the cooldown did not record the fill: {result.reasons}"
    )


class _PassGuard(BaseGuard):
    """A guard with nothing to say, so a test observes only the one under
    examination."""

    @property
    def name(self) -> str:
        return "always_pass"

    def check(self, order, context=None):
        return GuardResult(verdict=GuardVerdict.PASS, guard_name=self.name,
                           reason="", details={})


class _ExplodingGuard(BaseGuard):
    """Throws while being told about a fill."""

    @property
    def name(self) -> str:
        return "explodes"

    def check(self, order, context=None):
        return GuardResult(verdict=GuardVerdict.PASS, guard_name=self.name,
                           reason="", details={})

    def record_trade(self, symbol):
        raise RuntimeError("boom")
