"""W19 / T19.4 — broker-native realized PnL authoritative in journal closes.

``_journal_close_fill`` computed PnL as ``(exit - entry) * quantity`` — no
contract size, no commission, no swap, and no cross-check against a
broker-observed deal. On MT5 a 0.10-lot EURUSD move of 10 pips is $100, not
$1: the raw formula understates PnL by the contract size, and commissions/
swap were invisible entirely.

The fix (per AGENTS.md §"Broker reconciliation" and CANONICAL.md):
  - when the order metadata carries a broker-observed realized profit, that
    value (plus commission/swap) IS the journal PnL — never re-synthesized;
  - otherwise the estimator uses the contract size captured on the order at
    send time, and records commission as a separate, subtracted component;
  - a close whose fill price disagrees with a broker-reported deal is flagged
    (metadata ``pnl_reconciliation``), never silently averaged or dropped.
"""

from __future__ import annotations

import sqlite3
import types
import uuid

import pytest

from quant_nanggroe.engine.execution import manager as exec_manager
from quant_nanggroe.engine.execution.base import (
    Fill,
    Order,
    OrderSide,
    OrderStatus,
    OrderType,
)


@pytest.fixture
def journal(tmp_path, monkeypatch):
    from quant_nanggroe.engine import journal_sync as js

    db = tmp_path / "j.db"
    monkeypatch.setattr(js, "_JOURNAL_DB", db)
    js._ensure_schema(db)
    return js


def _open_row(js, *, symbol="EURUSD", side="buy", entry=1.0850, qty=0.10,
              ticket=9001):
    js.record_open(
        symbol=symbol, strategy="strat_t194", side=side, entry=entry,
        ticket=ticket,
    )
    con = sqlite3.connect(str(js._get_db()))
    con.row_factory = sqlite3.Row
    try:
        return con.execute(
            "SELECT * FROM trades WHERE ticket = ?", (ticket,)
        ).fetchone()
    finally:
        con.close()


def _order_and_fill(*, entry=1.0850, exit_price=1.0860, qty=0.10,
                    contract_size=100_000.0, metadata=None):
    order = Order(
        id="t194-close",
        symbol="EURUSD",
        side=OrderSide.SELL,
        order_type=OrderType.MARKET,
        quantity=qty,
        price=exit_price,
        metadata=dict(metadata or {}),
    )
    # contract size captured at send time by execute_order (manager.py:752)
    order.metadata["contract_size"] = contract_size
    fill = Fill(
        id=str(uuid.uuid4()),
        order_id=order.id,
        symbol=order.symbol,
        side=OrderSide.SELL,
        quantity=qty,
        price=exit_price,
        commission=7.0,
    )
    return order, fill


def test_close_without_broker_pnl_files_unresolved_for_deal_sync(journal):
    """No broker-native PnL: the manager must NOT write an estimate.

    The realized number belongs to the broker's deal record
    (sync_mt5_deals via history_deals_get). A manager-side price-delta
    estimate is a fabricated magnitude for any instrument whose
    commission/swap/contract spec differs from the assumption, and a
    plausible-looking wrong number in the journal is worse than an honest
    NULL that the deal sync overwrites.
    """
    row = _open_row(journal)
    order, fill = _order_and_fill()  # previously "10 pips * 0.10 lot * 100k = $10"

    assert exec_manager._journal_close_fill(order, fill) is True

    con = sqlite3.connect(str(journal._get_db()))
    con.row_factory = sqlite3.Row
    try:
        closed = con.execute(
            "SELECT pnl, exit_price, outcome, close_reason, commission FROM trades WHERE id = ?",
            (row["id"],),
        ).fetchone()
    finally:
        con.close()

    assert closed["pnl"] is None, (
        "the manager must never write a price-delta estimate as realized PnL"
    )
    assert closed["outcome"] == journal.OUTCOME_UNRESOLVED, (
        "awaiting broker deal truth means the outcome is not yet decided"
    )
    assert closed["exit_price"] == pytest.approx(1.0860), (
        "the fill price IS observed broker truth and is still recorded"
    )
    assert closed["commission"] == pytest.approx(7.0), (
        "the observed close-side commission is still recorded"
    )
    assert "awaiting_broker_deal" in str(closed["close_reason"] or "")


def test_broker_native_pnl_is_authoritative(journal):
    """When the broker observed the realized deal and no contract-size
    estimate is available, its PnL is written verbatim — never re-derived
    from the raw price delta (which would be 0.0001 here)."""
    row = _open_row(journal)
    # Broker says the deal realized 93.5 (its own commission/swap math);
    # no contract size on the order, so no independent estimate exists.
    order, fill = _order_and_fill(metadata={
        "broker_realized_pnl": 93.5,
        "broker_deal_ticket": 771_002,
    })
    del order.metadata["contract_size"]

    assert exec_manager._journal_close_fill(order, fill) is True

    con = sqlite3.connect(str(journal._get_db()))
    con.row_factory = sqlite3.Row
    try:
        closed = con.execute(
            "SELECT pnl, close_reason FROM trades WHERE id = ?",
            (row["id"],),
        ).fetchone()
    finally:
        con.close()

    assert closed["pnl"] == pytest.approx(93.5), (
        "broker-native realized PnL must be authoritative over the "
        "price-delta estimate"
    )
    assert "771002" in str(closed["close_reason"] or ""), (
        "the reconciled broker deal must be traceable in the row"
    )


def test_broker_deal_mismatch_flagged_not_synthesized(journal):
    """NEGATIVE CONTROL: a broker-reported PnL that wildly disagrees with
    the price-delta estimate must be recorded as UNRESOLVED for the value
    conflict — never silently written as if reconciled, and never dropped
    to a fabricated 0.0."""
    row = _open_row(journal)
    # Estimate says +100.0; broker says -55.0. That is not a rounding gap.
    order, fill = _order_and_fill(metadata={
        "broker_realized_pnl": -55.0,
        "broker_deal_ticket": 771_003,
    })

    assert exec_manager._journal_close_fill(order, fill) is True

    con = sqlite3.connect(str(journal._get_db()))
    con.row_factory = sqlite3.Row
    try:
        closed = con.execute(
            "SELECT pnl, outcome, close_reason FROM trades WHERE id = ?",
            (row["id"],),
        ).fetchone()
    finally:
        con.close()

    assert closed["outcome"] == journal.OUTCOME_UNRESOLVED, (
        "conflicting PnL evidence must file the row unresolved, not pick a "
        "winner silently"
    )
    assert closed["pnl"] is None, (
        "no single PnL can be claimed while broker and estimate disagree"
    )


def test_broker_pnl_without_contract_size_still_writes(journal):
    """Broker-native PnL needs no contract size; without one and without
    broker truth the row is filed UNRESOLVED (not left open with NULL
    exit price) so the deal sync — the only PnL authority — owns it."""
    row = _open_row(journal)
    order, fill = _order_and_fill(metadata={})
    del order.metadata["contract_size"]

    assert exec_manager._journal_close_fill(order, fill) is True, (
        "an unpriceable close is still a close: file it UNRESOLVED"
    )
    con = sqlite3.connect(str(journal._get_db()))
    con.row_factory = sqlite3.Row
    try:
        closed = con.execute(
            "SELECT pnl, exit_price, outcome, close_reason FROM trades WHERE id = ?",
            (row["id"],),
        ).fetchone()
    finally:
        con.close()
    assert closed["pnl"] is None
    assert closed["exit_price"] == pytest.approx(1.0860)
    assert closed["outcome"] == journal.OUTCOME_UNRESOLVED
    assert "awaiting_broker_deal" in str(closed["close_reason"] or "")
