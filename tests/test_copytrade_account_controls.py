"""W19 / T20.2 + T19.3 — copytrade per-account controls.

``execute_order_copytrade`` used to gate the WHOLE broadcast once with the
DEFAULT RiskManager/KillSwitch and zeroed inputs (``check_trade`` with
``account_balance=0.0``, ``check_auto_activate`` with all-zero pnl). The real
RiskManager vetoes a zero balance → the broadcast was fail-closed dead in
production, or — worse — if a default manager approved it, every account leg
was accepted without per-account vetting.

The fix: per-leg gating with each broker's own resolved account identity,
balance, and PnL state. A veto skips that leg, not the broadcast.
"""

from __future__ import annotations

import asyncio
import types
import uuid

import pytest

from quant_nanggroe.engine.execution.base import (
    Order,
    OrderSide,
    OrderStatus,
    OrderType,
)
from quant_nanggroe.engine.risk.kill_switch import KillSwitch, KillSwitchLevel

A = 214157
B = 372044706


@pytest.fixture
def state_file(tmp_path, monkeypatch):
    path = tmp_path / "ks_state.json"
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(path))
    return path


class _Broker:
    def __init__(self, login: int, balance: float = 10_000.0,
                 connected: bool = True):
        self.login = login
        self.name = f"mt5-{login}"
        self.is_connected = connected
        self.balance = balance
        self.submitted: list[str] = []

    async def get_positions(self, symbol=None):
        return []

    async def get_account(self):
        return types.SimpleNamespace(
            balance=self.balance, equity=self.balance,
            margin_available=self.balance, buying_power=self.balance,
        )

    def get_current_price(self, symbol, side="buy"):
        return 1.0870

    def get_contract_size(self, symbol):
        return 100_000.0

    async def submit_order(self, order):
        self.submitted.append(order.id)
        order.status = OrderStatus.FILLED
        order.metadata["fill_price"] = order.price
        return order


class _Risk:
    """Records every check_trade invocation and its account_balance input."""

    def __init__(self, name: str, veto_zero_balance: bool = True):
        self.name = name
        self.veto_zero_balance = veto_zero_balance
        self.calls: list[dict] = []
        self.state = types.SimpleNamespace(
            peak_equity=10_000.0, current_equity=10_000.0,
            daily_pnl=0.0, weekly_pnl=0.0,
        )
        self.drawdown_monitor = types.SimpleNamespace(update=lambda eq: None)

    def check_trade(self, **kwargs):
        self.calls.append(kwargs)
        if (self.veto_zero_balance
                and float(kwargs.get("account_balance") or 0.0) <= 0.0):
            return {"verdict": "VETOED", "reason": "ZERO_BALANCE"}
        return {"verdict": "APPROVED"}

    def check_total_concentration(self, book, portfolio_value):
        return {"verdict": "APPROVED"}


def _manager(brokers, kill_switch=None, risk=None):
    from quant_nanggroe.engine.execution.manager import ExecutionManager

    em = ExecutionManager()
    em._record_audit = lambda entry: None
    em._run_guards = lambda order, **kwargs: types.SimpleNamespace(
        allowed=True, guard_name="none", reason=""
    )
    em.set_kill_switch(kill_switch if kill_switch is not None else KillSwitch())
    em.set_risk_manager(risk if risk is not None else _Risk("default"))
    for index, broker in enumerate(brokers):
        em.add_broker(broker, primary=index == 0)
    return em


def _order(order_id: str = "ct-order") -> Order:
    return Order(
        id=order_id,
        symbol="EURUSD",
        side=OrderSide.BUY,
        order_type=OrderType.MARKET,
        quantity=0.01,
        price=1.0870,
        metadata={"strategy": "ct", "reduce_only": False},
    )


