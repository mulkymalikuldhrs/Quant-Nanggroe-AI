"""The PROVEN reduce_only value is what guards and brokers see.

A caller may set ``metadata["reduce_only"] = True``.  ``ExecutionManager``
verifies that claim against the broker book, but it used to keep only a local
variable: the raw caller flag stayed on the order, and ``MaxPositionGuard``
reads that flag to decide whether an order reduces or opens exposure.  An
unproven True therefore understated exposure and could let an opening order
through the size guard.

The contract pinned here: after the proof, ``order.metadata["reduce_only"]``
equals the proven verdict — False when the book cannot prove a reduction,
True only when it can.
"""

from __future__ import annotations

import asyncio
import types

import pytest

from quant_nanggroe.engine.execution.base import (
    Order,
    OrderSide,
    OrderStatus,
    OrderType,
)
from quant_nanggroe.engine.risk.kill_switch import KillSwitch


@pytest.fixture(autouse=True)
def isolated_state(tmp_path, monkeypatch):
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(tmp_path / "ks.json"))
    monkeypatch.setenv("PERSISTENCE_BACKEND", "memory")


class _Broker:
    name = "fake-mt5"
    login = 0
    is_connected = True

    def __init__(self, open_positions=None):
        self._open = list(open_positions or [])
        self.submitted: list[Order] = []

    async def get_positions(self, symbol=None):
        return self._open

    async def get_account(self):
        return types.SimpleNamespace(
            balance=10_000.0, equity=10_000.0,
            margin_available=10_000.0, buying_power=10_000.0,
        )

    def get_current_price(self, symbol, side="buy"):
        return 1.0870

    def get_contract_size(self, symbol):
        return 100_000.0

    async def submit_order(self, order):
        self.submitted.append(order)
        order.status = OrderStatus.FILLED
        order.metadata["fill_price"] = order.price
        return order


class _Risk:
    def __init__(self):
        self.state = types.SimpleNamespace(
            peak_equity=10_000.0, current_equity=10_000.0,
            daily_pnl=0.0, weekly_pnl=0.0,
        )
        self.drawdown_monitor = types.SimpleNamespace(update=lambda eq: None)

    def check_trade(self, **kwargs):
        return {"verdict": "APPROVED"}

    def check_total_concentration(self, positions, portfolio_value):
        return {"verdict": "APPROVED"}

    def record_fill(self, symbol, *, risk_reducing=False):
        pass


def _manager(broker):
    from quant_nanggroe.engine.execution.manager import ExecutionManager

    em = ExecutionManager()
    em.audit: list[dict] = []
    em._record_audit = em.audit.append
    seen: dict[str, object] = {}

    def _guards(order, **kwargs):
        seen["reduce_only"] = order.metadata.get("reduce_only")
        return types.SimpleNamespace(allowed=True, guard_name="none", reason="")

    em._run_guards = _guards
    em.set_kill_switch(KillSwitch())
    em.set_risk_manager(_Risk())
    em.add_broker(broker, primary=True)
    return em, seen


def _order(claim_reduce_only: bool) -> Order:
    order = Order(
        id="ro",
        symbol="EURUSD",
        side=OrderSide.SELL if claim_reduce_only else OrderSide.BUY,
        order_type=OrderType.MARKET,
        quantity=0.01,
        price=1.0870,
    )
    if claim_reduce_only:
        order.metadata["reduce_only"] = True
    return order


def test_unproven_reduce_only_is_published_as_false_before_guards():
    """Empty book cannot prove a reduction: the guard must see opening risk."""
    broker = _Broker(open_positions=[])
    em, seen = _manager(broker)
    order = _order(claim_reduce_only=True)

    fill = asyncio.run(em.execute_order(order))

    assert fill is not None, em.audit
    assert seen["reduce_only"] is False
    assert order.metadata["reduce_only"] is False
    assert broker.submitted and broker.submitted[0].metadata["reduce_only"] is False


def test_proven_reduce_only_stays_true():
    """A verified close keeps the exemption for guards and the connector."""
    import quant_nanggroe.engine.execution.manager as manager_mod
    import quant_nanggroe.engine.execution.risk_reduction as reduction_mod

    broker = _Broker(open_positions=[object()])
    em, seen = _manager(broker)
    order = _order(claim_reduce_only=True)

    original = manager_mod.verify_risk_reducing
    original_source = reduction_mod.verify_risk_reducing
    # The guard-stage proof imports from the source module at call time; the
    # kill-switch proof uses the manager's module-level binding. Patch both.
    manager_mod.verify_risk_reducing = lambda *a, **k: True
    reduction_mod.verify_risk_reducing = lambda *a, **k: True
    try:
        fill = asyncio.run(em.execute_order(order))
    finally:
        manager_mod.verify_risk_reducing = original
        reduction_mod.verify_risk_reducing = original_source

    assert fill is not None, em.audit
    assert seen["reduce_only"] is True
    assert order.metadata["reduce_only"] is True
