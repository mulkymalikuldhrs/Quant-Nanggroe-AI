"""A confirmed Solana swap must reach the guards, and must not be reported
as a failure after the funds have already left the wallet.

Two defects, one line, in `SolanaBroker.place_order`
(`quant_nanggroe/exchange/solana/broker.py`):

1. `broker.py:378` read `_status`, a name the function never received and
   never bound. Every successful order raised `NameError` -- AFTER
   `execute_swap` had already broadcast the swap.
2. The values compared against it, `("closed", "partially_closed",
   "placed")`, are not in the vocabulary `JupiterV6Client.execute_swap`
   produces. `jupiter.py:408-418` emits exactly `confirmed` / `failed` /
   `unknown`, so even with the name bound the guard notification could
   never fire.

The combination is worse than a crash. `NameError` is caught by the bare
`except Exception` at `broker.py:383` and re-raised as
`OrderError("Failed to place swap order: ...")` -- so the caller is told
the order failed while the swap is live on-chain. That is the fail-open
shape this repo treats as its worst outcome: capital leaves the wallet and
the system reports failure. `GuardPipeline.on_fill`
(`quant_nanggroe/exchange/guards.py:615`) is explicitly written to never
abort an already-filled order; this call site defeated that contract from
the outside.

`tests/test_guard_pipeline_state.py` proves the pipeline honours `on_fill`.
It never proved any *broker* calls it, which is why the defect survived:
the consumer was tested, the producer never was.

DELETE WHEN: Solana swap fills are reported through a path that calls
`on_fill` unconditionally, or `place_order` stops translating chain status
into the `Order.status` field the guards need.
"""

from __future__ import annotations

import asyncio
import re
from pathlib import Path

from quant_nanggroe.exchange.base import ExchangeConfig, ExchangeState
from quant_nanggroe.exchange.guards import (
    BaseGuard,
    GuardPipeline,
    GuardResult,
    GuardVerdict,
)
from quant_nanggroe.exchange.solana.broker import SolanaBroker
from quant_nanggroe.exchange.solana.jupiter import (
    SOL_MINT,
    USDC_MINT,
    JupiterQuote,
    JupiterSwapResult,
)
from quant_nanggroe.types.orders import Order, OrderSide, OrderStatus, OrderType


class _RecordingGuard(BaseGuard):
    """Stands in for CooldownGuard/MaxPositionGuard.

    `GuardPipeline.on_fill` (`guards.py:640-657`) calls `record_trade` when
    present and `update_position` when a notional is derivable. This records
    what the pipeline actually delivered, so a missing notification is
    observable as a missing record rather than as an absence nobody checks.

    It subclasses `BaseGuard` because `GuardPipeline.add_guard`
    (`guards.py:524-531`) rejects anything else -- a fake the real pipeline
    refuses to accept would test nothing.
    """

    @property
    def name(self) -> str:
        return "RecordingGuard"

    def __init__(self) -> None:
        self.recorded: list[str] = []
        self.position_updates: list[tuple[str, float]] = []

    def check(self, order, context=None) -> GuardResult:
        return GuardResult(
            guard_name=self.name,
            verdict=GuardVerdict.PASS,
            reason="",
        )

    def record_trade(self, symbol: str) -> None:
        self.recorded.append(symbol)

    def update_position(self, symbol: str, notional: float) -> None:
        self.position_updates.append((symbol, notional))


class _Jupiter:
    """Fake Jupiter client returning the requested chain status verbatim.

    `execute_swap` counts its own calls, so a test can prove the swap was
    already submitted before the code under test raised.
    """

    def __init__(self, status: str) -> None:
        self._status = status
        self.swaps_executed = 0

    async def get_quote(self, **kwargs):
        return JupiterQuote(
            input_mint=SOL_MINT,
            output_mint=USDC_MINT,
            in_amount=str(kwargs.get("amount", 0)),
            out_amount="1000000",
            other_amount_threshold="990000",
            price_impact_pct=0.0,
            route_plan=[],
            slippage_bps=50,
        )

    async def execute_swap(self, *args, **kwargs):
        self.swaps_executed += 1
        return JupiterSwapResult(
            signature="sig-1",
            input_mint=SOL_MINT,
            output_mint=USDC_MINT,
            in_amount="1000000000",
            out_amount="1000000",
            status=self._status,
            fee=5000,
        )