def test_zero_balance_veto_blocks_broadcast(state_file):
    """NEGATIVE CONTROL (T20.2): the broadcast gate must feed REAL account
    balance, not the legacy zeros. A real RiskManager vetoes zero balance,
    so a broadcast still gated on 0.0 balance is dead in production. After
    the fix the default manager's verdict is irrelevant to per-leg gating —
    but the vetoed-zero-balance broadcast from the old code must stay a
    veto when the account really has no balance."""
    broke = _Broker(A, balance=0.0)
    funded = _Broker(B, balance=50_000.0)
    em = _manager([broke, funded])

    results = asyncio.run(em.execute_order_copytrade(_order("ct-nc")))

    by_broker = {f.broker_name: f for f in results}
    # The zero-balance leg must never reach its broker.
    assert broke.submitted == [], "zero-balance account leg was broadcast"
    assert by_broker[f"mt5-{A}"].status == "REJECTED"
    # The funded leg must still trade.
    assert funded.submitted, "funded sibling was killed by the broke account"
    assert by_broker[f"mt5-{B}"].status == "FILLED"


def test_each_leg_is_vetted_by_its_own_risk_manager(state_file):
    """Per-leg gating: a registered account-scoped RiskManager sees its own
    leg's real balance; the default manager must not judge B's leg."""
    broker_a, broker_b = _Broker(A), _Broker(B, balance=50_000.0)
    em = _manager([broker_a, broker_b])
    risk_b = _Risk("b", veto_zero_balance=False)
    em.register_account_risk_manager(B, risk_b)

    results = asyncio.run(em.execute_order_copytrade(_order("ct-per")))

    assert len(results) == 2
    # B's scoped manager judged B's leg with B's real balance.
    assert len(risk_b.calls) == 1
    assert float(risk_b.calls[0]["account_balance"]) == 50_000.0
    assert all(f.status == "FILLED" for f in results)


def test_account_scoped_halt_blocks_only_that_leg(state_file):
    """A halt scoped to account A must stop A's leg and let B's leg trade."""
    broker_a, broker_b = _Broker(A), _Broker(B)
    em = _manager([broker_a, broker_b])
    halter_a = KillSwitch(account=A)
    halter_a.set_flatten_execution_manager_factory(lambda: None)
    halter_a.activate(KillSwitchLevel.LEVEL_1, reason="manual")
    em._account_kill_switches[str(A)] = halter_a

    results = asyncio.run(em.execute_order_copytrade(_order("ct-halt")))

    by_broker = {f.broker_name: f for f in results}
    assert by_broker[f"mt5-{A}"].status == "REJECTED", (
        "halted account leg was broadcast")
    assert broker_a.submitted == []
    assert by_broker[f"mt5-{B}"].status == "FILLED"
    assert broker_b.submitted, "B's leg was killed by A's halt"


def test_disconnected_leg_still_skipped(state_file):
    """Pre-existing behavior preserved: disconnected brokers are SKIPPED,
    not attempted, and do not count as vetoes."""
    broker_a = _Broker(A, connected=False)
    broker_b = _Broker(B)
    em = _manager([broker_a, broker_b])

    results = asyncio.run(em.execute_order_copytrade(_order("ct-skip")))

    by_broker = {f.broker_name: f for f in results}
    assert by_broker[f"mt5-{A}"].status == "SKIPPED"
    assert by_broker[f"mt5-{B}"].status == "FILLED"


class _SLRisk(_Risk):
    """Mandates a percentage stop the way RiskGate does when the order
    carries none (checks.py: MANDATORY_STOP_LOSS_PCT -> stop_loss_required_pct)."""

    def __init__(self, pct: float):
        super().__init__("sl", veto_zero_balance=True)
        self.pct = pct
        self.applied: list[dict] = []

    def check_trade(self, **kwargs):
        self.calls.append(kwargs)
        if (self.veto_zero_balance
                and float(kwargs.get("account_balance") or 0.0) <= 0.0):
            return {"verdict": "VETOED", "reason": "ZERO_BALANCE"}
        return {"verdict": "APPROVED", "stop_loss_required_pct": self.pct}


