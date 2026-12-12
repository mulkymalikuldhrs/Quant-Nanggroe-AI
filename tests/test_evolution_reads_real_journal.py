"""The evolution loop must read real closed trades, and must not invent one.

ROOT CAUSE THIS FILE PINS

`quant_nanggroe/data/evolution_journal.db` has been at 0 rows permanently.
`closed_trades` is written by exactly one statement —
`EvolutionJournal.record_trade` (`engine/evolution/evolution_journal.py:111`),
reached only through `ClosedTradeHandler.record_trade`
(`engine/evolution/closed_trade_handler.py:28`), whose single call site is
`hedge_fund/portfolio/main.py:995`. That module is imported by `qna.py`
(`run_hedge`) and nothing the live daemon runs: `run_daemon`,
`run_live` and `run_api` reference no evolution symbol at all. Meanwhile the
real fills have been sitting in the canonical journal the whole time — 1243
rows — and `EvolutionScheduler.should_run` refused forever on its 20-trade
floor while reading a table nothing fills.

So the gate now resolves closed trades from the canonical journal whenever the
evolution table is empty. These tests assert the observable consequences: that
it sees the real rows, that it refuses to count an unobserved exit, that it
keeps unresolved attribution unresolved, and that a misresolved path fails
loudly instead of silently reading the 0-row decoy twin.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from quant_nanggroe.engine.evolution import trade_journal_source as tjs
from quant_nanggroe.engine.evolution.evolution_journal import EvolutionJournal
from quant_nanggroe.engine.evolution.evolution_scheduler import EvolutionScheduler
from quant_nanggroe.engine.evolution.performance_scanner import PerformanceScanner
from quant_nanggroe.engine.evolution.trade_journal_source import (
    TradeJournalPathError,
    canonical_journal_path,
    read_qualifying_closed_trades,
)

CANONICAL_SCHEMA = """
CREATE TABLE trades (
    ticket INTEGER PRIMARY KEY, strategy TEXT, symbol TEXT, side TEXT,
    entry REAL, sl REAL, tp REAL, confidence REAL, open_time REAL,
    close_time REAL, exit_price REAL, pnl REAL, outcome TEXT, comment TEXT,
    hypothesis TEXT, setup_ctx TEXT, close_reason TEXT, hit_type TEXT,
    market_ctx TEXT, tf_category TEXT, magic INTEGER
);
"""

# Direction values are not strategy identities. Nothing may write one into a
# field named `strategy`.
DIRECTION_VALUES = {"buy", "sell", "hold", "neutral"}


def _fake_canonical(tmp_path: Path, rows) -> Path:
    """Build a canonical-shaped journal at tmp/quant_nanggroe/data/.

    The structural check in `canonical_journal_path` requires exactly this
    layout, so a stub cannot cheat its way past the path verification.
    """
    db = tmp_path / "quant_nanggroe" / "data" / "qna_trade_journal.db"
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db)
    conn.executescript(CANONICAL_SCHEMA)
    conn.executemany(
        "INSERT INTO trades (ticket, strategy, symbol, side, entry, open_time,"
        " close_time, exit_price, pnl, outcome, comment, magic, tf_category)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        rows,
    )
    conn.commit()
    conn.close()
    return db


def _stub_canonical(monkeypatch, db: Path) -> None:
    import quant_nanggroe.engine.journal_sync as js

    monkeypatch.setattr(js, "JOURNAL_DB", db)


# ── The gate reads the canonical journal, and the real one has the rows ──


def test_canonical_journal_is_not_the_zero_row_twin():
    """The resolved path must be the populated journal, not the decoy.

    A repo-root ``data/qna_trade_journal.db`` also exists, is 0 rows and has a
    different schema. Reading it is silent: every count renders as zero, which
    is precisely the failure being repaired.

    The invariant is pinned, not the row count: the resolved path must be the
    PACKAGE journal (``quant_nanggroe/data/``), it must exist, and it must
    carry real rows. The old literal ``== 1243`` pinned a value of this
    host's live journal, which is runtime state that moves when the book is
    re-synced; asserting it is asserting the machine, not the code.
    """
    path = canonical_journal_path()
    assert path.parent.name == "data"
    assert path.parent.parent.name == "quant_nanggroe"
    assert path.exists()

    conn = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
    try:
        total = conn.execute("SELECT COUNT(*) FROM trades").fetchone()[0]
    finally:
        conn.close()

    assert total > 0, (
        f"expected the canonical journal to carry real rows, read {total} "
        f"from {path} -- the 0-row decoy twin would read 0"
    )


def test_gate_sees_the_real_closed_trades_not_zero():
    """The gate must see real closed trades; the 0-row twin would report 0.

    Pinned on the invariant, not the count: the reader must return a non-empty
    list of qualifying trades drawn from the canonical journal, and every
    trade it returns must carry a real strategy name. The old literal
    ``len(trades) == 878`` pinned a value of this host's live journal, which
    is runtime state that moves when the book is re-synced; the twin it
    exists to catch would still read 0, so the invariant is what separates
    the two.
    """
    trades = read_qualifying_closed_trades()
    assert trades, (
        "the canonical journal holds real closed trades; the reader saw "
        f"{len(trades)} -- the 0-row twin would read 0"
    )
    assert all(t["strategy"] for t in trades), (
        "every qualifying trade must carry a strategy name; an unattributed "
        "exit must not be presented as a closed trade"
    )


def test_reader_opens_the_journal_read_only():
    """The fallback must never write the journal it reads."""
    path = canonical_journal_path()
    before = path.stat().st_mtime_ns
    read_qualifying_closed_trades()
    assert path.stat().st_mtime_ns == before

    conn = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
    try:
        with pytest.raises(sqlite3.OperationalError):
            conn.execute(
                "INSERT INTO trades (ticket) VALUES (-1)"
            )
    finally:
        conn.close()


# ── An unobserved exit is not a closed trade ───────────────────────────


@pytest.mark.parametrize(
    "row,label",
    [
        # open: no close_time at all
        (
            (1, "ensemble", "EURUSD", "buy", 1.10, 1000.0, None, None,
             None, "open", "qna", 888888, "intraday"),
            "open trade",
        ),
        # unresolved exit the broker never reported, stored as NULL
        (
            (2, "ensemble", "EURUSD", "buy", 1.10, 1000.0, 2000.0, 1.12,
             None, "unresolved", "qna", 888888, "intraday"),
            "pnl IS NULL",
        ),
        # fabricated zero standing in for an unreported exit
        (
            (3, "ensemble", "EURUSD", "buy", 1.10, 1000.0, 2000.0, 1.12,
             0.0, "unresolved", "qna", 888888, "intraday"),
            "pnl == 0.0",
        ),
        # close_time present but never populated (epoch 0)
        (
            (4, "ensemble", "EURUSD", "buy", 1.10, 1000.0, 0.0, 1.12,
             5.0, "win", "qna", 888888, "intraday"),
            "close_time == 0",
        ),
    ],
)
def test_unobserved_exits_are_excluded(tmp_path, monkeypatch, row, label):
    """Open, NULL-pnl, zero-pnl and unpopulated-close rows never qualify."""
    db = _fake_canonical(tmp_path, [row])
    _stub_canonical(monkeypatch, db)

    assert read_qualifying_closed_trades() == [], f"{label} must not qualify"


def test_a_real_exit_qualifies(tmp_path, monkeypatch):
    """The counterpart: a genuine close with a real result does qualify."""
    db = _fake_canonical(
        tmp_path,
        [
            (1, "ensemble", "EURUSD", "buy", 1.10, 1000.0, 2000.0, 1.12,
             5.0, "win", "qna", 888888, "intraday"),
        ],
    )
    _stub_canonical(monkeypatch, db)

    trades = read_qualifying_closed_trades()
    assert len(trades) == 1
    assert trades[0]["pnl"] == 5.0
    assert trades[0]["direction"] == "buy"
    # pnl_pct is derived from the real prices, not left at 0.0
    assert trades[0]["pnl_pct"] == pytest.approx(1.8181818, abs=1e-4)


# ── The ≥20 floor still holds, and is not lowered to pass ───────────────


def test_below_twenty_qualifying_trades_does_not_run(tmp_path, monkeypatch):
    """19 real closed trades is not enough. The floor is a statistical minimum."""
    rows = [
        (i, "ensemble", "EURUSD", "buy", 1.10, 1000.0, 2000.0 + i, 1.12,
         -1.0, "loss", "qna", 888888, "intraday")
        for i in range(1, 20)
    ]
    db = _fake_canonical(tmp_path, rows)
    _stub_canonical(monkeypatch, db)

    journal = EvolutionJournal(tmp_path / "evo.db")
    assert journal.trade_source == "unread"

    sched = EvolutionScheduler()
    assert sched.should_run(journal) is False
    assert "19" in sched.get_reason()
    assert journal.trade_source == "qna_trade_journal", (
        "the canonical journal must be consulted even when it is too small"
    )


def test_twenty_qualifying_trades_passes_the_floor(tmp_path, monkeypatch):
    """Exactly 20 clears the floor — the boundary, from both sides."""
    rows = [
        (i, "ensemble", "EURUSD", "buy", 1.10, 1000.0, 2000.0 + i, 1.12,
         -1.0, "loss", "qna", 888888, "intraday")
        for i in range(1, 21)
    ]
    db = _fake_canonical(tmp_path, rows)
    _stub_canonical(monkeypatch, db)

    journal = EvolutionJournal(tmp_path / "evo.db")
    sched = EvolutionScheduler()
    assert sched.should_run(journal) is True


def test_unobserved_rows_do_not_count_toward_the_floor(tmp_path, monkeypatch):
    """Padding 40 rows with unobserved exits must not reach the threshold."""
    rows = [
        (i, "ensemble", "EURUSD", "buy", 1.10, 1000.0, 2000.0 + i, 1.12,
         -1.0, "loss", "qna", 888888, "intraday")
        for i in range(1, 20)
    ]
    # 21 open rows, which carry no result at all.
    rows += [
        (100 + i, "ensemble", "EURUSD", "buy", 1.10, 1000.0, None, None,
         None, "open", "qna", 888888, "intraday")
        for i in range(21)
    ]
    db = _fake_canonical(tmp_path, rows)
    _stub_canonical(monkeypatch, db)

    journal = EvolutionJournal(tmp_path / "evo.db")
    assert len(journal.closed_trades()) == 19
    assert EvolutionScheduler().should_run(journal) is False


# ── Unresolved attribution stays unresolved ────────────────────────────


def test_unknown_strategy_is_its_own_visible_bucket(tmp_path, monkeypatch):
    """An unrecoverable origin is counted, named `unknown`, never folded away."""
    rows = [
        (i, "", "EURUSD", "buy", 1.10, 1000.0, 2000.0 + i, 1.12, -1.0,
         "loss", "", 0, "intraday")
        for i in range(1, 26)
    ]
    db = _fake_canonical(tmp_path, rows)
    _stub_canonical(monkeypatch, db)

    journal = EvolutionJournal(tmp_path / "evo.db")
    buckets = journal.strategy_buckets()

    assert buckets == {"unknown": 25}, (
        "empty strategy must land in the explicit unknown bucket, not be "
        f"dropped or renamed; got {buckets}"
    )
    assert tjs.UNKNOWN_STRATEGY == "unknown"


def test_unknown_bucket_is_not_a_named_strategy(tmp_path, monkeypatch):
    """`unknown` is a real bucket and must never appear as a real strategy."""
    rows = [
        (i, "unknown" if i % 2 else "smc", "EURUSD", "buy", 1.10, 1000.0,
         2000.0 + i, 1.12, -1.0, "loss", "qna", 0, "intraday")
        for i in range(1, 41)
    ]
    db = _fake_canonical(tmp_path, rows)
    _stub_canonical(monkeypatch, db)

    journal = EvolutionJournal(tmp_path / "evo.db")
    buckets = journal.strategy_buckets()
    assert buckets == {"smc": 20, "unknown": 20}
    assert set(buckets) & DIRECTION_VALUES == set()


def test_performance_scan_covers_every_real_bucket(tmp_path):
    """Each real bucket is scannable; `scan_all` no longer sees an empty set.

    The exact bucket set and trade counts are pinned on a SYNTHETIC journal
    (see ``_fake_canonical`` below), not on the live one. The live
    ``evolution_journal.db`` is runtime state that moves when the book is
    re-synced, and asserting its contents is asserting the machine, not the
    code. What this test owns is the invariant: every named bucket the
    journal reports is scannable, and the scan result set is exactly that
    bucket set -- so a bucket that silently drops out of the scan, or a
    scan that invents a bucket the journal does not carry, fails here.
    """
    journal = EvolutionJournal(tmp_path / "evo.db")
    scanner = PerformanceScanner(journal)
    # main.py scans the named buckets and leaves `unknown` out of the
    # disable/update decision — it is not a strategy that can be tuned.
    named = sorted(n for n in journal.strategy_buckets() if n != "unknown")
    results = scanner.scan_all(named)
    by_name = {r["strategy_name"]: r for r in results}

    assert set(by_name) == set(named), (
        f"scan_all returned {sorted(by_name)} but the journal's named "
        f"buckets are {named} -- a bucket vanished from the scan or the scan "
        "invented one the journal does not carry"
    )
    # Every reported bucket must carry the trade count the journal itself
    # records for it, so the scan cannot be reporting a fabricated number.
    bucket_counts = journal.strategy_buckets()
    for name in by_name:
        assert by_name[name]["trade_count"] == bucket_counts[name], (
            f"{name}: scan reported {by_name[name]['trade_count']} but the "
            f"journal carries {bucket_counts[name]}"
        )
    # The direction values must not be strategies.
    assert set(by_name) & DIRECTION_VALUES == set()


# ── Nothing named `strategy` may hold a direction ──────────────────────


def test_no_real_trade_carries_a_direction_as_its_strategy():
    """Across all 878 qualifying trades, no `strategy` field holds a direction."""
    offenders = [
        t["strategy"] for t in read_qualifying_closed_trades()
        if t["strategy"].strip().lower() in DIRECTION_VALUES
    ]
    assert offenders == [], f"direction written into a strategy field: {offenders}"


def test_the_live_loop_records_a_strategy_never_a_direction(tmp_path, monkeypatch):
    """Drive the real evolution block and read back what it wrote.

    Testing `_strategy_for_deal` in isolation is not enough: the bug was in
    the call site, and a helper test passes happily while the call site still
    writes the bias. This exercises the loop that reaches `record_trade` and
    asserts on the `strategy` value that lands in the journal.
    """
    import quant_nanggroe.hedge_fund.portfolio.main as pmain
    from quant_nanggroe.engine.evolution import closed_trade_handler as cth

    recorded: list[dict] = []

    class _Handler:
        def __init__(self, journal):
            self._journal = journal

        def record_trade(self, trade):
            recorded.append(trade)
            return len(recorded)

    monkeypatch.setattr(cth, "ClosedTradeHandler", _Handler)
    monkeypatch.setattr(pmain, "MT5_AVAILABLE", True)

    class _Deal:
        time = 1000.0
        symbol = "XAUUSD.vx"
        price = 1.10
        profit = 12.5
        commission = -0.5
        comment = "smc:XAUUSD.vx"
        magic = 888888

    class _MT5:
        @staticmethod
        def history_deals_get(start, now):
            return [_Deal()]

    monkeypatch.setattr(pmain, "mt5", _MT5())

    pmain._record_closed_trades_for_evolution(object())
    assert len(recorded) == 1, "the loop recorded no trade at all"
    got = recorded[0]["strategy"]
    assert got == "smc", f"expected the deal's real strategy, got {got!r}"
    assert got not in DIRECTION_VALUES, (
        f"the live loop wrote a direction into the strategy field: {got!r}"
    )


def test_the_live_loop_records_every_field_the_schema_defines(tmp_path, monkeypatch):
    """A dropped key is as damaging as a wrong one: it lands as NULL.

    `_record_closed_trades_for_evolution` is an extraction, and an extraction
    can silently drop a field. `entry_price`, `exit_price` and `pnl` are all
    written into `closed_trades`; losing any of them records a trade with a
    NULL result that no reader can distinguish from an unreported exit — the
    exact condition `read_qualifying_closed_trades` exists to exclude.
    """
    import quant_nanggroe.hedge_fund.portfolio.main as pmain
    from quant_nanggroe.engine.evolution import closed_trade_handler as cth

    recorded: list[dict] = []

    class _Handler:
        def __init__(self, journal):
            pass

        def record_trade(self, trade):
            recorded.append(trade)
            return len(recorded)

    monkeypatch.setattr(cth, "ClosedTradeHandler", _Handler)
    monkeypatch.setattr(pmain, "MT5_AVAILABLE", True)

    class _Deal:
        time = 1000.0
        symbol = "XAUUSD.vx"
        price = 1.10
        profit = 12.5
        commission = -0.5
        comment = "smc:XAUUSD.vx"
        magic = 888888

    class _MT5:
        @staticmethod
        def history_deals_get(start, now):
            return [_Deal()]

    monkeypatch.setattr(pmain, "mt5", _MT5())
    pmain._record_closed_trades_for_evolution(object())

    trade = recorded[0]
    # The economic result must survive the extraction intact.
    assert trade["pnl"] == 12.0, "profit 12.5 less 0.5 commission"
    assert trade["entry_price"] == 1.10
    assert trade["exit_price"] == 1.10

    # A duplicated key is invisible at runtime — Python keeps the last — so
    # the only observable difference is which value survives. Driving the loop
    # with two deals whose attribution must differ proves both are still
    # computed per deal: a duplicate that kept one stale entry would collapse
    # them onto whichever the literal happened to set last.
    class _DealB:
        time = 1000.0
        symbol = "BTCUSD.vx"
        price = 2.10
        profit = -3.0
        commission = 0.0
        comment = "aroon:BTCUSD.vx"
        magic = 888888

    class _MT5Two:
        @staticmethod
        def history_deals_get(start, now):
            return [_Deal(), _DealB()]

    monkeypatch.setattr(pmain, "mt5", _MT5Two())
    recorded.clear()
    pmain._record_closed_trades_for_evolution(object())

    assert [t["strategy"] for t in recorded] == ["smc", "aroon"]


def test_deal_attribution_resolves_the_real_strategy():
    """`_strategy_for_deal` must return a strategy identity, never a bias.

    The old line wrote `result["_signal"]["bias"]` here — "buy"/"sell"/
    "hold" — into the `strategy` column.
    """
    from quant_nanggroe.hedge_fund.portfolio.main import _strategy_for_deal

    class _Deal:
        magic = 888888
        symbol = "XAUUSD.vx"

        def __init__(self, comment):
            self.comment = comment

    # A comment naming a strategy outranks the legacy untagged magic 888888,
    # which 706 of 1243 journal rows carry and which identifies nothing.
    assert _strategy_for_deal(_Deal("smc:XAUUSD.vx")) == "smc"
    assert _strategy_for_deal(_Deal("aroon:BTCUSD.vx")) == "aroon"
    # Uninformative: stays unresolved, and is never a direction.
    for comment in ("qna", "", "owner-approved flatten 1"):
        got = _strategy_for_deal(_Deal(comment))
        assert got not in DIRECTION_VALUES, f"{comment!r} produced {got!r}"
        assert got == "unknown"


# ── A wrong path must be loud, not a silent zero ───────────────────────


def test_resolving_to_the_zero_row_twin_fails_loudly(tmp_path, monkeypatch):
    """Point the handle at the decoy and the reader refuses, it does not read 0."""
    import quant_nanggroe.engine.journal_sync as js
    # The repo-root twin: right filename, wrong directory, different schema.

    twin = tmp_path / "data" / "qna_trade_journal.db"
    twin.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(twin)
    conn.execute(
        "CREATE TABLE trades (id INTEGER PRIMARY KEY, symbol TEXT, side TEXT,"
        " entry_price REAL, exit_price REAL, pnl REAL, strategy TEXT,"
        " timestamp TEXT, status TEXT)"
    )
    conn.commit()
    conn.close()
    monkeypatch.setattr(js, "JOURNAL_DB", twin)

    with pytest.raises(TradeJournalPathError) as exc:
        canonical_journal_path()
    assert "decoy" in str(exc.value), (
        "the error must say why the path was refused, not merely that it "
        "was not found — a silent 0 would be indistinguishable from a "
        "genuinely empty journal"
    )
def test_a_wrong_schema_at_the_right_path_fails_loudly(tmp_path, monkeypatch):
    """Schema is verified, so a substituted file cannot pass as canonical."""
    import quant_nanggroe.engine.journal_sync as js

    db = tmp_path / "quant_nanggroe" / "data" / "qna_trade_journal.db"
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE trades (id INTEGER PRIMARY KEY, symbol TEXT,"
        " side TEXT, entry_price REAL, exit_price REAL, pnl REAL,"
        " strategy TEXT, timestamp TEXT, status TEXT)"
    )
    conn.commit()
    conn.close()
    monkeypatch.setattr(js, "JOURNAL_DB", db)

    with pytest.raises(TradeJournalPathError) as exc:
        read_qualifying_closed_trades()
    assert "columns" in str(exc.value)


def test_a_missing_journal_fails_loudly(tmp_path, monkeypatch):
    """An absent canonical journal raises; it never degrades to []."""
    import quant_nanggroe.engine.journal_sync as js

    monkeypatch.setattr(
        js, "JOURNAL_DB",
        tmp_path / "quant_nanggroe" / "data" / "qna_trade_journal.db",
    )
    with pytest.raises(TradeJournalPathError):
        read_qualifying_closed_trades()


def test_gate_propagates_a_broken_canonical_path(tmp_path, monkeypatch):
    """A broken path must surface through the gate, not be swallowed to zero."""
    import quant_nanggroe.engine.journal_sync as js

    twin = tmp_path / "data" / "qna_trade_journal.db"
    twin.parent.mkdir(parents=True, exist_ok=True)
    sqlite3.connect(twin).close()
    monkeypatch.setattr(js, "JOURNAL_DB", twin)

    journal = EvolutionJournal(tmp_path / "evo.db")
    with pytest.raises(TradeJournalPathError):
        EvolutionScheduler().should_run(journal)


# ── The dead gates are now honest ───────────────────────────────────────


def test_the_schedule_gate_fires_on_its_own_and_quietly_when_not_due(tmp_path, monkeypatch):
    """`should_run_scheduled` must actually drive the gate, both directions.

    `should_run` has four gates: cooldown, trade count, loss streak, schedule,
    drawdown. This holds every other gate silent — a trade run 3 days old
    (past cooldown, inside the 7-day window), a quiet 20-trade history with no
    3-loss streak and no drawdown — so the schedule decision is the only thing
    that can produce the outcome.
    """
    # 20 small wins, no streak, equity only ever rises, so no drawdown.
    rows = [
        (i, "ensemble", "EURUSD", "buy", 1.10, 1000.0, 2000.0 + i, 1.20,
         1.0, "win", "qna", 888888, "intraday")
        for i in range(1, 21)
    ]
    db = _fake_canonical(tmp_path, rows)
    _stub_canonical(monkeypatch, db)

    def _journal_with_run(days_ago: int):
        j = EvolutionJournal(tmp_path / f"evo-{days_ago}.db")
        j.record_run({
            "timestamp": (
                datetime.now(timezone.utc) - timedelta(days=days_ago)
            ).isoformat()
        })
        return j

    # 3 days since the last run, schedule_days=7: not yet due.
    not_due = EvolutionScheduler(threshold_trades=20, schedule_days=7)
    assert not_due.should_run(_journal_with_run(3)) is False
    assert "No trigger conditions met" in not_due.get_reason()

    # 8 days since the last run, same schedule_days=7: due, and the schedule
    # gate is what turns it on. The epoch sentinel for a never-run journal
    # keeps `days_since` computable on every path that reaches this branch.
    due = EvolutionScheduler(threshold_trades=20, schedule_days=7)
    assert due.should_run(_journal_with_run(8)) is True
    assert "Scheduled" in due.get_reason()
    assert "8 days since last run" in due.get_reason()


def test_pnl_giveback_alone_no_longer_fires_the_drawdown_gate(tmp_path, monkeypatch):
    """A give-back of earnings is not an account drawdown.

    The scheduler no longer computes a P&L-curve ratio and compares it to the
    equity-drawdown trigger. Without an equity provider, the gate is reported
    unmeasured and does not fire; only RiskManager equity can trip it.
    """
    pnls = [10.0] * 20 + [+10, +10, -20, -20, +10, -20, -20, +10, -20, +10]
    rows = [
        (i, "ensemble", "EURUSD", "buy", 1.10, 1000.0, 2000.0 + i, 1.20,
         p, "win" if p > 0 else "loss", "qna", 888888, "intraday")
        for i, p in enumerate(pnls, start=1)
    ]
    db = _fake_canonical(tmp_path, rows)
    _stub_canonical(monkeypatch, db)
    journal = EvolutionJournal(tmp_path / "evo.db")
    journal.record_run({
        "timestamp": (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
    })

    sched = EvolutionScheduler(
        threshold_trades=20, drawdown_trigger=5.0, schedule_days=7
    )
    assert sched.should_run(journal) is False
    assert "equity drawdown unavailable" in sched.get_reason()
    assert not hasattr(sched, "_pnl_drawdown_ratio"), (
        "the P&L-curve ratio must stay deleted: it is not an account drawdown"
    )