def _broker(jupiter_status, guard):
    """A connected broker whose REAL default guard pipeline accepts the order.

    `SolanaBroker.__init__` (broker.py:99) builds the production pipeline via
    `build_default_guard_pipeline(name="solana")`. Its `MaxPositionGuard`
    refuses every order when no equity is supplied -- correctly, per its own
    message ("an assumed equity is not a limit"). Swapping in a pipeline
    carrying only the recording guard keeps the broker's pre-trade gate
    honest (the swap is genuinely attempted) while leaving the fill
    notification as the only thing under test.
    """
    broker = SolanaBroker(ExchangeConfig(exchange_id="solana", sandbox=True))
    jupiter = _Jupiter(jupiter_status)
    broker._jupiter = jupiter
    broker._wallet = object()  # _require_wallet only checks truthiness
    broker._state = ExchangeState.CONNECTED
    broker._guard_pipeline = GuardPipeline(name="solana-test")
    broker._guard_pipeline.add_guard(guard)
    return broker, jupiter


async def _place(broker):
    return await broker.place_order(
        symbol="SOL/USDC",
        side=OrderSide.SELL,
        order_type=OrderType.MARKET,
        quantity=1.0,
        price=100.0,
    )


def _run(coro):
    return asyncio.run(coro)


def test_a_confirmed_swap_tells_the_guards_it_filled():
    """The defect. `broker.py:378` raised `NameError` on the name `_status`,
    so a swap that had ALREADY been broadcast on-chain was converted into
    `OrderError` and the guards never heard about the fill."""
    guard = _RecordingGuard()
    broker, _ = _broker("confirmed", guard)

    order = _run(_place(broker))

    assert order.status is OrderStatus.FILLED
    assert guard.recorded == ["SOL/USDC"], (
        "the guards were never told the fill happened: CooldownGuard will "
        "pass the next order on this symbol and MaxPositionGuard keeps "
        "seeing an empty book"
    )


def test_a_confirmed_swap_is_not_reported_as_a_failure():
    """The fail-open half. The `NameError` was swallowed by the bare
    `except Exception` at `broker.py:383` and re-raised as `OrderError` --
    the caller is told the order failed while the swap is live on-chain."""
    broker, jupiter = _broker("confirmed", _RecordingGuard())

    # The defect raised OrderError out of place_order, so reaching the
    # assertions at all is half the proof. `Order` has no `error` field
    # (`types/orders.py:54-75`) -- an error is an exception here, not a
    # value -- so the observable is the returned status plus the recorded
    # broker_order_id, which is the on-chain signature.
    order = _run(_place(broker))

    assert jupiter.swaps_executed == 1, "the swap was never submitted"
    assert order.status is OrderStatus.FILLED, (
        "a swap the chain confirmed was not reported as filled: %s" % order.status
    )
    assert order.broker_order_id == "sig-1", (
        "the live on-chain signature was lost"
    )
    assert order.filled_quantity == 1.0, (
        "a confirmed swap was reported as holding nothing"
    )


def test_a_failed_swap_is_not_filed_as_a_fill():
    """`failed` means the chain rejected it. Telling the guards it filled
    would start a cooldown for a trade that never happened."""
    guard = _RecordingGuard()
    broker, _ = _broker("failed", guard)

    _run(_place(broker))

    assert guard.recorded == [], "a rejected swap started the cooldown"


def test_an_unobserved_swap_is_not_filed_as_a_fill():
    """`unknown` means the chain never reported the outcome
    (jupiter.py:400-408). The swap may still settle. Guards must not be
    told either way, and the order must not be filed as a terminal state."""
    guard = _RecordingGuard()
    broker, _ = _broker("unknown", guard)

    order = _run(_place(broker))

    assert order.status is OrderStatus.PENDING, (
        "an unobserved outcome was filed as a terminal state"
    )
    assert guard.recorded == [], "an unobserved swap started a cooldown"


def test_the_status_vocabulary_is_the_one_jupiter_actually_emits():
    """Guards the fix against a vocabulary that does not exist.

    `jupiter.py:408-418` produces exactly `confirmed` / `failed` /
    `unknown`. The dead line compared against `closed` /
    `partially_closed` / `placed`, none of which the client can ever return
    -- so even with `_status` bound, the notification could never fire.
    """
    import quant_nanggroe.exchange.solana.jupiter as jupiter_mod

    source = Path(jupiter_mod.__file__).read_text(encoding="utf-8")

    produced = set()
    for line in source.splitlines():
        stripped = line.strip()
        if not stripped.startswith("status = "):
            continue
        # Every string literal on the RHS is a value the client can return,
        # whether it is a bare assignment (jupiter.py:408 `status = "unknown"`)
        # or a conditional (jupiter.py:418 `"failed" if meta.err else
        # "confirmed"`). Matching literals -- not the whole expression --
        # is what makes this pin hold under a rename.
        produced.update(re.findall(r'"([A-Za-z_]+)"', stripped[len("status = "):]))

    assert "confirmed" in produced
    assert "unknown" in produced
    assert produced <= {"confirmed", "failed", "unknown"}, (
        "the chain-status vocabulary grew: %s -- the guard-notification "
        "condition in broker.py must be updated with it" % sorted(produced)
    )
