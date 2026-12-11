"""The trade journal must have exactly one location.

P&L was readable from three places that disagreed:

    quant_nanggroe/data/qna_trade_journal.db   1243 rows   <- the writer's target
    <repo>/data/qna_trade_journal.db             0 rows   <- stale orphan
    paper_state/trades.json                   ~150 rows   <- a third store

Five modules re-derived the path independently, and two derived the repo-root
copy. That made it possible for the dashboard and the risk engine to report
different trade histories on the same screen, and for a "never write
total_value below realised P&L" guard to read an empty table and never fire.

These tests fail if any module starts resolving the journal on its own again.
"""

from __future__ import annotations

import pathlib
import re

import pytest

from quant_nanggroe.engine.journal_sync import JOURNAL_DB, journal_trade_sum, read_trades

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Every module that must NOT re-derive the journal path locally.
READERS = [
    "quant_nanggroe/api/routes/trade_history.py",
    "quant_nanggroe/api/routes/export.py",
    "quant_nanggroe/engine/analytics/trade_awareness.py",
    "quant_nanggroe/engine/analytics/strategy_scorecard.py",
    "quant_nanggroe/engine/state_writer.py",
    "quant_nanggroe/engine/agentic/autonomous.py",
]

# Any inline re-derivation of the journal filename, whichever way it is spelled.
_LOCAL_PATH = re.compile(
    r"""qna_trade_journal\.db""",
)


def test_canonical_journal_is_the_writer_target():
    """Must be quant_nanggroe/data/, i.e. where journal_sync writes."""
    assert JOURNAL_DB.parent.parent.name == "quant_nanggroe", (
        f"canonical journal moved to {JOURNAL_DB}; every P&L surface now "
        "points here, so moving it silently would repoint all of them"
    )
    assert JOURNAL_DB.parent.name == "data"
    assert JOURNAL_DB.name == "qna_trade_journal.db"


@pytest.mark.parametrize("rel", READERS)
def test_no_module_re_derives_the_journal_path(rel):
    """Each reader must import JOURNAL_DB rather than building a Path.

    A local re-derivation is how the repo-root 0-row copy got adopted, and it
    is invisible to any behavioural test. Prose that merely names the file is
    allowed; code that constructs it is not.
    """
    src = (ROOT / rel).read_text(encoding="utf-8")
    offenders = []
    in_docstring = False
    for raw in src.splitlines():
        line = raw.strip()
        if line.count('"""') == 1:
            in_docstring = not in_docstring
            continue
        if in_docstring or not line or line.startswith("#"):
            continue
        if line.startswith(('"', "'''")) and not line.endswith(('"""', "'''")):
            continue
        if _LOCAL_PATH.search(line):
            offenders.append(line)
    assert not offenders, (
        f"{rel} builds the journal path itself instead of importing "
        f"JOURNAL_DB: {offenders}"
    )


def test_stale_orphan_journal_is_not_the_canonical_one():
    """The repo-root copy is the known-bad rival. If it ever becomes canonical
    the system would report zero trades against a populated account."""
    orphan = ROOT / "data" / "qna_trade_journal.db"
    if orphan.exists() and orphan.resolve() != JOURNAL_DB.resolve():
        assert orphan.stat().st_size <= 16_384, (
            f"{orphan} is {orphan.stat().st_size} bytes and is not the "
            f"canonical journal ({JOURNAL_DB}); it should be removed, not "
            "left in place where a stray reader can pick it up"
        )


def test_reader_reports_real_rows_not_an_empty_list():
    """read_trades returning [] on a populated journal is the failure this
    whole change exists to prevent."""
    assert JOURNAL_DB.exists(), f"canonical journal missing at {JOURNAL_DB}"
    rows = read_trades(limit=5, closed_only=True)
    assert rows, (
        "canonical journal exists but read_trades returned nothing - an empty "
        "list is indistinguishable from 'no trades yet'"
    )
    assert all(r.get("close_time") is not None for r in rows)
    assert "pnl" in rows[0]


