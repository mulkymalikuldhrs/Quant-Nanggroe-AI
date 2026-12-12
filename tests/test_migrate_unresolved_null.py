"""T3.3 migration: fabricated zero-PnL exits become unresolved, real breakevens stay."""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import migrate_unresolved_null as mig  # noqa: E402

DDL = """
CREATE TABLE trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket INTEGER UNIQUE,
    strategy TEXT DEFAULT 'unknown',
    symbol TEXT NOT NULL,
    open_time INTEGER,
    close_time INTEGER,
    exit_price REAL,
    pnl REAL,
    outcome TEXT DEFAULT 'unresolved',
    comment TEXT DEFAULT ''
)
"""


def _make_db(path: Path) -> None:
    conn = sqlite3.connect(path)
    conn.executescript(DDL)
    rows = [
        # (ticket, open, close, exit, pnl, outcome)
        (None, 1795538444926171, 1795538444961626, 1.1, 0.0, "breakeven"),  # fabricated
        (None, 1795559177929443, 1795559177976669, 1.1, 0.0, "breakeven"),  # fabricated
        (10928407299, 1793378389, 1793378812, 1.11528, 0.0, "breakeven"),  # real breakeven
        (10928407300, 1793378389, 1793378900, 1.12, 12.5, "win"),  # measured
        (10928407301, 1793378389, None, None, None, "open"),  # open
        (10928407302, 1793378389, None, None, None, "unresolved"),  # closed-unpriced
    ]
    conn.executemany(
        "INSERT INTO trades (ticket, symbol, open_time, close_time, exit_price, pnl, outcome) "
        "VALUES (?, 'EURUSD', ?, ?, ?, ?, ?)",
        rows,
    )
    conn.commit()
    conn.close()


def test_check_fails_before_apply(tmp_path):
    db = tmp_path / "j.db"
    _make_db(db)
    assert mig.main(["--check", "--db", str(db)]) == 1


def test_apply_refiles_only_fabricated_zeros(tmp_path):
    db = tmp_path / "j.db"
    _make_db(db)
    assert mig.main(["--apply", "--db", str(db)]) == 0
    assert mig.main(["--check", "--db", str(db)]) == 0
    conn = sqlite3.connect(db)
    fabricated = conn.execute(
        "SELECT COUNT(*) FROM trades WHERE pnl IS NULL AND outcome='unresolved' AND ticket IS NULL"
    ).fetchone()[0]
    real_zero = conn.execute(
        "SELECT COUNT(*) FROM trades WHERE ticket=10928407299 AND pnl=0.0 AND outcome='breakeven'"
    ).fetchone()[0]
    measured = conn.execute(
        "SELECT COUNT(*) FROM trades WHERE ticket=10928407300 AND pnl=12.5"
    ).fetchone()[0]
    wouldnote = conn.execute(
        "SELECT COUNT(*) FROM trades WHERE comment LIKE '%T3.3%'"
    ).fetchone()[0]
    conn.close()
    assert fabricated == 2
    assert real_zero == 1, "a genuine breakeven must not be re-filed"
    assert measured == 1
    assert wouldnote == 2


def test_apply_writes_a_backup(tmp_path):
    db = tmp_path / "j.db"
    _make_db(db)
    assert mig.main(["--apply", "--db", str(db)]) == 0
    backups = list(tmp_path.glob("j.db.backup_*"))
    assert len(backups) == 1


def test_missing_journal_refuses(tmp_path):
    assert mig.main(["--check", "--db", str(tmp_path / "absent.db")]) == 2


def test_apply_is_idempotent(tmp_path):
    db = tmp_path / "j.db"
    _make_db(db)
    assert mig.main(["--apply", "--db", str(db)]) == 0
    assert mig.main(["--apply", "--db", str(db)]) == 0
    assert len(list(tmp_path.glob("j.db.backup_*"))) == 1
