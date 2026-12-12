"""Live-engine local ledger must follow broker-confirmed fills only."""
import sqlite3
from types import SimpleNamespace

import pytest

from quant_nanggroe.live_engine import LiveEngine


class FakeExecution:
    def __init__(self, result):
        self.result = result
        self.signals = []

    def get_current_price(self, symbol, side):
        return 1.085

    def calculate_position_size(self, symbol, side, entry_price, stop_loss_price):
        return 0.1

    def get_exchange_balance(self):
        return 1000.0

    def execute_signal(self, signal, price, balance):
        self.signals.append((signal, price, balance))
        return self.result


class FakeThesisRisk:
    def __init__(self):
        self.registered = []
        self.unregistered = []

    def thesis_register_position(self, *args, **kwargs):
        self.registered.append((args, kwargs))

    def thesis_unregister(self, symbol):
        self.unregistered.append(symbol)


class FakePerformance:
    def __init__(self):
        self.results = []

    def record_trade_result(self, strategy, pnl):
        self.results.append((strategy, pnl))


def make_engine(execution_result):
    engine = LiveEngine.__new__(LiveEngine)
    engine._exec = FakeExecution(execution_result)
    engine.risk = SimpleNamespace(get_balance=lambda: 1000.0)
    engine.production = {"risk": FakeThesisRisk()}
    engine.perf = FakePerformance()
    engine._can_open_new_position = lambda symbol: (True, "ok")
    engine.db = sqlite3.connect(":memory:")
    engine.db.executescript(
        """
        CREATE TABLE positions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT, side TEXT, entry_price REAL, quantity REAL,
            entry_time TEXT, highest_since_entry REAL, strategy TEXT,
            stop_loss REAL DEFAULT 0, take_profit REAL DEFAULT 0,
            partial_exit_price REAL DEFAULT 0, exited_qty REAL DEFAULT 0,
            status TEXT DEFAULT 'open', contract_size REAL DEFAULT 1
        );
        CREATE TABLE trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT, side TEXT, entry_price REAL, exit_price REAL,
            quantity REAL, entry_time TEXT, exit_time TEXT, pnl REAL, strategy TEXT
        );
        CREATE TABLE portfolio (key TEXT PRIMARY KEY, value REAL);
        INSERT INTO portfolio VALUES ('balance', 1000.0);
        INSERT INTO portfolio VALUES ('total_trades', 0);
        INSERT INTO portfolio VALUES ('winning_trades', 0);
        """
    )
    return engine


def test_open_position_does_not_write_ledger_without_confirmed_fill():
    engine = make_engine({"status": "rejected", "executed": False})

    result = engine._open_position("EURUSD", 1.085, "validated_strategy")

    assert result is False
    assert engine.db.execute("SELECT COUNT(*) FROM positions").fetchone()[0] == 0
    signal = engine._exec.signals[0][0]
    assert signal.quantity == 0.1
    assert signal.metadata["strategy"] == "validated_strategy"


def test_open_position_records_actual_broker_fill_not_requested_values():
    engine = make_engine({
        "status": "filled",
        "executed": True,
        "quantity": 0.08,
        "price": 1.08625,
        "fill_id": "fill-open-1",
    })

    result = engine._open_position("EURUSD", 1.085, "validated_strategy")

    row = engine.db.execute(
        "SELECT entry_price, quantity, strategy FROM positions"
    ).fetchone()
    assert result is True
    assert row == (1.08625, 0.08, "validated_strategy")
    assert engine.production["risk"].registered


def make_open_position(engine):
    engine.db.execute(
        "INSERT INTO positions (symbol, side, entry_price, quantity, entry_time, "
        "highest_since_entry, strategy, partial_exit_price, exited_qty, status) "
        "VALUES (?,?,?,?,?,?,?,?,?,?)",
        ("EURUSD", "long", 1.08, 0.2, "2026-11-26T00:00:00", 1.08,
         "validated_strategy", 0.0, 0.0, "open"),
    )
    engine.db.commit()
    return {
        "id": 1,
        "symbol": "EURUSD",
        "side": "long",
        "entry_price": 1.08,
        "quantity": 0.2,
        "entry_time": "2026-11-26T00:00:00",
        "strategy": "validated_strategy",
        "partial_exit_price": 0.0,
        "exited_qty": 0.0,
    }


def test_close_rejection_does_not_mutate_local_balance_or_position():
    engine = make_engine({"status": "rejected", "executed": False})
    position = make_open_position(engine)

    result = engine._close_position(position, 1.09, "stop")

    status = engine.db.execute("SELECT status, exited_qty FROM positions").fetchone()
    balance = engine.db.execute(
        "SELECT value FROM portfolio WHERE key='balance'"
    ).fetchone()[0]
    assert result is False
    assert status == ("open", 0.0)
    assert balance == 1000.0
    assert engine.db.execute("SELECT COUNT(*) FROM trades").fetchone()[0] == 0
    signal = engine._exec.signals[0][0]
    assert signal.quantity == 0.2
    assert signal.metadata["reduce_only"] is True


def test_partial_close_updates_only_confirmed_filled_quantity():
    engine = make_engine({
        "status": "filled",
        "executed": True,
        "quantity": 0.1,
        "price": 1.09,
        "fill_id": "fill-close-1",
    })
    position = make_open_position(engine)

    result = engine._close_position(position, 1.089, "take_profit_partial", quantity=0.1)

    status, exited_qty, partial_price = engine.db.execute(
        "SELECT status, exited_qty, partial_exit_price FROM positions"
    ).fetchone()
    trade = engine.db.execute(
        "SELECT quantity, exit_price, pnl FROM trades"
    ).fetchone()
    assert result is True
    assert status == "open"
    assert exited_qty == pytest.approx(0.1)
    assert partial_price == pytest.approx(1.09)
    assert trade == pytest.approx((0.1, 1.09, 0.001))
    assert engine.production["risk"].unregistered == []
