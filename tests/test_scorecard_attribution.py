"""A per-strategy verdict is only evidence if the rows are attributable.

`strategy_scorecard.py` groups trades by the `strategy` column and issues
PROVEN_GOOD / NEGATIVE_EDGE verdicts that drive `StrategyLifecycleManager`
transitions -- including a durable KILL. But the `strategy` column is only the
label the caller passed when the order was written, while the `magic` column is
the row's origin, and the historical `_magic_map.get(name, 888888)` default
collapsed 81 of 85 registered strategies into that one number.

Measured on the real journal, over the 358 measured closed rows the scorecard
reads: 341 carry the default magic (95.25%). Both NEGATIVE_EDGE buckets --
`smc` (n=22) and `unknown` (n=65) -- clear the n >= 20 auto-kill bar. Without a
guard the loop kills strategies using trades that may not be theirs, and the
kill is durable while the evidence is unrecoverable: the strategy name was
never stored, so no backfill can repair the rows.

The journal is only ever opened read-only, and never modified.
"""

from __future__ import annotations

import sqlite3

import pytest

from quant_nanggroe.engine.analytics.strategy_scorecard import (
    LEGACY_DEFAULT_MAGIC,
    attribution_of,
    compute_all_strategies,
    compute_scorecard,
)

SCHEMA = """
CREATE TABLE trades (
    ticket INTEGER PRIMARY KEY,
    strategy TEXT,
    symbol TEXT,
    pnl REAL,
    outcome TEXT,
    magic INTEGER,
    open_time REAL,
    close_time REAL,
    exit_price REAL,
    entry REAL,
    sl REAL,
    tp REAL,
    confidence REAL,
    hit_type TEXT
)
"""


def _journal(path, rows):
    con = sqlite3.connect(str(path))
    con.execute(SCHEMA)
    con.executemany(
        "INSERT INTO trades (ticket, strategy, symbol, pnl, outcome, magic,"
        " open_time, close_time, exit_price, entry, sl, tp, confidence,"
        " hit_type) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        rows,
    )
    con.commit()
    con.close()
    return path


def _t(ticket, pnl, magic, strategy="smc"):
    """A trade as `compute_scorecard` receives one: a dict, because
    `attribution_of` reads `t.get("magic")`. `_row` is the same trade as the
    DB insert tuple."""
    return {"strategy": strategy, "symbol": "X", "pnl": pnl, "magic": magic,
            "outcome": "win" if pnl > 0 else "loss", "open_time": 1.0,
            "close_time": 2.0, "exit_price": 1.0, "entry": 1.0, "sl": 0.0,
            "tp": 0.0, "confidence": 0.5, "hit_type": None}


def _row(ticket, pnl, magic, strategy="smc"):
    return (ticket, strategy, "X", pnl, "win" if pnl > 0 else "loss",
            magic, 1.0, 2.0, 1.0, 1.0, 0.0, 0.0, 0.5, None)


# ── attribution_of ──────────────────────────────────────────────────────

def test_a_fully_default_magic_bucket_is_not_attributable():
    a = attribution_of([_t(i, 1.0, LEGACY_DEFAULT_MAGIC) for i in range(5)])
    assert a["attributable"] is False
    assert a["default_magic_rows"] == 5
    assert "ALL rows" in a["attribution_reason"]


def test_a_partly_default_bucket_is_not_attributable_either():
    """One unattributable row is enough. The strategy name was never stored,
    so a partly-collapsed bucket cannot be split after the fact."""
    rows = [_t(i, 1.0, 2_000_042) for i in range(3)]
    rows.append(_t(99, 1.0, LEGACY_DEFAULT_MAGIC))
    a = attribution_of(rows)
    assert a["attributable"] is False
    assert a["default_magic_rows"] == 1
    assert "1 of 4" in a["attribution_reason"]


def test_a_fully_derived_bucket_is_attributable():
    a = attribution_of([_t(i, 1.0, 2_000_042) for i in range(4)])
    assert a["attributable"] is True
    assert a["default_magic_rows"] == 0
    assert a["distinct_magics"] == 1


def test_a_journal_with_no_magic_column_is_unmeasured_not_unattributable():
    """`None` means NOT RECORDED. Reporting False would say "measured, and
    not attributable" -- a different and stronger claim than "unread"."""
    a = attribution_of([{"pnl": 1.0}, {"pnl": -1.0}])
    assert a["attributable"] is None
    assert "NOT RECORDED" in a["attribution_reason"]


def test_no_trades_is_unmeasured():
    a = attribution_of([])
    assert a["attributable"] is None
    assert a["default_magic_rows"] == 0


# ── the scorecard carries it onto every verdict ─────────────────────────

def test_every_scorecard_reports_its_own_attribution():
    card = compute_scorecard("smc", [_t(i, 1.0, LEGACY_DEFAULT_MAGIC) for i in range(25)])
    assert card["attributable"] is False
    assert card["verdict"], "the verdict is still computed -- it is flagged, not hidden"


def test_an_attributable_scorecard_is_not_flagged():
    card = compute_scorecard("smc", [_t(i, 1.0, 2_000_042) for i in range(25)])
    assert card["attributable"] is True


# ── the portfolio aggregate inherits every bucket's problem ─────────────

def test_portfolio_aggregate_reports_the_default_magic_share(tmp_path, monkeypatch):
    from quant_nanggroe.engine.analytics import strategy_scorecard as sc

    db = _journal(tmp_path / "j.db", [
        _row(1, 5.0, LEGACY_DEFAULT_MAGIC, "ensemble"),
        _row(2, 5.0, LEGACY_DEFAULT_MAGIC, "ensemble"),
        _row(3, 5.0, 2_000_042, "smc"),
        _row(4, 5.0, 2_000_042, "smc"),
    ])
    monkeypatch.setattr(sc, "_JOURNAL_DB", db)
    out = sc.compute_all_strategies()
    a = out["attribution"]
    assert a["attributable"] is False
    assert a["default_magic_rows"] == 2
    assert a["measured_rows"] == 4
    assert a["share_default_magic"] == 0.5
    assert a["legacy_default_magic"] == 888888


def test_portfolio_aggregate_is_attributable_when_every_row_is(tmp_path, monkeypatch):
    from quant_nanggroe.engine.analytics import strategy_scorecard as sc

    db = _journal(tmp_path / "j2.db", [
        _row(1, 5.0, 2_000_042, "smc"),
        _row(2, -1.0, 2_000_043, "aroon"),
    ])
    monkeypatch.setattr(sc, "_JOURNAL_DB", db)
    a = sc.compute_all_strategies()["attribution"]
    assert a["attributable"] is True
    assert a["share_default_magic"] == 0.0


def test_empty_journal_does_not_divide_by_zero(tmp_path, monkeypatch):
    from quant_nanggroe.engine.analytics import strategy_scorecard as sc

    db = _journal(tmp_path / "j3.db", [])
    monkeypatch.setattr(sc, "_JOURNAL_DB", db)
    a = sc.compute_all_strategies()["attribution"]
    assert a["attributable"] is None
    assert a["share_default_magic"] is None
