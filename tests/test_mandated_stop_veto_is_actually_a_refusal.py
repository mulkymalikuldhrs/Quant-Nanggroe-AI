"""A vetoed order must never reach the broker.

The defect
----------
`engine/execution/manager.py::execute_order` computes a MANDATED stop from the
order's entry price and the `stop_loss_required_pct` the risk verdict returns.
When that stop computes to a non-positive price, the branch recorded a
`RISK_VETOED` audit entry with reason `STOP_LOSS_NON_POSITIVE` -- and then FELL
THROUGH. `order.stop_loss` was set to the non-positive value and
`broker.submit_order` ran.

The sibling refusal twenty lines above (`STOP_LOSS_UNPRICABLE`) correctly ends
with `return None`. This one did not, so the audit log reported a refusal for
an order that in fact went to the exchange.

Why this is the worst class of bug in the repo
----------------------------------------------
A protection that reads as present but cannot fire. The operator's logs say the
order was vetoed; the exchange says it was filled. Nothing reconciles the two,
because nothing is checking.

What is pinned here
-------------------
The observable contract: a mandate whose stop price is non-positive produces NO
broker call at all. Asserted on the BROKER, not on the audit log -- an audit
entry is a claim about what happened, and this bug is precisely a claim that
did not match reality.

Both directions are covered. Refusing everything would satisfy the first test
while disabling stop-losses entirely, which is worse than the original defect,
so a viable mandate must still be applied.
"""
import asyncio
import types

import pytest

from quant_nanggroe.engine.execution.base import Order, OrderSide, OrderType
from quant_nanggroe.engine.execution.manager import ExecutionManager


class _RecordingBroker:
    """A broker that records submissions instead of sending them.

    `get_positions` returning a flat book is not incidental: `execute_order`
    treats a failed position query as fail-closed and blocks the order, so a
    fake lacking it would exercise that refusal instead of the mandate.
    """

    name = "recording-broker"
    is_connected = True

    def __init__(self) -> None:
        self.submitted: list[Order] = []


    async def get_account(self):
        # A balance of 0.0 is refused as INVALID_ACCOUNT_BALANCE, so a real
        # figure is required for any order to reach the mandate code.
        return types.SimpleNamespace(balance=100_000.0, equity=100_000.0)

    async def submit_order(self, order: Order) -> Order:
        self.submitted.append(order)
        return order

    async def get_positions(self) -> list:
        return []


def _order(entry: float) -> Order:
    """A single-position BUY whose notional is a sane fraction of the account.

    The quantity is small relative to entry because Check 1 computes exposure
    as notional/equity: `quantity * entry` must stay under 3x the $100k fake
    balance. The entry price doubles as the base for the mandated-stop
    arithmetic under test, so a mandate of 200% drives the stop negative and
    100% drives it to exactly zero.
    """
    return Order(
        id="probe-order-1",
        symbol="XAUUSD",
        side=OrderSide.BUY,
        order_type=OrderType.MARKET,
        quantity=0.0001,
        price=entry,
        # A real stop must be present: with stop_loss=0.0 the per-trade risk
        # computes as 100% of notional and the per-trade limit (0.5%) vetoes
        # before the mandate is reached. 0.999 puts risk-per-trade at 0.1%,
        # clearing that checkpoint. The order's OWN stop is irrelevant to the
        # defect -- it is overwritten by the mandate under test -- but it must
        # be viable so the mandate code is the thing actually exercised.
        stop_loss=entry * 0.999,
        metadata={"strategy": "probe_strategy"},
    )


