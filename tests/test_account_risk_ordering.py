"""W19 / T19.3 — account risk state resolved BEFORE account-dependent metrics.

``execute_order`` used to resolve ``risk_manager``/``kill_switch`` from the
order's (often unset) account_login, calculate the F14 risk-state fractions
from that manager, run the guard pipeline and kill-switch gate, and only then
route to a broker and re-resolve the managers. When the order did not name an
account, every account-dependent metric was computed against the DEFAULT
manager and never recalculated for the account the broker revealed —
account B's order was vetted with account A's risk state.

The fix: resolve the broker (and with it the real account identity) FIRST,
then resolve the account-scoped RiskManager/KillSwitch, and only then
compute risk metrics and run gates.
"""

from __future__ import annotations

import asyncio
import types

import pytest

from quant_nanggroe.engine.execution.base import (
    Order,
    OrderSide,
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
    def __init__(self, login: int, balance: float = 10_000.0):
        self.login = login
        self.name = f"mt5-{login}"
        self.is_connected = True
        self.submitted: list[str] = []
        self.balance = balance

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
        from quant_nanggroe.engine.execution.base import OrderStatus
        order.status = OrderStatus.FILLED
        order.metadata["fill_price"] = order.price
        return order


class _Risk:
    """RiskManager stand-in that records the balance it was asked about."""

    def __init__(self, name: str, balance: float = 10_000.0):
        self.name = name
        self.balance = balance
        self.calls: list[dict] = []
        self.state = types.SimpleNamespace(
            peak_equity=balance, current_equity=balance,
            daily_pnl=0.0, weekly_pnl=0.0,
        )
        self.drawdown_monitor = types.SimpleNamespace(update=lambda eq: None)

    def check_trade(self, **kwargs):
        self.calls.append(kwargs)
        return {"verdict": "APPROVED"}

    def check_total_concentration(self, positions, portfolio_value):
        from quant_nanggroe.engine.risk.manager import RiskManager
        return RiskManager.check_total_concentration(self, positions, portfolio_value)


def _manager(brokers, kill_switch=None):
    from quant_nanggroe.engine.execution.manager import ExecutionManager

    em = ExecutionManager()
    em._record_audit = lambda entry: None
    em._run_guards = lambda order, **kwargs: types.SimpleNamespace(
        allowed=True, guard_name="none", reason=""
    )
    em.set_kill_switch(kill_switch if kill_switch is not None else KillSwitch())
    em.set_risk_manager(_Risk("default"))
    for index, broker in enumerate(brokers):
        em.add_broker(broker, primary=index == 0)
    return em


def _order(login: int = 0, order_id: str = "acct-risk") -> Order:
    return Order(
        id=order_id,
        symbol="EURUSD",
        side=OrderSide.BUY,
        order_type=OrderType.MARKET,
        quantity=0.01,
        price=1.0870,
        account_login=login,
    )


def test_untagged_order_uses_broker_resolved_account_risk(state_file):
    """An order without account_login must be vetted by the RISK MANAGER OF
    THE BROKER IT WAS ROUTED TO, not the default manager."""
    broker_a, broker_b = _Broker(A), _Broker(B)
    em = _manager([broker_a, broker_b])
    risk_a = _Risk("a")
    risk_b = _Risk("b")
    em.register_account_risk_manager(A, risk_a)
    em.register_account_risk_manager(B, risk_b)

    # Untagged order routes to the primary broker = account A's terminal.
    # Registered manager for B must NOT be consulted for an A-terminal order.
    assert asyncio.run(em.execute_order(_order(0, "untagged"))) is not None
    assert [c["symbol"] for c in risk_a.calls] == ["EURUSD"]
    assert risk_b.calls == [], "untagged order was vetted with B's risk state"


def test_untagged_order_to_second_broker_is_vetted_by_that_account(state_file):
    """THE BUG: an untagged order routed (via fallback/health routing) to a
    NON-primary broker whose account has its own RiskManager must be vetted
    by THAT manager from the first risk read — not by the default manager
    with a late re-resolution after guards already ran."""
    broker_a, broker_b = _Broker(A), _Broker(B)
    # Force routing to B: A is disconnected, B is the only connected one.
    broker_a.is_connected = False
    em = _manager([broker_a, broker_b])

    risk_b = _Risk("b")
    em.register_account_risk_manager(B, risk_b)

    fill = asyncio.run(em.execute_order(_order(0, "fallback-to-b")))
    assert fill is not None
    # The resolved account's manager must be the one that judged the trade.
    assert [c["symbol"] for c in risk_b.calls] == ["EURUSD"], (
        "order fell back to B's terminal but B's risk manager never saw it")


def test_default_manager_veto_does_not_kill_b_account_order(state_file):
    """The pre-routing F14 read uses the DEFAULT manager's state. If the
    default manager's state is breached but account B's is clean, the order
    must be judged by B's state. Today the breach from the default manager
    poisons ks_daily/ks_weekly/ks_drawdown before B's manager is resolved,
    so the kill switch vetoes on A's numbers."""
    broker_a, broker_b = _Broker(A), _Broker(B)
    broker_a.is_connected = False
    em = _manager([broker_a, broker_b])

    # Default (A-side) manager: breached. B's manager: clean.
    em._risk_manager.state.daily_pnl = -500.0   # -5% of 10k, past -1.5%
    em._risk_manager.state.weekly_pnl = -500.0
    em._risk_manager.state.peak_equity = 10_000.0
    em._risk_manager.state.current_equity = 9_500.0
    risk_b = _Risk("b")  # clean state, balance 10k
    em.register_account_risk_manager(B, risk_b)

    fill = asyncio.run(em.execute_order(_order(0, "clean-b")))
    assert fill is not None, (
        "B's order was vetoed by the DEFAULT manager's breached state — "
        "account resolution happened after the risk read")


def test_halted_scoped_account_blocks_via_resolved_switch(state_file):
    """NEGATIVE CONTROL: a halt scoped to the broker-resolved account must
    block that order through the same account-scoped kill switch used by
    tagged orders — resolution order may not create a bypass."""
    broker_a, broker_b = _Broker(A), _Broker(B)
    em = _manager([broker_a, broker_b])
    # Pre-seed B's scoped switch (as _kill_switch_for would cache it) and
    # halt it: an order tagged B must consult this switch BEFORE metrics.
    halter_b = KillSwitch(account=B)
    halter_b.set_flatten_execution_manager_factory(lambda: None)
    halter_b.activate(KillSwitchLevel.LEVEL_1, reason="manual")
    em._account_kill_switches[str(B)] = halter_b
    # Every named account now requires its own RiskManager; A's order must be
    # gated by A's book, never the default manager.
    risk_a = _Risk("a")
    em.register_account_risk_manager(A, risk_a)

    assert asyncio.run(em.execute_order(_order(B, "halted-b"))) is None
    assert broker_b.submitted == [], "halted B reached its broker"
    # Sibling A untouched.
    assert asyncio.run(em.execute_order(_order(A, "ok-a"))) is not None


def test_kill_switch_metrics_come_from_resolved_risk_manager(state_file):
    """The F14 fractions fed to kill_switch.check_auto_activate must come
    from the RESOLVED (account-scoped) RiskManager's state, not the default
    manager's. A breached account-scoped manager must trip the halt."""
    broker_a, broker_b = _Broker(A), _Broker(B)
    em = _manager([broker_a, broker_b])

    # B's manager reports a daily loss beyond the -1.5% constitutional level.
    risk_b = _Risk("b", balance=10_000.0)
    risk_b.state.daily_pnl = -200.0  # -2% of 10k
    em.register_account_risk_manager(B, risk_b)

    fill = asyncio.run(em.execute_order(_order(B, "breached-b")))
    assert fill is None, "B's breach was invisible because metrics came from the default manager"
    assert broker_b.submitted == []
