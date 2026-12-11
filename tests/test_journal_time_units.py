"""Journal timestamps are epoch seconds, never microseconds.

`sync_mt5_deals` writes broker seconds and `open_time_in_utc` parses seconds.
`record_open`/`record_close` wrote microseconds (x1e6), so 136 live rows landed
1000 years in the future and every seconds-based consumer read 1970 or raised.
"""

from __future__ import annotations

import sqlite3
import time

import pytest

from quant_nanggroe.engine import journal_sync


@pytest.fixture()
def journal_db(tmp_path, monkeypatch):
    db = tmp_path / "journal.db"
    monkeypatch.setattr(journal_sync, "_JOURNAL_DB", db)
    journal_sync._ensure_schema(str(db))
    return db


def _row(db, ticket):
    con = sqlite3.connect(str(db))
    con.row_factory = sqlite3.Row
    try:
        return con.execute(
            "SELECT ticket, open_time, close_time FROM trades WHERE ticket = ?",
            (ticket,),
        ).fetchone()
    finally:
        con.close()


def test_record_open_writes_epoch_seconds(journal_db):
    before = int(time.time())
    assert journal_sync.record_open(
        symbol="EURUSD", ticket=424242, entry=1.1, account_login=1,
    )
    row = _row(journal_db, 424242)
    assert row is not None
    # Old behavior: int(time.time() * 1_000_000) ~= 1.8e15.
    assert before - 5 <= row["open_time"] <= before + 60


def test_record_close_writes_epoch_seconds(journal_db):
    assert journal_sync.record_open(
        symbol="EURUSD", ticket=434343, entry=1.1, account_login=1,
    )
    before = int(time.time())
    assert journal_sync.record_close(
        ticket=434343, exit_price=1.2, pnl=10.0, account_login=1,
    )
    row = _row(journal_db, 434343)
    assert before - 5 <= row["close_time"] <= before + 60