def _mandated_pct(monkeypatch, tmp_path, pct: float):
    """Make the risk verdict demand `pct` percent on the order.

    The stop is derived from `verdict["stop_loss_required_pct"]`, so the test
    must control that value rather than a module constant. A mandated stop of
    100% on a positive entry drives the computed stop to exactly zero; above
    100% drives it negative. Both must be refused.
    """
    # The live kill-switch state file is a REAL level-3 halt, and
    # `ExecutionManager.__init__` builds a KillSwitch that reads the
    # process-wide QNA_KILL_SWITCH_STATE_FILE. Without this the order is
    # blocked by the live halt before the mandate is ever evaluated. The REAL
    # state file is NOT touched -- a halt on a money path is not a test
    # fixture. Same pattern as tests/test_kill_switch_flatten.py and
    # tests/test_em_risk_reads_fail_closed.py.
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE",
                       str(tmp_path / "ks_state.json"))

    from quant_nanggroe.engine.risk.manager import RiskManager

    em = ExecutionManager()
    broker = _RecordingBroker()
    em._brokers["recording-broker"] = broker
    monkeypatch.setattr(em, "_route_order", lambda order: "recording-broker")

    # A bare ExecutionManager has `_risk_manager = None`; the mandate path is
    # only reachable once one exists. A real RiskManager is used so the veto
    # arithmetic under test is the production one, not a stub's.
    from quant_nanggroe.engine.risk.manager import RiskManager as _RM
    # Drawdown is NOT read from `state` here: `check_trade` consults
    # `drawdown_monitor`, which `RiskManager.__init__` seeded from the
    # persisted peak (1479.05). Left alone it reports ~32% and the veto fires
    # before the mandate is reached. Resetting the monitor's own high-water
    # mark is what actually clears it; setting `state.peak_equity` alone does
    # not, because execute_order also calls `drawdown_monitor.update(...)`.
    em._risk_manager = _RM()
    em._risk_manager.state.peak_equity = 100_000.0
    em._risk_manager.state.current_equity = 100_000.0
    # `_peak` is the monitor's OWN high-water mark and `update()` only ever
    # raises it, so a persisted 1,000,000 survives every call and makes any
    # smaller equity read as a >=90% drawdown -- exactly 90.00% against the
    # 10% constitutional limit, which is what the veto reported. It must be
    # set directly; `update()` cannot lower it.
    em._risk_manager.drawdown_monitor._peak = 100_000.0
    em._risk_manager.drawdown_monitor._current_equity = 100_000.0
    em._risk_manager.drawdown_monitor._needs_rebaseline = True
    # `execute_order` calls `_sync_realized_pnl` on every order, which sets
    # `_pnl_sync_stale = True` when the deal query yields nothing, and
    # check_trade refuses a non-close order on it (manager.py:641). Stubbed to
    # a no-op so the mandate path is reached; the stale-sync refusal has its own
    # coverage and is not what this module is about.
    em._risk_manager._sync_realized_pnl = lambda: None
    em._risk_manager._pnl_sync_stale = False
    # The liquidity guard fails closed when no OHLCV provider is registered,
    # blocking every order before the mandate path is reached. This module
    # tests the mandated-stop arithmetic, not liquidity admission, so the
    # guard is stubbed at the same seam as `_sync_realized_pnl` above.
    em._liquidity_guard.check = lambda order: {"allowed": True, "reason": "stubbed in test"}

    real_check = em._risk_manager.check_trade

    def _check_trade(**kwargs):
        verdict = real_check(**kwargs)
        verdict["stop_loss_required_pct"] = pct
        return verdict

    monkeypatch.setattr(em._risk_manager, "check_trade", _check_trade)
    return em, broker


def _run(em, entry: float):
    return asyncio.run(em.execute_order(_order(entry)))


def test_a_non_positive_mandated_stop_never_reaches_the_broker(monkeypatch, tmp_path):
    """A 200% mandated stop on a 1.0 entry computes to -1.0. Nothing is sent."""
    em, broker = _mandated_pct(monkeypatch, tmp_path, 200.0)

    _run(em, entry=1.0)

    assert broker.submitted == [], (
        f"a VETOED order was submitted to the broker: {broker.submitted}. The "
        f"audit log said RISK_VETOED while the exchange received the order -- "
        f"the logs and reality disagreed and nothing detected it."
    )


def test_a_zero_mandated_stop_never_reaches_the_broker(monkeypatch, tmp_path):
    """100% on a 1.0 entry computes to exactly 0.0, which is `<= 0`."""
    em, broker = _mandated_pct(monkeypatch, tmp_path, 100.0)

    _run(em, entry=1.0)

    assert broker.submitted == [], (
        "a mandated stop computing to exactly 0.0 was submitted; the branch "
        "tests `<= 0` and must refuse"
    )


def test_the_refusal_is_recorded_as_a_veto(monkeypatch, tmp_path):
    """The refusal must still leave an audit trail naming the cause.

    Not the primary contract -- the broker assertion is -- but a silent refusal
    is its own failure mode: an operator cannot tell a mandate from a crash.
    """
    em, _broker = _mandated_pct(monkeypatch, tmp_path, 200.0)
    recorded: list[dict] = []
    em._record_audit = recorded.append  # type: ignore[method-assign]

    _run(em, entry=1.0)

    reasons = [e.get("reason") for e in recorded]
    assert "STOP_LOSS_NON_POSITIVE" in reasons, (
        f"the refusal left no STOP_LOSS_NON_POSITIVE audit entry; got {reasons}"
    )


def test_a_viable_mandated_stop_is_still_applied(monkeypatch, tmp_path):
    """A mandate computing to a real price must still be applied and sent.

    Without this, "always return None" would satisfy the tests above while
    disabling stop-losses entirely -- worse than the original bug.
    """
    em, broker = _mandated_pct(monkeypatch, tmp_path, 2.0)

    _run(em, entry=100.0)

    assert broker.submitted, (
        "a mandate computing to a viable stop price was still refused; the fix "
        "must refuse only the non-positive case"
    )
    assert broker.submitted[0].stop_loss == pytest.approx(98.0), (
        f"mandated stop was not applied correctly: "
        f"{broker.submitted[0].stop_loss}"
    )