"""W19 / T19.2 — journal account identity.

The journal keyed trades by ``ticket INTEGER UNIQUE``: a global constraint
across all accounts. Two different broker accounts that happen to reuse a
ticket (or a demo/live pair with colliding counters) collide on the same row,
and ``record_open``'s dedup guard then silently drops the second account's
fill — one account's ledger row is missing, and performance derived from the
journal is wrong without any error.

The identity of a trade is ``(broker_id, account_login, ticket)``. These tests
pin that behavior against an isolated temp database (never the live journal).
"""

from __future__ import annotations

import sqlite3

import pytest

from quant_nanggroe.engine import journal_sync

LEGACY_DDL = """
CREATE TABLE trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket INTEGER UNIQUE,
    strategy TEXT DEFAULT 'unknown',
    symbol TEXT NOT NULL,
    side TEXT DEFAULT 'buy',
    entry REAL DEFAULT 0.0,
    sl REAL,
    tp REAL,
    confidence REAL DEFAULT 0.0,
    open_time INTEGER,
    close_time INTEGER,
    exit_price REAL,
    pnl REAL,
    outcome TEXT DEFAULT 'unresolved',
    comment TEXT DEFAULT '',
    hypothesis TEXT DEFAULT '',
    setup_ctx TEXT DEFAULT '',
    close_reason TEXT DEFAULT '',
    hit_type TEXT DEFAULT '',
    market_ctx TEXT DEFAULT '',
    tf_category TEXT DEFAULT 'intraday',
    magic INTEGER DEFAULT 888888,
    source TEXT DEFAULT 'live',
    quantity REAL
)
"""


def _patch_db(monkeypatch, tmp_path):
    db = tmp_path / "journal_test.db"
    monkeypatch.setattr(journal_sync, "_JOURNAL_DB", db)
    return db


@pytest.fixture()
def legacy_db(tmp_path, monkeypatch):
    """A journal carrying the pre-T19.2 schema, with one legacy row."""
    db = _patch_db(monkeypatch, tmp_path)
    con = sqlite3.connect(str(db))
    con.executescript(LEGACY_DDL)
    con.execute(
        "INSERT INTO trades (ticket, symbol) VALUES (777001, 'XAUUSD')")
    con.commit()
    con.close()
    return db


def test_migrated_schema_accepts_same_ticket_different_accounts(legacy_db):
    """Negative control: same ticket, two accounts — both rows must survive.

    On the legacy schema the second insert raises
    ``sqlite3.IntegrityError: UNIQUE constraint failed``; after migration the
    composite identity makes them distinct trades.
    """
    con = sqlite3.connect(str(legacy_db))
    journal_sync._ensure_schema(str(legacy_db))
    con.execute(
        "INSERT INTO trades (ticket, symbol, account_login) VALUES (?, ?, ?)",
        (777001, "XAUUSD", 111),
    )
    con.execute(
        "INSERT INTO trades (ticket, symbol, account_login) VALUES (?, ?, ?)",
        (777001, "XAUUSD", 222),
    )
    con.commit()
    rows = con.execute(
        "SELECT account_login, COUNT(*) FROM trades WHERE ticket=777001"
        " GROUP BY account_login").fetchall()
    con.close()
    # Three distinct identities share ticket 777001: the fixture's legacy
    # seed row (account_login=0) plus one row per account. Under the legacy
    # UNIQUE(ticket) schema the second and third inserts both raised.
    assert sorted(rows) == [(0, 1), (111, 1), (222, 1)]


def test_composite_identity_rejects_true_duplicates(legacy_db):
    """Same (broker_id, account_login, ticket) twice is one trade, not two."""
    journal_sync._ensure_schema(str(legacy_db))
    assert journal_sync.record_open(
        symbol="XAUUSD", ticket=777001, account_login=111) is True
    # Second insert of the identical identity is deduped by record_open's
    # guard (no exception into the caller), and no second row appears.
    assert journal_sync.record_open(
        symbol="XAUUSD", ticket=777001, account_login=111) is True
    con = sqlite3.connect(str(legacy_db))
    n = con.execute(
        "SELECT COUNT(*) FROM trades WHERE ticket=777001 AND account_login=111"
    ).fetchone()[0]
    con.close()
    assert n == 1


def test_record_open_dedup_is_account_scoped(legacy_db):
    """record_open's guard must not drop account B's fill because account A
    already holds that ticket (the original defect)."""
    journal_sync._ensure_schema(str(legacy_db))
    assert journal_sync.record_open(
        symbol="XAUUSD", ticket=555, account_login=1) is True
    assert journal_sync.record_open(
        symbol="XAUUSD", ticket=555, account_login=2) is True
    con = sqlite3.connect(str(legacy_db))
    n = con.execute("SELECT COUNT(*) FROM trades WHERE ticket=555").fetchone()[0]
    con.close()
    assert n == 2


def test_record_close_does_not_cross_accounts(legacy_db):
    """Closing under account 2 must leave account 1's row untouched."""
    journal_sync._ensure_schema(str(legacy_db))
    journal_sync.record_open(symbol="XAUUSD", ticket=888, account_login=1)
    journal_sync.record_open(symbol="XAUUSD", ticket=888, account_login=2)

    journal_sync.record_close(
        ticket=888, exit_price=2000.0, pnl=-1.5, account_login=2)

    con = sqlite3.connect(str(legacy_db))
    con.row_factory = sqlite3.Row
    rows = {r["account_login"]: r for r in con.execute(
        "SELECT * FROM trades WHERE ticket=888")}
    con.close()
    assert rows[1]["outcome"] in ("open", "unresolved", None, "")
    assert rows[1]["pnl"] is None
    assert rows[2]["outcome"] not in ("open", None, "")
    assert rows[2]["pnl"] == pytest.approx(-1.5)


def test_broker_id_column_present_after_ensure_schema(legacy_db):
    """The composite key's third leg exists with a venue default."""
    journal_sync._ensure_schema(str(legacy_db))
    con = sqlite3.connect(str(legacy_db))
    cols = {r[1] for r in con.execute("PRAGMA table_info(trades)")}
    broker_ids = [r[0] for r in con.execute(
        "SELECT DISTINCT broker_id FROM trades")]
    con.close()
    assert "broker_id" in cols
    assert broker_ids == ["mt5"]


def test_migration_preserves_legacy_rows(legacy_db):
    """The rebuild must not lose or alter the 145-row-style legacy data."""
    con = sqlite3.connect(str(legacy_db))
    before = con.execute("SELECT id, ticket, symbol FROM trades").fetchall()
    con.close()
    journal_sync._ensure_schema(str(legacy_db))
    con = sqlite3.connect(str(legacy_db))
    after = con.execute(
        "SELECT id, ticket, symbol FROM trades WHERE ticket IS NOT NULL"
    ).fetchall()
    con.close()
    assert before == after
