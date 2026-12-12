"""Aggregate risk limits must be fed by real fills and by the broker's book.

Defects pinned here:

1. ``MAX_DAILY_TRADES`` and ``MAX_POSITIONS_TOTAL`` were checked against
   ``RiskState`` counters that only ``update_pnl`` advanced. ``update_pnl``
   runs on realised P&L, so on the ``ExecutionManager`` path the daily-trade
   cap counted nothing.
2. ``MAX_POSITIONS_TOTAL`` was enforced only inside ``live_engine`` and
   ``engine_bridge``. The ``ExecutionManager`` path (the API order route) had
   no aggregate position cap at all and could stack unlimited symbols, each
   individually inside ``MAX_POSITION_SIZE_PCT``.

The controls are: ``RiskManager.record_fill`` after a confirmed fill, a
state-based total-position veto inside ``check_trade``, and a broker-truth
position-count gate in ``ExecutionManager.execute_order`` that fails closed
when the book cannot be read. The tests below are negative controls: they
assert each guard refuses the case it exists for, and that a close still
passes so a cap never traps an open position.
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
from quant_nanggroe.engine.risk.manager import RiskManager


@pytest.fixture(autouse=True)
def isolated_kill_switch_file(tmp_path, monkeypatch):
    """Never touch the repository's shared kill-switch state."""
    monkeypatch.setenv(
        "QNA_KILL_SWITCH_STATE_FILE", str(tmp_path / "ks_state.json")
    )
    # RiskManager() defaults to the repo's file backend. Without this every
    # test would read and WRITE live risk state at data/persistence/.
    monkeypatch.setenv("PERSISTENCE_BACKEND", "memory")


# ── RiskManager.record_fill + state-based cap ────────────────────────────


def _rm(monkeypatch) -> RiskManager:
    """A RiskManager with a successful PnL sync, so gates beyond it are reached."""
    rm = RiskManager()
    rm.state.current_equity = 10_000.0
    rm.state.peak_equity = 10_000.0
    rm.state.margin_level = 500.0
    rm.state.daily_pnl = 0.0
    rm.state.weekly_pnl = 0.0
    rm.state.trade_count_today = 0
    rm.state.trade_count_week = 0
    rm.state.active_positions.clear()
    rm._pnl_sync_stale = False
    # A no-op, not a re-seed: check_trade calls this on every evaluation and a
    # re-seeding stub would wipe the fills record_fill just recorded.
    monkeypatch.setattr(rm, "_sync_realized_pnl", lambda: None, raising=True)
    return rm


def _entry(rm: RiskManager, **overrides) -> dict:
    kwargs = dict(
        symbol="EURUSD",
        direction="BUY",
        lot_size=0.01,
        entry=1.1000,
        stop_loss=1.0900,
        account_balance=10_000.0,
    )
    kwargs.update(overrides)
    return rm.check_trade(**kwargs)


def test_record_fill_advances_the_daily_trade_counter(monkeypatch):
    """The cap is only real if a confirmed entry fill advances it."""
    rm = _rm(monkeypatch)
    assert rm.state.trade_count_today == 0

    rm.record_fill("EURUSD")

    assert rm.state.trade_count_today == 1
    assert rm.state.trade_count_week == 1
    assert "EURUSD" in rm.state.active_positions


def test_record_fill_on_a_close_releases_both_slots(monkeypatch):
    """A close is not a new trade and must free the symbol and the cap slot."""
    rm = _rm(monkeypatch)
    rm.record_fill("EURUSD")
    rm.record_fill("XAUUSD")

    rm.record_fill("EURUSD", risk_reducing=True)

    assert rm.state.trade_count_today == 2, "a close must not consume a slot"
    assert rm.state.active_positions == ["XAUUSD"]


def test_total_position_cap_vetoes_a_new_entry(monkeypatch):
    """At the cap, a new symbol is refused with the aggregate reason code."""
    rm = _rm(monkeypatch)
    for symbol in ("EURUSD", "XAUUSD", "GBPUSD"):
        rm.record_fill(symbol)

    verdict = _entry(rm, symbol="USDJPY")

    assert verdict["verdict"] == "VETOED"
    assert verdict["failed_checkpoints"] == ["total_positions"]
    assert "Total position limit" in verdict["reason"]


def test_total_position_cap_never_blocks_a_close(monkeypatch):
    """A guard that traps an open position turns a bounded loss unbounded."""
    rm = _rm(monkeypatch)
    for symbol in ("EURUSD", "XAUUSD", "GBPUSD"):
        rm.record_fill(symbol)

    verdict = _entry(rm, symbol="EURUSD", direction="SELL", risk_reducing=True)

    assert verdict["verdict"] == "APPROVED", verdict.get("reason")


# ── ExecutionManager broker-truth gate ───────────────────────────────────


class _Broker:
    name = "fake-mt5"
    login = 0
    is_connected = True

    def __init__(self, open_positions=None, positions_error=None):
        self._open = list(open_positions or [])
        self._error = positions_error
        self.submitted: list[str] = []

    async def get_positions(self, symbol=None):
        if self._error is not None:
            raise self._error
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
        self.submitted.append(order.id)
        order.status = OrderStatus.FILLED
        order.metadata["fill_price"] = order.price
        return order


