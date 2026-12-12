"""F-03: the evolution gate needs a real broker-reconciliation signal.

`autonomous._run_evolution_cycle` has always read
`getattr(journal, "broker_reconciled", False)`, and no producer existed, so
every disable/weight change was permanently proposed-but-never-applied. The
property is now real; these are its controls.
"""

from __future__ import annotations

import sqlite3

import pytest

from quant_nanggroe.engine.evolution import evolution_journal as ej
from quant_nanggroe.engine.evolution import trade_journal_source as tjs


@pytest.fixture()
def journal_db(tmp_path, monkeypatch):
    path = tmp_path / "qna_trade_journal.db"
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE trades ("
        "ticket INTEGER, close_time INTEGER, pnl REAL, outcome TEXT)"
    )
    conn.commit()
    conn.close()
    monkeypatch.setattr(tjs, "canonical_journal_path", lambda: path)
    return path


def _journal(tmp_path) -> ej.EvolutionJournal:
    return ej.EvolutionJournal(path=tmp_path / "evolution.db")


def _row(path, *, close_time=1, pnl=1.0, outcome="win"):
    conn = sqlite3.connect(path)
    conn.execute(
        "INSERT INTO trades (ticket, close_time, pnl, outcome) VALUES (?,?,?,?)",
        (1, close_time, pnl, outcome),
    )
    conn.commit()
    conn.close()


def test_no_closed_trades_is_not_authoritative(journal_db, tmp_path):
    assert _journal(tmp_path).broker_reconciled is False


def test_one_unmeasured_exit_keeps_it_false(journal_db, tmp_path):
    _row(journal_db)
    assert _journal(tmp_path).broker_reconciled is True

    _row(journal_db, close_time=2, pnl=None, outcome="unresolved")
    assert _journal(tmp_path).broker_reconciled is False


def test_an_unresolved_outcome_alone_keeps_it_false(journal_db, tmp_path):
    _row(journal_db)
    _row(journal_db, close_time=2, pnl=0.0, outcome="unresolved")
    assert _journal(tmp_path).broker_reconciled is False


def test_open_rows_do_not_block_reconciliation(journal_db, tmp_path):
    _row(journal_db)
    _row(journal_db, close_time=None, pnl=None, outcome="open")
    assert _journal(tmp_path).broker_reconciled is True


def test_zero_pnl_is_unmeasured(journal_db, tmp_path):
    _row(journal_db, pnl=0.0, outcome="win")
    assert _journal(tmp_path).broker_reconciled is False


def test_one_zero_pnl_exit_keeps_it_false(journal_db, tmp_path):
    # Consistent with trade_journal_source._QUALIFYING_SQL: a stored 0.0 is not
    # a measured exit, so the gate must not pass while closed_trades would skip it.
    _row(journal_db)
    _row(journal_db, close_time=2, pnl=0.0, outcome="win")
    assert _journal(tmp_path).broker_reconciled is False
