"""W19 / T19.4 — PnL provenance fields recorded per fill.

Complements test_pnl_broker_reconciliation.py: the journal row must carry
WHERE its close PnL came from (close_reason) and the raw cost components
(commission), so a reader can distinguish broker-observed from estimated.
"""

from __future__ import annotations

import sqlite3
import uuid

import pytest

from quant_nanggroe.engine.execution import manager as exec_manager
from quant_nanggroe.engine.execution.base import (
    Fill,
    Order,
    OrderSide,
    OrderType,
)


@pytest.fixture
def journal(tmp_path, monkeypatch):
    from quant_nanggroe.engine import journal_sync as js

    db = tmp_path / "j.db"
    monkeypatch.setattr(js, "_JOURNAL_DB", db)
    js._ensure_schema(db)
    return js


def _open(js, ticket=9100, entry=1.0850):
    js.record_open(symbol="EURUSD", strategy="strat_fields", side="buy",
                   entry=entry, ticket=ticket)
    con = sqlite3.connect(str(js._get_db()))
    con.row_factory = sqlite3.Row
    try:
        return con.execute("SELECT * FROM trades WHERE ticket=?",
                           (ticket,)).fetchone()
    finally:
        con.close()


def _close(js, row_id):
    con = sqlite3.connect(str(js._get_db()))
    con.row_factory = sqlite3.Row
    try:
        return con.execute("SELECT * FROM trades WHERE id=?",
                           (row_id,)).fetchone()
    finally:
        con.close()


def _order_fill(*, commission=2.5, exit_price=1.0860, extra=None):
    order = Order(id="t-fields", symbol="EURUSD", side=OrderSide.SELL,
                  order_type=OrderType.MARKET, quantity=0.10,
                  price=exit_price,
                  metadata={"contract_size": 100_000.0, **(extra or {})})
    fill = Fill(id=str(uuid.uuid4()), order_id=order.id, symbol="EURUSD",
                side=OrderSide.SELL, quantity=0.10, price=exit_price,
                commission=commission)
    return order, fill


def test_estimated_close_records_provenance_fields(journal):
    """Close without broker-native PnL: the manager records the observed
    fill truth (exit price, commission) but files the row UNRESOLVED —
    the realized PnL belongs to the broker deal sync, never to a
    manager-side estimate."""
    row = _open(journal)
    order, fill = _order_fill(commission=2.5)

    assert exec_manager._journal_close_fill(order, fill) is True
    closed = _close(journal, row["id"])

    assert closed["close_reason"] == "awaiting_broker_deal"
    assert closed["pnl"] is None, (
        "no estimate may be written as realized PnL"
    )
    assert closed["outcome"] == "unresolved"
    assert closed["commission"] == pytest.approx(2.5)
    assert closed["exit_price"] == pytest.approx(1.0860)


def test_close_is_scoped_to_the_orders_account(journal):
    """Two accounts hold the same symbol; a close must update only its own.

    The old lookup took the newest open row for the symbol, so account B's
    position could be closed by account A's fill (and then fail to match on
    the account-scoped UPDATE).
    """
    ticket_a = 920001
    ticket_b = 920002
    journal.record_open(symbol="EURUSD", strategy="acct", side="buy",
                        entry=1.0850, ticket=ticket_a, account_login=111)
    journal.record_open(symbol="EURUSD", strategy="acct", side="buy",
                        entry=1.0850, ticket=ticket_b, account_login=222)

    order, fill = _order_fill(exit_price=1.0860)
    order.account_login = 111
    assert exec_manager._journal_close_fill(order, fill) is True

    con = sqlite3.connect(str(journal._get_db()))
    con.row_factory = sqlite3.Row
    try:
        rows = {
            r["ticket"]: r
            for r in con.execute(
                "SELECT ticket, account_login, close_time FROM trades "
                "WHERE ticket IN (?, ?)", (ticket_a, ticket_b),
            )
        }
    finally:
        con.close()

    assert rows[ticket_a]["close_time"] is not None
    assert rows[ticket_b]["close_time"] is None, (
        "another account's open position must not be closed by this fill"
    )
    assert rows[ticket_b]["account_login"] == 222


def test_broker_close_records_deal_provenance(journal):
    """Broker-native close: close_reason carries the source tag and the
    broker deal ticket for traceability."""
    row = _open(journal, ticket=9101)
    order, fill = _order_fill(extra={
        "broker_realized_pnl": 8.0,
        "broker_deal_ticket": 881_234,
    })
    del order.metadata["contract_size"]

    assert exec_manager._journal_close_fill(order, fill) is True
    closed = _close(journal, row["id"])

    assert closed["close_reason"].startswith("broker_native_pnl")
    assert "881234" in closed["close_reason"]
    assert closed["pnl"] == pytest.approx(8.0)


def test_conflict_close_records_both_values(journal):
    """Conflict close: the row is unresolved and close_reason carries BOTH
    values so reconciliation can audit the disagreement."""
    row = _open(journal, ticket=9102)
    order, fill = _order_fill(commission=0.0, extra={
        "broker_realized_pnl": -55.0,
        "broker_deal_ticket": 881_999,
    })

    assert exec_manager._journal_close_fill(order, fill) is True
    closed = _close(journal, row["id"])

    assert closed["outcome"] == "unresolved"
    assert closed["pnl"] is None
    assert "broker=-55.0" in closed["close_reason"]
    assert "estimate=" in closed["close_reason"], (
        "the conflicting estimate is still quoted in close_reason for audit"
    )


def test_commission_zero_means_measured_zero(journal):
    """commission 0.0 stays 0.0 in the row — None is reserved for 'never
    reported'; with no broker-native PnL the row stays unresolved and the
    pnl stays NULL for deal sync."""
    row = _open(journal, ticket=9103)
    order, fill = _order_fill(commission=0.0)

    assert exec_manager._journal_close_fill(order, fill) is True
    closed = _close(journal, row["id"])

    assert closed["commission"] == 0.0
    assert closed["pnl"] is None
    assert closed["outcome"] == "unresolved"
