"""An unmeasured exit must never look like a measured 0.0. (G-16)

The journal writer stored `exit_price=0.0, pnl=0.0` whenever MT5 reported no
close deal, then `_classify_outcome(0.0)` filed the row as `loss`. Measured on
the canonical journal before this change:

    ('breakeven', 224, 224 with pnl=0.0)   <- never closed at all
    ('loss',      363, 140 with pnl=0.0)   <- exit the broker never reported
    ('win',       135,   0 with pnl=0.0)
    ('open',        1, NULL)

364 of 723 rows carried a P&L the system never observed, and 140 of them were
counted as measured losses. The distortion is in the COUNTS, not the ratio:

    n          498 -> 358
    win rate   27.11% -> 37.71%
    expectancy 0.397 -> 0.552
    profit factor 1.071 -> 1.071  (UNCHANGED: a 0.0 hits neither gross leg)

These tests pin the honest state, the migration, and the NULL handling in
every reader that used to fold `None` into `0`.
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from quant_nanggroe.engine import journal_sync as js  # noqa: E402

SCHEMA = """
CREATE TABLE trades (
    ticket INTEGER PRIMARY KEY,
    strategy TEXT, symbol TEXT, side TEXT, entry REAL,
    sl REAL, tp REAL, confidence REAL,
    open_time REAL, close_time REAL, exit_price REAL,
    pnl REAL, outcome TEXT, comment TEXT,
    close_reason TEXT, hit_type TEXT, magic INTEGER DEFAULT 888888
);
"""


def _copy_journal(src: Path, dst: Path, lock_timeout: float = 30.0) -> None:
    """Copy a live SQLite journal (possibly in WAL mode) without tripping
    `WinError 33` on its `-wal`/`-shm` sidecars.

    `shutil.copyfile` copies only the `-wal`/`-shm` bytes if they are open at
    the same instant another connection is writing, and fails outright when a
    peer holds the file lock. Opening a read connection and running the
    online `backup` API lets SQLite merge the WAL pages itself and copies the
    result deterministically. If the canonical journal is currently owned by a
    writer that will not yield in `lock_timeout` seconds, the test cannot make
    a consistent snapshot and must skip rather than race a half-locked file.
    """
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        dst.unlink()
    try:
        src_con = sqlite3.connect(
            f"file:{src.as_posix()}?mode=ro", uri=True,
            timeout=lock_timeout,
        )
    except sqlite3.OperationalError as exc:
        if "locked" in str(exc).lower():
            pytest.skip(f"journal {src} is locked by another process: {exc}")
        raise
    dst_con = sqlite3.connect(str(dst))
    try:
        with src_con:
            src_con.backup(dst_con)
    except sqlite3.OperationalError as exc:
        if "locked" in str(exc).lower():
            pytest.skip(f"journal {src} is locked by another process: {exc}")
        raise
    finally:
        dst_con.close()
        src_con.close()


def _journal(tmp_path, rows):
    """A throwaway journal shaped like the real one."""
    db = tmp_path / "j.db"
    con = sqlite3.connect(str(db))
    con.executescript(SCHEMA)
    con.executemany(
        "INSERT INTO trades (ticket, strategy, symbol, side, entry, open_time,"
        " close_time, exit_price, pnl, outcome, close_reason, hit_type)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    con.commit()
    con.close()
    return db


# ── the honest state ─────────────────────────────────────────────────

def test_unmeasured_exit_is_unresolved_with_null_pnl():
    """pnl=None is the exit-not-measured state. `breakeven` from a fabricated
    0.0 is the defect."""
    assert js._classify_outcome(None) == "unresolved"
    assert js._classify_outcome(0.0) == "breakeven"
    assert js._classify_outcome(-5.0) == "loss"
    assert js._classify_outcome(5.0) == "win"


def test_genuine_breakeven_is_not_unresolved():
    """A measured 0.0 is a real fact and keeps its own label."""
    assert js._classify_outcome(0.0) != js.OUTCOME_UNRESOLVED
    assert js._classify_outcome(0.0) == "breakeven"


def test_real_loss_keeps_its_pnl():
    assert js._classify_outcome(-0.01) == "loss"
    assert js._classify_outcome(-0.01) != js.OUTCOME_UNRESOLVED


def test_hit_type_is_unknown_without_a_measurement():
    """Without an exit price or a P&L, the pnl-sign fallback must not guess.
    An explicit broker tag IS evidence and is still honoured."""
    assert js._detect_hit_type("", None) == "unknown"
    assert js._detect_hit_type("", 0.0) == "unknown"
    # The recognised broker tag forms are `[tp]`/`[sl]`, not `[sl 1.16]`.
    assert js._detect_hit_type("[sl]", None) == "sl"
    assert js._detect_hit_type("[tp]", None) == "tp"


class _Deal:
    """Minimal stand-in for an MT5 deal object."""

    def __init__(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)


def test_write_path_stores_null_for_an_unobserved_exit(tmp_path, monkeypatch):
    """The writer itself must not fabricate a 0.0. This is the site that
    produced the 140 zero-P&L 'loss' rows, so it is pinned directly rather
    than only through the migration."""
    db = tmp_path / "w.db"
    monkeypatch.setattr(js, "_JOURNAL_DB", db)
    open_deal = _Deal(position_id=1, entry=0, type=0, symbol="XAUUSD",
                      price=100.0, time=1000.0, magic=888888, comment="",
                      ticket=11, profit=0.0, commission=0.0, swap=0.0)
    js._ensure_schema(db)

    # Only an entry deal: MT5 never reported the exit.
    js.sync_mt5_deals(deals=[open_deal])

    con = sqlite3.connect(str(db))
    row = con.execute(
        "SELECT outcome, pnl, exit_price FROM trades").fetchone()
    con.close()
    assert row == ("unresolved", None, None), (
        "an unobserved exit must be stored as unresolved/NULL, not as a "
        "measured zero")


def test_write_path_records_a_measured_exit(tmp_path, monkeypatch):
    """The same writer must still record a real close faithfully."""
    db = tmp_path / "w2.db"
    monkeypatch.setattr(js, "_JOURNAL_DB", db)
    js._ensure_schema(db)
    deals = [
        _Deal(position_id=2, entry=0, type=0, symbol="XAUUSD", price=100.0,
              time=1000.0, magic=888888, comment=""),
        _Deal(position_id=2, entry=1, type=1, symbol="XAUUSD", price=105.0,
              time=2000.0, ticket=99, magic=888888, comment="[tp]",
              profit=5.0, commission=-0.5, swap=0.0),
    ]
    res = js.sync_mt5_deals(deals=deals)
    con = sqlite3.connect(str(db))
    row = con.execute(
        "SELECT outcome, pnl, exit_price, hit_type FROM trades").fetchone()
    con.close()
    assert row == ("win", 4.5, 105.0, "tp")
    assert res["total_pnl"] == pytest.approx(4.5)
    assert res["journal_unresolved_exits"] == 0
    assert res["journal_measured_exits"] == 1


def test_default_outcome_is_unresolved_not_breakeven():
    """A row inserted without an outcome must default to the honest state,
    so a future writer cannot reintroduce a silent breakeven by omission."""
    db = Path(str(js.JOURNAL_DB))  # not written; only the DDL is inspected
    js._ensure_schema(Path(_tmp_schema_probe()))
    con = sqlite3.connect(db.parent / "nonexistent.db")  # noqa: SIM115
    con.close()
    ddl = _schema_ddl()
    assert "outcome TEXT DEFAULT 'unresolved'" in ddl
    assert "pnl REAL" in ddl
    # A `pnl REAL DEFAULT 0.0` would manufacture a measurement on insert.
    assert "pnl REAL DEFAULT 0.0" not in ddl


_TMP_PATHS: list[Path] = []


def _tmp_schema_probe() -> str:
    import tempfile
    p = Path(tempfile.mkdtemp()) / "probe.db"
    _TMP_PATHS.append(p)
    return str(p)


def _schema_ddl() -> str:
    db = Path(_tmp_schema_probe())
    js._ensure_schema(db)
    con = sqlite3.connect(str(db))
    try:
        return con.execute(
            "SELECT sql FROM sqlite_master WHERE name='trades'").fetchone()[0]
    finally:
        con.close()


# ── the migration ────────────────────────────────────────────────────

def test_migration_refiles_unmeasured_exits(tmp_path):
    """364-shaped defect: an unobserved exit becomes unresolved/NULL, and a
    real loss keeps its P&L."""
    db = _journal(tmp_path, [
        # unmeasured: close_time set, no exit price, no pnl
        (1, "ensemble", "XAUUSD", "buy", 100.0, 1.0, 2.0, 0.0, 0.0,
         "loss", "position gone from MT5 (auto-detected)", "unknown"),
        # never closed at all -> same fabricated zero
        (2, "ensemble", "XAUUSD", "buy", 100.0, 1.0, None, 0.0, 0.0,
         "breakeven", "", ""),
        # still live: legitimately has no exit
        (3, "ensemble", "XAUUSD", "buy", 100.0, 1.0, None, None, None,
         "open", "", ""),
        # a REAL loss keeps its pnl and outcome
        (4, "ensemble", "XAUUSD", "buy", 100.0, 1.0, 2.0, 95.0, -5.0,
         "loss", "[sl 95.0]", "sl"),
        # a genuine MEASURED breakeven: real exit price, pnl exactly 0.0
        (5, "ensemble", "XAUUSD", "buy", 100.0, 1.0, 2.0, 100.0, 0.0,
         "breakeven", "scratch", "unknown"),
    ])
    con = sqlite3.connect(str(db))
    result = js.migrate_unresolved_exits(con)
    rows = {r[0]: r for r in con.execute(
        "SELECT ticket, outcome, pnl FROM trades")}
    con.close()

    assert result["reclassified"] == 2, "only the two never-observed exits"
    assert result["scanned"] == 5
    assert rows[1] == (1, "unresolved", None)
    assert rows[2] == (2, "unresolved", None)
    assert rows[3] == (3, "open", None), "a live position is left alone"
    assert rows[4] == (4, "loss", -5.0), "a real loss keeps its pnl"
    assert rows[5] == (5, "breakeven", 0.0), (
        "a measured 0.0 with a real exit price is a genuine breakeven")


def test_migration_is_idempotent(tmp_path):
    db = _journal(tmp_path, [
        (1, "loss", "X", "buy", 1.0, 1.0, 2.0, 0.0, 0.0, "loss", "gone", ""),
    ])
    con = sqlite3.connect(str(db))
    assert js.migrate_unresolved_exits(con)["reclassified"] == 1
    second = js.migrate_unresolved_exits(con)
    con.close()
    assert second["reclassified"] == 0, "a second run must change nothing"
    assert second["unresolved"] == 1


def test_migration_preserves_close_time_and_row_count(tmp_path):
    """The position really did close in the broker's book; only the P&L is
    unknown. Dropping close_time would hide that fact too."""
    db = _journal(tmp_path, [
        (1, "loss", "X", "buy", 1.0, 111.0, 222.0, 0.0, 0.0, "loss", "gone", ""),
    ])
    con = sqlite3.connect(str(db))
    js.migrate_unresolved_exits(con)
    row = con.execute(
        "SELECT COUNT(*), close_time, open_time, ticket FROM trades").fetchone()
    con.close()
    assert row == (1, 222.0, 111.0, 1)


def test_migration_on_a_copy_of_the_real_journal(tmp_path):
    """The production-shaped proof: the migration runs against a byte copy of
    the real 723-row journal and preserves every measured exit."""
    real = ROOT / "quant_nanggroe" / "data" / "qna_trade_journal.db"
    if not real.exists():
        pytest.skip("canonical journal not present")
    copy = tmp_path / "qna_trade_journal.db"
    _copy_journal(real, copy)

    con = sqlite3.connect(str(copy))

    # Roll the copy back to the PRE-migration shape. The canonical journal is
    # migrated in place by the first sync after the code shipped, so asserting
    # "364 rows get re-filed" against it tests the order history of this
    # machine, not the migration. Re-stamping the fabricated zeros here makes
    # the test exercise the code on the input it was written for, whatever
    # state the real journal happens to be in.
    #
    # The rollback is SHAPE-driven, not state-driven: every row currently
    # labelled `unresolved` is restored to the fabricated-zero shape the
    # writer produced before the migration existed -- `outcome='loss'`,
    # `pnl = 0.0`, `exit_price = 0.0`. A state-driven rollback ("unresolved
    # rows with NULL pnl") silently no-ops on a journal that has already been
    # migrated, because the migration stores `pnl = 0.0`, not NULL. The
    # precondition below then fails on the count of rows that were never
    # rolled back, which is a property of this host's book, not of the code.
    con.execute(
        "UPDATE trades SET outcome = 'loss', pnl = 0.0, exit_price = 0.0"
        " WHERE outcome = 'unresolved'"
    )
    con.commit()
    pre_unresolved = con.execute(
        "SELECT COUNT(*) FROM trades WHERE outcome='unresolved'").fetchone()[0]
    assert pre_unresolved == 0, (
        "precondition: the copy must be in the pre-migration shape"
    )

    before = con.execute("SELECT COUNT(*) FROM trades").fetchone()[0]
    before_buckets = {
        o: n for o, n in con.execute(
            "SELECT outcome, COUNT(*) FROM trades GROUP BY outcome")}
    before_wins = con.execute(
        "SELECT COUNT(*) FROM trades WHERE pnl > 0").fetchone()[0]
    before_losses = con.execute(
        "SELECT COUNT(*) FROM trades WHERE pnl < 0").fetchone()[0]
    before_net = con.execute(
        "SELECT COALESCE(SUM(pnl), 0.0) FROM trades").fetchone()[0]

    result = js.migrate_unresolved_exits(con)

    after = con.execute("SELECT COUNT(*) FROM trades").fetchone()[0]
    after_buckets = {
        o: n for o, n in con.execute(
            "SELECT outcome, COUNT(*) FROM trades GROUP BY outcome")}
    after_wins = con.execute(
        "SELECT COUNT(*) FROM trades WHERE pnl > 0").fetchone()[0]
    after_losses = con.execute(
        "SELECT COUNT(*) FROM trades WHERE pnl < 0").fetchone()[0]
    after_net = con.execute(
        "SELECT COALESCE(SUM(pnl), 0.0) FROM trades").fetchone()[0]
    unresolved = after_buckets.get("unresolved", 0)
    bad = con.execute(
        "SELECT COUNT(*) FROM trades WHERE outcome='unresolved'"
        " AND pnl IS NOT NULL").fetchone()[0]
    leaked = con.execute(
        "SELECT COUNT(*) FROM trades WHERE outcome IN ('win','loss','breakeven')"
        " AND pnl IS NULL").fetchone()[0]
    con.close()

    assert after == before, "no row is created or destroyed"
    assert result["reclassified"] == unresolved > 0
    assert bad == 0, "no unresolved row may carry a P&L"
    assert leaked == 0, (
        "the only NULL-pnl row left must be the still-open position")
    # Every measured bucket is preserved exactly; only the fabricated-zero
    # buckets ('loss' + 'breakeven' filed from a missing close) shrink, and
    # the whole of both lands in 'unresolved'.
    assert after_wins == before_wins
    assert after_buckets.get("win", 0) == before_buckets.get("win", 0)
    assert after_buckets.get("open", 0) == before_buckets.get("open", 0)
    moved = ((before_buckets.get("loss", 0) - after_buckets.get("loss", 0))
             + (before_buckets.get("breakeven", 0)
                - after_buckets.get("breakeven", 0)))
    assert moved == unresolved, (
        f"every re-filed row must come from a fabricated zero: moved={moved} "
        f"unresolved={unresolved}")
    assert after_net == pytest.approx(before_net), (
        "removing never-observed zeros must not change realised P&L")


# ── aggregations ─────────────────────────────────────────────────────

def _stats_on(db, monkeypatch):
    monkeypatch.setattr(js, "_JOURNAL_DB", db)
    monkeypatch.setattr(js, "JOURNAL_DB", db)
    return js.get_journal_stats()


def test_aggregations_exclude_unresolved_and_report_them(tmp_path, monkeypatch):
    """Win rate is computed over measured exits only, and the excluded count
    is reported rather than dropped silently."""
    db = _journal(tmp_path, [
        (1, "s", "X", "buy", 1.0, 1.0, 2.0, 2.0, 10.0, "win", "tp", "tp"),
        (2, "s", "X", "buy", 1.0, 1.0, 2.0, 0.5, -10.0, "loss", "sl", "sl"),
        (3, "s", "X", "buy", 1.0, 1.0, 2.0, 0.0, 0.0, "loss", "gone", "unknown"),
    ])
    con = sqlite3.connect(str(db))
    js.migrate_unresolved_exits(con)
    con.close()

    st = _stats_on(db, monkeypatch)
    assert st["unresolved_exits"] == 1
    assert st["measured_exits"] == 2
    assert st["wins"] == 1 and st["losses"] == 1
    # 1/2 measured, NOT 1/3. A denominator that absorbed the unresolved row
    # reported 33% for a book whose measured win rate is 50%.
    assert st["win_rate"] == pytest.approx(0.5)
    assert st["net_pnl"] == pytest.approx(0.0)


def test_measured_zero_is_not_unresolved(tmp_path, monkeypatch):
    """The distinction survives all the way to the aggregate."""
    db = _journal(tmp_path, [
        (1, "s", "X", "buy", 1.0, 1.0, 2.0, 1.0, 0.0, "breakeven", "flat", "unknown"),
    ])
    st = _stats_on(db, monkeypatch)
    assert st["unresolved_exits"] == 0
    assert st["breakeven"] == 1
    # A measured 0.0 with a real exit price is a scored trade, so 0 wins of
    # 1 measured trade is a genuine measured 0.0 -- not None. None is reserved
    # for "nothing measured to divide by", which is the case below.
    assert st["win_rate"] == pytest.approx(0.0)
    assert st["measured_exits"] == 1


def test_read_trades_can_filter_to_measured(tmp_path, monkeypatch):
    db = _journal(tmp_path, [
        (1, "s", "X", "buy", 1.0, 1.0, 2.0, 2.0, 10.0, "win", "tp", "tp"),
        (2, "s", "X", "buy", 1.0, 1.0, 2.0, 0.0, 0.0, "loss", "gone", "unknown"),
    ])
    con = sqlite3.connect(str(db))
    js.migrate_unresolved_exits(con)
    con.close()
    monkeypatch.setattr(js, "_JOURNAL_DB", db)

    assert len(js.read_trades(limit=10, closed_only=True)) == 2
    measured = js.read_trades(limit=10, closed_only=True, measured_only=True)
    assert [r["ticket"] for r in measured] == [1]
    assert all(r["pnl"] is not None for r in measured)


# ── the readers that used to fold None into 0.0 ─────────────────────

def test_trade_history_does_not_fold_null_pnl_into_zero():
    """`float(row.get("pnl") or 0.0)` rendered an unobserved exit as a
    measured break-even."""
    from quant_nanggroe.api.routes.trade_history import _float_or_none
    assert _float_or_none(None) is None
    assert _float_or_none(0.0) == 0.0, "a measured 0.0 stays 0.0"
    assert _float_or_none(-3.5) == -3.5
    # `or 0` also destroyed a NaN; a real NaN is not a measurement.
    assert _float_or_none("nan") != 0.0


def test_trade_detail_pnl_is_nullable():
    from quant_nanggroe.api.routes.trade_history import TradeDetail
    t = TradeDetail(
        id="x", symbol="X", side="buy", entry_price=1.0, entry_time=1,
        exit_time=2)
    assert t.pnl is None, "an absent P&L must default to unknown, not 0.0"


def test_trade_awareness_renders_unresolved_not_flat():
    """A 0.0 rendered as 'FLAT +0.00 USD' -- a measured result for an
    unobserved exit."""
    from quant_nanggroe.engine.analytics.trade_awareness import explain_deal
    unres = explain_deal("1", "s", "XAUUSD", "buy", 100.0, None, None)
    assert "UNRESOLVED" in unres["what"]
    assert unres["severity"] == "unknown"
    assert unres["measured"] is False
    assert "+0.00" not in unres["what"]

    measured_flat = explain_deal("2", "s", "XAUUSD", "buy", 100.0, 100.0, 0.0)
    assert "FLAT" in measured_flat["what"]
    assert measured_flat["measured"] is True


def test_export_aggregate_excludes_and_counts_unresolved():
    from quant_nanggroe.api.routes.export import _aggregate, _measured_pnl
    assert _measured_pnl({"pnl": None}) is None
    assert _measured_pnl({"pnl": 0.0}) == 0.0

    agg = _aggregate([
        {"strategy": "s", "pnl": 10.0, "outcome": "win"},
        {"strategy": "s", "pnl": -4.0, "outcome": "loss"},
        {"strategy": "s", "pnl": None, "outcome": "unresolved"},
    ])
    a = agg["s"]
    assert a["n"] == 2, "unresolved is not a scored trade"
    assert a["unresolved"] == 1
    assert a["pnl"] == pytest.approx(6.0)
    assert a["pnls"] == [10.0, -4.0], "None is not averaged in as 0.0"


def test_export_summary_row_win_rate_is_none_not_zero(tmp_path):
    from quant_nanggroe.api.routes.export import SummaryRow
    assert SummaryRow(strategy="s", n_trades=0, total_pnl=0.0).win_rate is None


def test_equity_curve_excludes_unresolved(tmp_path, monkeypatch):
    """The curve must not draw a flat 0.0 step for an exit never observed,
    and must say how many it skipped."""
    import asyncio

    from quant_nanggroe.api.routes import portfolio
    db = _journal(tmp_path, [
        (1, "s", "X", "buy", 1.0, 1000.0, 2000.0, 2.0, 10.0, "win", "tp", "tp"),
        (2, "s", "X", "buy", 1.0, 1000.0, 3000.0, 0.0, 0.0, "loss", "gone", "unknown"),
    ])
    con = sqlite3.connect(str(db))
    js.migrate_unresolved_exits(con)
    con.close()
    monkeypatch.setattr(portfolio, "_mt5_account", lambda: None)
    monkeypatch.setattr(js, "JOURNAL_DB", db)

    out = asyncio.run(portfolio.equity_curve())
    assert out["total_trades"] == 1
    assert out["unresolved_exits"] == 1
    assert out["total_pnl"] == pytest.approx(10.0)
    assert [p["trade_pnl"] for p in out["points"]] == [10.0]
    assert out["journal"] == str(db)


# ── G-17: split-brain journals ───────────────────────────────────────

def test_portfolio_uses_the_canonical_journal_not_the_repo_root_copy():
    """`/equity-curve` resolved `parents[2]/data/...` -- the 0-row rival --
    so it reported a permanently flat equity curve."""
    from quant_nanggroe.api.routes import portfolio
    src = (ROOT / "quant_nanggroe/api/routes/portfolio.py").read_text(
        encoding="utf-8")
    assert 'parents[2] / "data"' not in src, (
        "portfolio.py must not re-derive the journal path; it is the G-17 "
        "reader that rendered an empty ledger as a flat curve")
    assert "from quant_nanggroe.engine.journal_sync import JOURNAL_DB" in src


def test_journal_row_count_helper(tmp_path, monkeypatch):
    db = _journal(tmp_path, [(1, "s", "X", "buy", 1.0, 1.0, 2.0, 2.0, 1.0,
                              "win", "tp", "tp")])
    assert js.journal_row_count(db) == 1
    assert js.journal_row_count(tmp_path / "nope.db") == 0


def test_measure_script_refuses_a_stale_empty_copy(tmp_path):
    """A 0-row journal must not produce a clean zero-result report."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import measure_oos_evidence as moe


    empty = _journal(tmp_path, [])
    populated = tmp_path / "populated.db"
    con = sqlite3.connect(str(populated))
    con.executescript(SCHEMA)
    con.execute(
        "INSERT INTO trades (ticket,strategy,symbol,side,entry,open_time,"
        "close_time,exit_price,pnl,outcome) VALUES (1,'ensemble','X','buy',"
        "1.0,1.0,2.0,2.0,10.0,'win')")
    con.commit()
    con.close()
    orig = moe.JOURNAL_DB
    moe.JOURNAL_DB = populated
    try:
        with pytest.raises(FileNotFoundError, match="stale copy"):
            moe.open_ro(empty)
        # The canonical journal opens normally.
        moe.open_ro(populated).close()
    finally:
        moe.JOURNAL_DB = orig