def test_mandated_sl_is_applied_to_each_clone(state_file):
    """T20.2 checklist item 2: a risk-mandated stop must reach every broker
    clone, computed per leg. In execute_order the mandate derives the stop
    from entry and side; the copytrade path ignored the mandate entirely, so
    clones traded stop-less while the audit said risk was enforced."""
    broker_a, broker_b = _Broker(A), _Broker(B, balance=50_000.0)
    risk = _SLRisk(pct=2.0)
    em = _manager([broker_a, broker_b], risk=risk)

    results = asyncio.run(em.execute_order_copytrade(_order("ct-sl")))

    assert all(f.status == "FILLED" for f in results)
    for broker in (broker_a, broker_b):
        assert broker.submitted, f"{broker.name} leg never submitted"
        # _Broker.submit_order returns the clone; recover its stop via the
        # manager's tracked order is awkward — assert on the last submitted
        # clone object captured below instead.
    # Re-run capturing clone objects: submit_order stores only ids; use a
    # capturing broker.
    class _CaptureBroker(_Broker):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            self.clones = []

        async def submit_order(self, order):
            self.clones.append(order)
            return await super().submit_order(order)

    broker_a2, broker_b2 = _CaptureBroker(A), _CaptureBroker(B, balance=50_000.0)
    em2 = _manager([broker_a2, broker_b2], risk=_SLRisk(pct=2.0))
    asyncio.run(em2.execute_order_copytrade(_order("ct-sl2")))

    for broker in (broker_a2, broker_b2):
        assert len(broker.clones) == 1
        clone = broker.clones[0]
        entry = float(clone.price)
        expected = entry * (1 - 0.02)  # BUY: stop below entry
        assert clone.stop_loss == pytest.approx(expected, rel=1e-9), (
            f"{broker.name} clone carried stop_loss={clone.stop_loss}, "
            f"expected mandated 2% stop at {expected}"
        )
        assert clone.stop_price == pytest.approx(expected, rel=1e-9)


def test_mandated_sl_unpricable_leg_is_vetoed_not_broadcast(state_file):
    """No entry price -> the stop distance cannot be measured -> that leg is
    refused (STOP_LOSS_UNPRICABLE), matching execute_order's refusal rather
    than submitting a stop-less clone."""
    from quant_nanggroe.engine.execution.base import Order as _O

    broker_a, broker_b = _Broker(A), _Broker(B, balance=50_000.0)
    order = _order("ct-sl-np")
    order.price = 0.0
    em = _manager([broker_a, broker_b], risk=_SLRisk(pct=2.0))

    results = asyncio.run(em.execute_order_copytrade(order))

    by_broker = {f.broker_name: f for f in results}
    assert by_broker[f"mt5-{A}"].status == "REJECTED"
    assert by_broker[f"mt5-{A}"].reason == "STOP_LOSS_UNPRICABLE"
    assert broker_a.submitted == []
    # B's leg has the same unpricable input — both legs must refuse, and
    # neither may reach a broker stop-less.
    assert broker_b.submitted == []


def test_claimed_reduce_only_does_not_skip_the_mandated_stop(state_file):
    """R-01: a caller-claimed reduce_only is unproven in a copytrade broadcast.

    There is no single broker book to prove an opposite position, so the leg
    is opening risk and must carry the risk-mandated stop. Previously the
    claimed flag exempted the clone and it traded stop-less.
    """
    broker_a = _Broker(A)
    order = _order("ct-sl-close")
    order.metadata["reduce_only"] = True
    em = _manager([broker_a], risk=_SLRisk(pct=2.0))

    results = asyncio.run(em.execute_order_copytrade(order))

    assert results[0].status == "FILLED"
    # _SLRisk mandates a stop; the unproven claim must not exempt the clone.
    class _CaptureBroker(_Broker):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            self.clones = []

        async def submit_order(self, order):
            self.clones.append(order)
            return await super().submit_order(order)

    cap = _CaptureBroker(A)
    em2 = _manager([cap], risk=_SLRisk(pct=2.0))
    o2 = _order("ct-sl-close2")
    o2.metadata["reduce_only"] = True
    asyncio.run(em2.execute_order_copytrade(o2))
    assert cap.clones[0].stop_loss is not None
    assert float(cap.clones[0].stop_loss) > 0