class _Risk:
    def __init__(self):
        self.fills: list[tuple[str, bool]] = []
        self.state = types.SimpleNamespace(
            peak_equity=10_000.0, current_equity=10_000.0,
            daily_pnl=0.0, weekly_pnl=0.0,
        )
        self.drawdown_monitor = types.SimpleNamespace(update=lambda eq: None)

    def check_trade(self, **kwargs):
        return {"verdict": "APPROVED"}

    def check_total_concentration(self, positions, portfolio_value):
        # Delegate to the real implementation: the test asserts the manager
        # enforces the verdict, not that this fake re-implements the limit.
        return RiskManager.check_total_concentration(self, positions, portfolio_value)

    def record_fill(self, symbol, *, risk_reducing=False):
        self.fills.append((symbol, risk_reducing))


def _manager(broker) -> object:
    from quant_nanggroe.engine.execution.manager import ExecutionManager

    em = ExecutionManager()
    em.audit: list[dict] = []
    em._record_audit = em.audit.append
    em._run_guards = lambda order, **kwargs: types.SimpleNamespace(
        allowed=True, guard_name="none", reason=""
    )
    em.set_kill_switch(KillSwitch())
    em.set_risk_manager(_Risk())
    em.add_broker(broker, primary=True)
    return em


def _order(order_id="agg", reduce_only=False) -> Order:
    order = Order(
        id=order_id,
        symbol="EURUSD",
        side=OrderSide.BUY,
        order_type=OrderType.MARKET,
        quantity=0.01,
        price=1.0870,
    )
    if reduce_only:
        order.metadata["reduce_only"] = True
        order.side = OrderSide.SELL
    return order


def test_broker_position_cap_blocks_a_new_entry():
    broker = _Broker(open_positions=[object(), object(), object()])
    em = _manager(broker)

    assert asyncio.run(em.execute_order(_order())) is None
    assert broker.submitted == []
    assert any(
        "MAX_POSITIONS_TOTAL_REACHED" in str(entry.get("reason"))
        for entry in em.audit
    ), em.audit


def test_broker_position_cap_allows_an_entry_below_the_cap():
    broker = _Broker(open_positions=[object(), object()])
    em = _manager(broker)

    assert asyncio.run(em.execute_order(_order())) is not None
    assert broker.submitted == ["agg"]


def test_unreadable_position_book_blocks_instead_of_assuming_empty():
    broker = _Broker(positions_error=RuntimeError("terminal offline"))
    em = _manager(broker)

    assert asyncio.run(em.execute_order(_order())) is None
    assert broker.submitted == []
    assert any(
        entry.get("action") == "POSITION_QUERY_FAILED" for entry in em.audit
    ), em.audit


def test_a_close_is_never_blocked_by_the_position_cap():
    broker = _Broker(open_positions=[
        object(), object(),
        types.SimpleNamespace(symbol="EURUSD", side="buy", quantity=0.01),
    ])
    em = _manager(broker)

    assert asyncio.run(em.execute_order(_order(reduce_only=True))) is not None
    assert broker.submitted == ["agg"]


def test_an_over_concentrated_book_vetoes_a_new_entry():
    """80 % of equity already in positions: adding another position must be
    refused even though the position COUNT is below its cap."""
    broker = _Broker(open_positions=[
        types.SimpleNamespace(market_value=5_000.0, unrealized_pnl=0.0, symbol="XAUUSD"),
        types.SimpleNamespace(market_value=3_500.0, unrealized_pnl=0.0, symbol="GBPUSD"),
    ])
    em = _manager(broker)

    assert asyncio.run(em.execute_order(_order())) is None
    assert broker.submitted == []
    assert any(
        "TOTAL_CONCENTRATION" in str(entry.get("reason")) for entry in em.audit
    ), em.audit


def test_a_book_at_the_concentration_limit_still_allows_entry():
    broker = _Broker(open_positions=[
        types.SimpleNamespace(market_value=8_000.0, unrealized_pnl=0.0, symbol="XAUUSD"),
    ])
    em = _manager(broker)

    assert asyncio.run(em.execute_order(_order())) is not None
    assert broker.submitted == ["agg"]


def test_a_close_is_never_blocked_by_concentration():
    broker = _Broker(open_positions=[
        types.SimpleNamespace(
            market_value=9_500.0,
            unrealized_pnl=0.0,
            symbol="XAUUSD",
        ),
        types.SimpleNamespace(
            market_value=0.0,
            unrealized_pnl=0.0,
            symbol="EURUSD",
            side="buy",
            quantity=0.01,
        ),
    ])
    em = _manager(broker)

    assert asyncio.run(em.execute_order(_order(reduce_only=True))) is not None
    assert broker.submitted == ["agg"]


def test_a_confirmed_entry_fill_is_recorded_on_the_risk_manager():
    broker = _Broker(open_positions=[])
    em = _manager(broker)

    asyncio.run(em.execute_order(_order()))

    assert em.get_risk_manager().fills == [("EURUSD", False)]


def test_a_confirmed_close_fill_is_recorded_as_risk_reducing():
    broker = _Broker(open_positions=[
        types.SimpleNamespace(symbol="EURUSD", side="buy", quantity=0.01),
    ])
    em = _manager(broker)

    asyncio.run(em.execute_order(_order(reduce_only=True)))

    assert em.get_risk_manager().fills == [("EURUSD", True)]