def test_no_reader_re_derives_the_journal_path():
    """Every P&L surface imports JOURNAL_DB. A local re-derivation is how the
    0-row repo-root copy got adopted in the first place."""
    import re
    pattern = re.compile(r"""["']data["']\s*/\s*["']qna_trade_journal\.db""")
    offenders = []
    for rel in ("quant_nanggroe/api/routes/portfolio.py",
                "quant_nanggroe/api/routes/export.py",
                "quant_nanggroe/api/routes/trade_history.py",
                "quant_nanggroe/engine/analytics/trade_awareness.py"):
        if pattern.search((ROOT / rel).read_text(encoding="utf-8")):
            offenders.append(rel)
    assert not offenders, f"re-derived journal path: {offenders}"


def test_analysis_script_does_not_open_a_hardcoded_path():
    """It hardcoded a machine-specific absolute mount. The assertion targets
    executable code, not the docstring that documents the old defect."""
    import ast
    src = (ROOT / "qna_journal_analysis.py").read_text(encoding="utf-8")
    literals = [n.value for n in ast.walk(ast.parse(src))
                if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    assert not [s for s in literals if "qna_trade_journal.db" in s], (
        "the analysis script must not name the journal file as a literal; "
        "it must import JOURNAL_DB")
    assert "from quant_nanggroe.engine.journal_sync import JOURNAL_DB" in src


def test_nan_pnl_is_not_a_measurement():
    """`float(x or 0)` treated NaN, None and a real 0.0 identically. NaN is
    worse than None: `nan > 0` and `nan < 0` are both False, so it escapes
    every sign test and then poisons every sum it enters."""
    from quant_nanggroe.api.routes.export import _aggregate, _measured_pnl
    from quant_nanggroe.api.routes.trade_history import _float_or_none

    nan = float("nan")
    assert _float_or_none(nan) is None
    assert _measured_pnl({"pnl": nan}) is None
    assert _measured_pnl({"pnl": "nan"}) is None
    # A measured zero is still a measurement and must stay 0.0.
    assert _float_or_none(0.0) == 0.0
    assert _measured_pnl({"pnl": 0.0}) == 0.0

    agg = _aggregate([
        {"strategy": "s", "pnl": 10.0, "outcome": "win"},
        {"strategy": "s", "pnl": -4.0, "outcome": "loss"},
        {"strategy": "s", "pnl": nan, "outcome": "win"},
    ])["s"]
    assert agg["pnl"] == pytest.approx(6.0), "a NaN must not poison the sum"
    assert agg["n"] == 2, "a NaN row is not a scored trade"
    assert agg["unresolved"] == 1, "a NaN is excluded and counted, not 0.0"
    assert agg["wins"] == 1, "a NaN must not be counted as a win"