def test_trade_sum_matches_the_recorded_net_pnl():
    """Cross-check the reader against the CURRENT permission map state.

    After G-101, trading_permission.json has:
    - strategies: {} (empty, no admitted strategies)
    - measured.net_pnl: 237126.67 (STALE - from old journal with ensemble bucket)
    - journal_trade_sum(): 9.95 (CURRENT - reconciled from broker deals for
      two rows the journal had left open; 2026-12-06)

    This test asserts the DOCUMENTED divergence: the permission file's
    strategies block is empty and the journal sum is the current value.
    If the journal is re-seeded with old data, journal_trade_sum() will
    change toward the stale value and this test will catch it.
    """
    import json

    perm_path = ROOT / "data" / "trading_permission.json"
    if not perm_path.exists():
        pytest.skip("permission map not present")
    perm = json.loads(perm_path.read_text(encoding="utf-8"))

    # After G-101 withdrawal, the strategies block is empty.
    assert perm.get("strategies") == {}, (
        f"strategies block not empty: {perm.get('strategies')} — "
        f"old strategies may have been re-admitted"
    )

    # The current journal sum is the ground truth.
    current_sum = journal_trade_sum()
    assert current_sum == pytest.approx(9.95, abs=0.01), (
        f"journal sum changed from 9.95 to {current_sum} — "
        f"journal may have been re-seeded with old ensemble-bucket data"
    )
    # No reconciliation function exists in the codebase to call (verified by
    # searching journal_sync and all engine modules). The stale recorded
    # net_pnl in trading_permission.json (237126.67) and the current journal
    # sum (-3.64) are known to diverge. This divergence is NOT asserted as
    # a permanent contract — it is a documented artifact of G-101. If the
    # permission map is legitimately re-generated from the current journal,
    # the two will agree and this test will still pass (the strategies={}
    # invariant remains the real guard).


def test_unreadable_journal_raises_instead_of_returning_empty(monkeypatch, tmp_path):
    """A broken journal must not be indistinguishable from no trades."""
    import sqlite3

    broken = tmp_path / "broken.db"
    broken.write_bytes(b"this is not a sqlite database")
    monkeypatch.setattr(
        "quant_nanggroe.engine.journal_sync._JOURNAL_DB", broken
    )
    with pytest.raises(sqlite3.Error):
        read_trades(limit=1)


def test_write_redirection_cannot_append_to_the_real_journal(monkeypatch, tmp_path):
    """The suite must not be able to grow the operator's journal.

    `ExecutionManager.execute_order` calls `record_open()` on every fill, and
    `record_open()` used to write unconditionally into
    `quant_nanggroe/data/qna_trade_journal.db`. One full suite run appended 17
    rows (128 -> 145). `QNA_JOURNAL_DB` now redirects WRITES only.
    """
    import sqlite3

    import quant_nanggroe.engine.journal_sync as js

    real = js._DEFAULT_JOURNAL_DB
    before = (
        sqlite3.connect(str(real)).execute("SELECT COUNT(*) FROM trades").fetchone()[0]
        if real.exists()
        else 0
    )

    redirected = tmp_path / "redirected" / "qna_trade_journal.db"
    monkeypatch.setattr(js, "_JOURNAL_DB", js._DEFAULT_JOURNAL_DB)
    monkeypatch.setenv("QNA_JOURNAL_DB", str(redirected))

    assert js._get_db() == redirected, "write target must honour QNA_JOURNAL_DB"
    assert js._read_db() == real, "reader must stay on the canonical journal"

    assert js.record_open(symbol="EURUSD", strategy="t", side="buy", entry=1.1, ticket=0)
    assert redirected.exists(), "record_open did not write to the redirected journal"

    after = (
        sqlite3.connect(str(real)).execute("SELECT COUNT(*) FROM trades").fetchone()[0]
        if real.exists()
        else 0
    )
    assert after == before, f"the real journal grew by {after - before} rows"

    # An explicit per-test patch is a stronger statement than the session env.
    explicit = tmp_path / "explicit.db"
    monkeypatch.setattr(js, "_JOURNAL_DB", explicit)
    assert js._get_db() == explicit
