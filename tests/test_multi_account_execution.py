"""Multi-account execution routing, per-account risk, and journal tagging.

One manager can hold several broker terminals. An order that names its account
must reach THAT terminal, be checked against THAT account's kill-switch slice
and risk state, and be journalled with that login. Falling back to another
account is a wrong-book fill, so it is refused instead.
"""

from __future__ import annotations

import asyncio
import sqlite3
import types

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
    """Minimal connected broker stand-in for one login."""

    def __init__(self, login: int):
        self.login = login
        self.name = f"mt5-{login}"
        self.is_connected = True
        self.submitted: list[str] = []

    async def get_positions(self, symbol=None):
        return []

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
        self.submitted.append(order.id)
        order.status = OrderStatus.FILLED
        order.metadata["fill_price"] = order.price
        return order


class _Risk:
    def __init__(self, name: str):
        self.name = name
        self.calls: list[dict] = []
        self.state = types.SimpleNamespace(
            peak_equity=10_000.0, current_equity=10_000.0,
            daily_pnl=0.0, weekly_pnl=0.0,
        )
        self.drawdown_monitor = types.SimpleNamespace(update=lambda eq: None)

    def check_trade(self, **kwargs):
        self.calls.append(kwargs)
        return {"verdict": "APPROVED"}

    def check_total_concentration(self, book, portfolio_value):
        return {"verdict": "APPROVED"}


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


def _order(login: int = 0, order_id: str = "multi-acct") -> Order:
    return Order(
        id=order_id,
        symbol="EURUSD",
        side=OrderSide.BUY,
        order_type=OrderType.MARKET,
        quantity=0.01,
        price=1.0870,
        account_login=login,
    )


# ── routing ──────────────────────────────────────────────────────────────────

def test_an_order_naming_an_account_routes_to_that_terminal(state_file):
    broker_a, broker_b = _Broker(A), _Broker(B)
    em = _manager([broker_a, broker_b])

    assert em._route_order(_order(A)) == broker_a.name
    assert em._route_order(_order(B)) == broker_b.name


def test_an_order_for_an_unconnected_account_is_refused_not_rerouted(state_file):
    broker_a, broker_b = _Broker(A), _Broker(B)
    broker_a.is_connected = False
    em = _manager([broker_a, broker_b])

    with pytest.raises(RuntimeError, match=f"account {A}"):
        em._route_order(_order(A))


def test_an_untagged_order_keeps_the_legacy_primary_route(state_file):
    broker_a, broker_b = _Broker(A), _Broker(B)
    em = _manager([broker_a, broker_b])
    assert em._route_order(_order(0)) == broker_a.name


# ── kill switch, per account, through execute_order ──────────────────────────

def test_a_halted_account_is_blocked_and_its_sibling_still_trades(state_file):
    """NEGATIVE CONTROL: A's halt must actually stop A, not merely spare B."""
    halter = KillSwitch(account=A)
    halter.set_flatten_execution_manager_factory(lambda: None)
    halter.activate(KillSwitchLevel.LEVEL_1, reason="manual")

    broker_a, broker_b = _Broker(A), _Broker(B)
    em = _manager([broker_a, broker_b])
    # A named account needs its own risk book before execution; B's order is
    # testing halt isolation, not the absent-manager refusal.
    em.register_account_risk_manager(B, _Risk("b"))
    assert asyncio.run(em.execute_order(_order(A, "blocked-a"))) is None
    assert broker_a.submitted == [], "the halted account reached its broker"

    fill = asyncio.run(em.execute_order(_order(B, "allowed-b")))
    assert fill is not None, "B was blocked by A's halt"
    assert broker_b.submitted == ["allowed-b"]


# ── per-account risk ─────────────────────────────────────────────────────────

def test_each_account_is_checked_by_its_own_risk_manager(state_file):
    broker_a, broker_b = _Broker(A), _Broker(B)
    em = _manager([broker_a, broker_b])
    risk_a, risk_b = _Risk("a"), _Risk("b")
    em.register_account_risk_manager(A, risk_a)
    em.register_account_risk_manager(B, risk_b)

    assert asyncio.run(em.execute_order(_order(A, "a"))) is not None
    assert [c["symbol"] for c in risk_a.calls] == ["EURUSD"]
    assert risk_b.calls == [], "A's order was checked against B's risk state"

    assert asyncio.run(em.execute_order(_order(B, "b"))) is not None
    assert len(risk_b.calls) == 1


def test_an_unknown_account_cannot_register_a_zero_login(state_file):
    em = _manager([_Broker(A)])
    with pytest.raises(ValueError):
        em.register_account_risk_manager(0, _Risk("x"))


# ── journal tagging ──────────────────────────────────────────────────────────

def test_journal_rows_carry_the_account_login(tmp_path, monkeypatch):
    from quant_nanggroe.engine import journal_sync

    db = tmp_path / "journal.db"
    monkeypatch.setattr(journal_sync, "_JOURNAL_DB", db)

    assert journal_sync.record_open(
        ticket=11, symbol="EURUSD", strategy="s", account_login=A
    )
    assert journal_sync.record_close(
        ticket=11, exit_price=1.10, pnl=12.5, account_login=A
    )
    con = sqlite3.connect(db)
    row = con.execute(
        "SELECT account_login, outcome FROM trades WHERE ticket = 11"
    ).fetchone()
    con.close()
    assert row[0] == A
    assert row[1] is not None


def test_a_legacy_journal_is_migrated_without_losing_rows(tmp_path, monkeypatch):
    from quant_nanggroe.engine import journal_sync

    db = tmp_path / "legacy.db"
    con = sqlite3.connect(db)
    con.execute(
        "CREATE TABLE trades (id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " ticket INTEGER UNIQUE, symbol TEXT, strategy TEXT,"
        " open_time INTEGER, outcome TEXT)"
    )
    con.execute(
        "INSERT INTO trades (ticket, symbol, strategy, outcome)"
        " VALUES (7, 'EURUSD', 'old', 'win')"
    )
    con.commit()
    con.close()

    journal_sync._ensure_schema(db)

    con = sqlite3.connect(db)
    cols = {r[1] for r in con.execute("PRAGMA table_info(trades)")}
    row = con.execute("SELECT account_login FROM trades WHERE ticket = 7").fetchone()
    con.close()
    assert "account_login" in cols
    assert row[0] == 0, "an unknown legacy login must stay 0, not be guessed"
