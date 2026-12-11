"""The journal-stats denominator must come from EVIDENCE, not a label.

`get_journal_stats()` feeds `/health`, which is the operator's first look at the
book. It computed:

    unresolved = COUNT(outcome = 'unresolved')
    measured   = total - unresolved
    win_rate   = wins / measured

`outcome` is a MIGRATION, not an invariant. `migrate_unresolved_exits` sets it,
that runs inside `_ensure_schema`, and `_ensure_schema` runs only inside
`sync_mt5_deals`. A journal not synced since that code shipped still carries the
old labels -- and the canonical journal does: it reads `breakeven 224 /
loss 140` where the migration would reclassify 364 rows.

So on the real journal:

    unresolved = 365, measured = 878, wins = 348
    -> /health reported win_rate 0.1867 for a book that wins 0.3964

This is the SAME defect the `unresolved` label was introduced to fix, present in
a second consumer. The fix derives the denominator from the evidence predicate,
and must NOT be "run the migration on the live journal" -- that would make the
number right by mutating the evidence.
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

from quant_nanggroe.engine import journal_sync as js

SCHEMA = """
CREATE TABLE trades (
    ticket INTEGER PRIMARY KEY, strategy TEXT, symbol TEXT, side TEXT,
    entry REAL, sl REAL, tp REAL, confidence REAL,
    open_time REAL, close_time REAL, exit_price REAL, pnl REAL,
    outcome TEXT DEFAULT 'unresolved', comment TEXT,
    close_reason TEXT, hit_type TEXT, magic INTEGER
)
"""


def _journal(tmp_path, rows):
    """rows: (ticket, pnl, exit_price, outcome, close_time)"""
    db = tmp_path / "s.db"
    con = sqlite3.connect(str(db))
    con.executescript(SCHEMA)
    for t, pnl, exit_price, outcome, close_time in rows:
        con.execute(
            "INSERT INTO trades (ticket, strategy, symbol, side, entry, open_time,"
            " close_time, exit_price, pnl, outcome) VALUES"
            " (?, 'ensemble', 'X', 'buy', 1.0, 100.0, ?, ?, ?, ?)",
            (t, close_time, exit_price, pnl, outcome),
        )
    con.commit()
    con.close()
    return db


def _stats(db, monkeypatch):
    monkeypatch.setattr(js, "_JOURNAL_DB", db)
    return js.get_journal_stats()


# ── the defect: stale labels must not widen the denominator ───────────────

def test_stale_outcome_labels_do_not_widen_the_denominator(tmp_path, monkeypatch):
    """The exact shape of the canonical journal: unmeasured exits still filed
    under their OLD labels, because the migration never ran."""
    db = _journal(tmp_path, [
        (1, 10.0, 1.1, "win", 200.0),
        (2, -5.0, 0.9, "loss", 200.0),
        (3, 0.0, 0.0, "breakeven", None),   # unmeasured, old label
        (4, 0.0, 0.0, "loss", 200.0),       # unmeasured, old label
    ])
    st = _stats(db, monkeypatch)
    assert st["total_trades"] == 4
    assert st["unresolved_exits"] == 2, (
        "the two rows with no pnl and no exit price are unmeasured regardless "
        "of what their outcome label still says"
    )
    assert st["measured_exits"] == 2
    assert st["win_rate"] == pytest.approx(0.5), (
        f"1 win of 2 MEASURED trades is 0.5; got {st['win_rate']}. A label-"
        f"derived denominator reports {st['wins']}/{st['measured_exits']} "
        f"here and understates the book."
    )


def test_denominator_ignores_the_outcome_label_entirely(tmp_path, monkeypatch):
    """Same rows, opposite labels. The statistics must not move -- if they do,
    the denominator is still reading `outcome`."""
    labelled = _stats(_journal(tmp_path, [
        (1, 10.0, 1.1, "win", 200.0),
        (2, -5.0, 0.9, "loss", 200.0),
        (3, 0.0, 0.0, "breakeven", None),
    ]), monkeypatch)
    # A second fixture needs its own directory; sqlite3 will not create one.
    (tmp_path / "b").mkdir()
    relabelled = _stats(_journal(tmp_path / "b", [
        (1, 10.0, 1.1, "win", 200.0),
        (2, -5.0, 0.9, "loss", 200.0),
        (3, 0.0, 0.0, "unresolved", None),
    ]), monkeypatch)
    for key in ("measured_exits", "unresolved_exits", "wins", "win_rate"):
        assert labelled[key] == relabelled[key], (
            f"`{key}` moved when only an outcome LABEL changed: "
            f"{labelled[key]} -> {relabelled[key]}. The denominator must be "
            f"derived from the evidence, not the label."
        )


# ── the drift must be visible, not hidden ────────────────────────────────

def test_unmigrated_label_drift_is_reported(tmp_path, monkeypatch):
    """When the labels disagree with the evidence, the drift is reported --
    otherwise a reader cannot tell which number to trust."""
    db = _journal(tmp_path, [
        (1, 10.0, 1.1, "win", 200.0),
        (2, 0.0, 0.0, "breakeven", None),
    ])
    st = _stats(db, monkeypatch)
    assert st["outcome_labels_unmigrated"] == 1, (
        "1 row is unmeasured by evidence but its label does not say unresolved; "
        "that drift must be reported, not silently absorbed"
    )


def test_drift_is_zero_once_labels_agree(tmp_path, monkeypatch):
    db = _journal(tmp_path, [
        (1, 10.0, 1.1, "win", 200.0),
        (2, 0.0, 0.0, "unresolved", None),
    ])
    st = _stats(db, monkeypatch)
    assert st["outcome_labels_unmigrated"] == 0, (
        "a migrated journal reports no drift; a non-zero value here means the "
        "drift counter is not comparing the right things"
    )


# ── a real exit price is the discriminator ───────────────────────────────

def test_measured_zero_pnl_with_a_real_exit_price_is_still_measured(tmp_path, monkeypatch):
    """`pnl = 0.0` alone is not evidence of an unobserved exit. A row with a
    real exit price is a scored breakeven and stays in the denominator."""
    db = _journal(tmp_path, [
        (1, 10.0, 1.1, "win", 200.0),
        (2, 0.0, 1.05, "breakeven", 200.0),   # real price -> a scored trade
    ])
    st = _stats(db, monkeypatch)
    assert st["unresolved_exits"] == 0, (
        "a measured 0.0 with a real exit price must NOT be counted unmeasured"
    )
    assert st["measured_exits"] == 2
    assert st["win_rate"] == pytest.approx(0.5)


def test_null_pnl_and_null_exit_price_is_unmeasured(tmp_path, monkeypatch):
    db = _journal(tmp_path, [
        (1, 10.0, 1.1, "win", 200.0),
        (2, None, None, "open", None),
    ])
    st = _stats(db, monkeypatch)
    assert st["unresolved_exits"] == 1
    assert st["measured_exits"] == 1
    assert st["win_rate"] == pytest.approx(1.0)


# ── against the canonical journal, read-only ─────────────────────────────

@pytest.fixture(scope="module")
def canonical():
    from quant_nanggroe.engine.journal_sync import JOURNAL_DB
    return JOURNAL_DB


def test_canonical_journal_reports_the_true_win_rate(canonical, monkeypatch):
    """The whole point: /health must stop under-reporting the book.

    This reads the canonical journal and derives the expectation from the rows
    that are actually in it, so it survives a legitimate change in book size
    (synthetic rows quarantined, live rows added) while still failing when the
    denominator absorbs exits the broker never reported.

    The expected denominator is computed here from the evidence predicate
    independently of ``get_journal_stats`` — an open/unpriced row must never be
    scored, so a code path that counts it would raise ``measured_exits`` above
    this value and fail.
    """
    if not canonical.exists():
        pytest.skip(f"canonical journal absent: {canonical}")
    con = sqlite3.connect(str(canonical))
    try:
        rows = con.execute(
            "SELECT pnl, exit_price, outcome FROM trades").fetchall()
    finally:
        con.close()
    if not rows:
        pytest.skip(
            "canonical journal has no trade rows; nothing to measure")

    unmeasured = sum(
        1 for pnl, exit_price, _ in rows
        if (pnl is None or pnl == 0.0)
        and (exit_price is None or exit_price == 0.0)
    )
    measured = len(rows) - unmeasured
    wins = sum(1 for pnl, _, _ in rows if pnl is not None and pnl > 0)

    st = _stats(canonical, monkeypatch)

    assert st["exists"] is True
    assert st["total_trades"] == len(rows), (
        f"stats count {st['total_trades']} rows, journal has {len(rows)}")
    assert st["unresolved_exits"] == unmeasured, (
        f"expected {unmeasured} unmeasured exits, got "
        f"{st['unresolved_exits']} — the denominator is not evidence-derived")
    assert st["measured_exits"] == measured, (
        f"expected {measured} measured exits, got {st['measured_exits']}"
    )
    assert st["wins"] == wins, (
        f"expected {wins} winning rows, got {st['wins']}")
    # The invariant: measured and unmeasured partition the book. A denominator
    # that absorbed open/unpriced rows would break one of the equalities above.
    assert st["measured_exits"] + st["unresolved_exits"] == st["total_trades"]

    if measured:
        assert st["win_rate"] == pytest.approx(wins / measured, abs=1e-4), (
            f"/health reported {st['win_rate']}; {wins} wins over {measured} "
            f"measured exits is {wins / measured:.4f}. A denominator absorbing "
            f"unmeasured exits understates it."
        )
    else:
        assert st["win_rate"] is None, (
            "a journal with nothing measured must not report a win rate")


def test_canonical_journal_exposes_its_unmigrated_labels(canonical, monkeypatch):
    """The canonical journal's `outcome` labels carry the migration state honestly.

    `outcome_labels_unmigrated` measures rows that are unmeasured (no P&L) but
    still filed under a stale outcome label like `breakeven`/`loss` rather than
    the `unresolved` sentinel. The migration `migrate_unresolved_exits` has
    since re-filed all 348 of them to `unresolved`, so the drift is now 0 --
    this assertion pins that cleanup so a regression that forgets to migrate
    new unmeasured rows is caught immediately.
    """
    st = _stats(canonical, monkeypatch)
    assert st["outcome_labels_unmigrated"] == 0, (
        "the canonical journal was expected to have all unmeasured rows migrated "
        f"to 'unresolved', but drift is {st['outcome_labels_unmigrated']} -- "
        "migrate_unresolved_exits did not run or a new unmeasured cohort "
        "appeared without migration"
    )


def test_measured_plus_unmeasured_reconciles_to_total(canonical, monkeypatch):
    st = _stats(canonical, monkeypatch)
    assert st["measured_exits"] + st["unresolved_exits"] == st["total_trades"], (
        "the two populations must partition the journal; if they do not, the "
        "denominator is double-counting or dropping rows"
    )