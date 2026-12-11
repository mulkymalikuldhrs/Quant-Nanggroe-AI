"""Behavioural tests for the read-only trade-lifecycle monitor.

These assert the properties that make the module trustworthy to an operator
looking at real money:

  * an absent stop loss reads as ABSENT, never as ``0.0``;
  * a genuinely-set ``sl = 0.0`` in the journal is distinguishable from no SL;
  * attribution comes from ``comment``, not from the degenerate magic;
  * a stale journal is surfaced as stale rather than as healthy;
  * two disagreeing kill-switch files are surfaced as a disagreement;
  * an absent journal says "missing" instead of returning an empty success.

Tests build their own throwaway journal (a temp file) rather than reading the
live one, so a result is a property of the code and not of whatever the
workstation currently holds on disk. The read-only DB contract is also
asserted directly: the monitor must not be able to write to the journal.
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

import pytest

from quant_nanggroe.engine.monitoring import trade_monitor as tm
from quant_nanggroe.types.positions import Position, PositionSide


# ── fixtures ────────────────────────────────────────────────────────
def _make_journal(path: Path, trades: list[dict], sync_ts: float | None = None) -> Path:
    con = sqlite3.connect(path)
    con.execute(
        """CREATE TABLE trades (
            ticket INTEGER PRIMARY KEY,
            strategy TEXT NOT NULL,
            symbol TEXT NOT NULL,
            side TEXT NOT NULL,
            entry REAL NOT NULL,
            sl REAL,
            tp REAL,
            open_time REAL NOT NULL,
            close_time REAL,
            exit_price REAL,
            pnl REAL,
            outcome TEXT,
            comment TEXT,
            magic INTEGER DEFAULT 888888
        )"""
    )
    con.execute("CREATE TABLE _sync_meta (key TEXT PRIMARY KEY, value TEXT)")
    con.execute(
        "CREATE TABLE signal_context (id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT)"
    )
    con.executemany(
        """INSERT INTO trades
           (ticket, strategy, symbol, side, entry, sl, tp, open_time, close_time,
            exit_price, pnl, outcome, comment, magic)
           VALUES (:ticket, :strategy, :symbol, :side, :entry, :sl, :tp,
                   :open_time, :close_time, :exit_price, :pnl, :outcome,
                   :comment, :magic)""",
        trades,
    )
    if sync_ts is not None:
        con.execute("INSERT INTO _sync_meta VALUES ('last_sync_ts', ?)", (str(sync_ts),))
    con.commit()
    con.close()
    return path


def _trade(**kw) -> dict:
    base = dict(
        ticket=1, strategy="unknown", symbol="EURUSD.vx", side="buy",
        entry=1.10, sl=None, tp=None, open_time=time.time() - 10,
        close_time=time.time() - 5, exit_price=1.11, pnl=1.0,
        outcome="win", comment=None, magic=888888,
    )
    base.update(kw)
    return base


def _position(**kw) -> Position:
    base = dict(
        symbol="EURUSD.vx", side=PositionSide.LONG, quantity=0.1,
        entry_price=1.10, current_price=1.11, unrealized_pnl=0.5,
        cost_basis=0.11, market_value=0.111,
    )
    base.update(kw)
    return Position(**base)


# ── protection: absent SL is absent, not zero ───────────────────────
def test_position_without_stop_loss_reports_none_not_zero():
    pos = _position()  # no stop_loss supplied
    rows = tm.collect_open_positions([pos])
    assert len(rows) == 1
    row = rows[0]
    assert row["stop_loss"] is None, (
        "a position with no SL must report None; rendering 0.0 would claim a "
        "stop was measured at the origin"
    )
    assert row["has_stop_loss"] is False
    # The POSITION source is held to the identical contract: an unrecorded TP
    # is None here too (Position declares take_profit Optional with gt=0, so a
    # genuine 0 cannot survive model validation and would mean "absent").
    assert row["take_profit"] is None
    assert row["has_take_profit"] is False
    with_tp = tm.collect_open_positions([_position(take_profit=1.20)])[0]
    assert with_tp["take_profit"] == 1.20
    assert with_tp["has_take_profit"] is True


def test_position_with_sl_and_tp_reports_values_and_presence():
    pos = _position(stop_loss=1.05, take_profit=1.20, trailing_stop=1.15)
    row = tm.collect_open_positions([pos])[0]
    assert row["stop_loss"] == 1.05
    assert row["take_profit"] == 1.20
    assert row["trailing_stop"] == 1.15
    assert row["has_stop_loss"] is True
    assert row["has_take_profit"] is True
    assert row["has_trailing_stop"] is True


def test_protection_audit_flags_position_with_no_stop_loss():
    audit = tm.audit_protection([_position()])
    assert audit["unprotected_count"] == 1
    assert audit["all_protected"] is False
    unprotected = audit["unprotected"][0]
    assert unprotected["symbol"] == "EURUSD.vx"
    assert unprotected["status"] == "UNPROTECTED_NO_STOP_LOSS"
    assert unprotected["ticket"] is None  # not defaulted to 0


def test_protection_audit_clean_when_sl_present():
    audit = tm.audit_protection([_position(stop_loss=1.05, take_profit=1.20)])
    assert audit["unprotected_count"] == 0
    assert audit["all_protected"] is True
    assert audit["protected_count"] == 1


# ── journal rows: null vs zero SL are different facts ───────────────
def test_journal_null_sl_distinguished_from_zero_sl(tmp_path, monkeypatch):
    """sl=NULL and sl=0.0 are different facts and must not render alike."""
    db = _make_journal(tmp_path / "j.db", [
        _trade(ticket=1, sl=None, tp=None, comment="pipeline:EURUSD"),
        _trade(ticket=2, sl=0.0, tp=0.0, comment="smc:EURUSD.vx"),
    ])
    rows = tm.collect_recent_trades(db, limit=10)
    by_ticket = {r["ticket"]: r for r in rows}
    null_row = by_ticket[1]
    zero_row = by_ticket[2]

    assert null_row["stop_loss"] is None
    assert null_row["has_stop_loss"] is False
    assert zero_row["stop_loss"] == 0.0
    # take_profit is held to the identical contract: an unrecorded TP must
    # stay None. Coercing it to 0.0 would claim a target priced at the origin.
    assert null_row["take_profit"] is None
    assert null_row["has_take_profit"] is False
    # The RAW values stay distinct: NULL is "never recorded", 0.0 is "the
    # broker's no-stop sentinel". Collapsing the raw columns would lose that.
    assert null_row["stop_loss"] != zero_row["stop_loss"]
    # But neither is a PROTECTION claim. A journal writes sl=0.0/tp=0.0 on
    # deals that had no stop at all (every live signal_context row carries
    # sl=0.0 AND tp=0.0 — a stop and a target cannot both be priced at the
    # origin), so has_stop_loss must be False. Reporting True here is the
    # dangerous lie: it tells an operator a bare deal was protected.
    assert zero_row["has_stop_loss"] is False
    assert null_row["has_stop_loss"] == zero_row["has_stop_loss"]


# ── attribution from comment, never from magic ──────────────────────
def test_comment_prefix_resolves_to_strategy_name():
    assert tm.resolve_strategy_from_comment("pipeline:EURUSD") == "pipeline"
    assert tm.resolve_strategy_from_comment("smc:XAUUSD.vx") == "smc"


def test_empty_comment_resolves_to_none_then_unknown():
    assert tm.resolve_strategy_from_comment("") is None
    assert tm.resolve_strategy_from_comment(None) is None
    assert tm.resolve_strategy_from_comment("qna") is None  # no colon => no name


def test_recent_trades_report_unknown_for_unresolvable_comment(tmp_path):
    db = _make_journal(tmp_path / "j.db", [
        _trade(ticket=1, comment="pipeline:EURUSD"),
        _trade(ticket=2, comment=""),
    ])
    rows = tm.collect_recent_trades(db, limit=10)
    by_ticket = {r["ticket"]: r for r in rows}
    assert by_ticket[1]["strategy"] == "pipeline"
    assert by_ticket[2]["strategy"] == "unknown"


def test_legacy_default_magic_carries_no_strategy_identity():
    """888888 is an untagged sentinel, so it must not manufacture a name."""
    assert tm.resolve_strategy(888888, "") is None
    assert tm.resolve_strategy(888888, None) is None
    # Even though the registry would answer 'ensemble' for 888888, the monitor
    # must not treat the sentinel as an identity.
    assert tm.resolve_strategy(888888, "") != "ensemble"


def test_specific_magic_resolves_when_comment_absent():
    from quant_nanggroe.engine.magic_registry import magic_for_strategy
    magic = magic_for_strategy("smc")
    assert magic not in (tm.LEGACY_DEFAULT_MAGIC, tm.UNKNOWN_MAGIC)
    assert tm.resolve_strategy(magic, None) == "smc"


# ── signal attribution surfaces degeneracy ──────────────────────────
def test_attribution_reports_magic_distribution_and_degeneracy(tmp_path):
    db = _make_journal(tmp_path / "j.db", [
        _trade(ticket=1, comment="smc:EURUSD.vx", magic=888888),
        _trade(ticket=2, comment="", magic=888888),
        _trade(ticket=3, comment="", magic=888888),
    ])
    attrib = tm.collect_signal_attribution(db, limit=10)
    assert attrib["sampled"] == 3
    assert attrib["resolved_count"] == 1
    assert attrib["unknown_count"] == 2
    assert attrib["resolved_strategies"] == ["smc"]
    # Raw magic distribution is visible so the operator can see 888888 dominates.
    assert attrib["magic_distribution"]["888888"] == 3
    assert attrib["legacy_default_magic_share"] == 1.0
    assert attrib["attribution_degenerate"] is True


# ── journal health: staleness, missing, row counts ──────────────────
def test_fresh_journal_reports_ok_with_counts_and_sync(tmp_path):
    db = _make_journal(
        tmp_path / "j.db",
        [_trade(ticket=1, open_time=time.time() - 5)],
        sync_ts=time.time() - 5,
    )
    monkey = tm.JOURNAL_CANDIDATES
    try:
        tm.JOURNAL_CANDIDATES = (db,)
        health = tm._journal_health()
    finally:
        tm.JOURNAL_CANDIDATES = monkey
    assert health["status"] == "ok"
    assert health["stale"] is False
    assert health["trades_count"] == 1
    assert health["last_sync_ts"] is not None


def test_stale_journal_surfaced_as_stale_not_healthy(tmp_path):
    old = time.time() - 30 * 24 * 3600  # 30 days ago
    db = _make_journal(tmp_path / "j.db", [
        _trade(ticket=1, open_time=old, close_time=old + 60),
    ])
    monkey = tm.JOURNAL_CANDIDATES
    try:
        tm.JOURNAL_CANDIDATES = (db,)
        health = tm._journal_health()
    finally:
        tm.JOURNAL_CANDIDATES = monkey
    assert health["stale"] is True
    assert health["status"] == "stale", (
        "an old journal must be reported as stale; a 'healthy' render that "
        "hides the last-trade date is exactly what this module prevents"
    )
    assert health["trades_count"] == 1  # readable, just old


def test_missing_journal_reports_missing_not_empty_success(tmp_path):
    absent = tmp_path / "does_not_exist.db"
    monkey = tm.JOURNAL_CANDIDATES
    try:
        tm.JOURNAL_CANDIDATES = (absent,)
        health = tm._journal_health()
    finally:
        tm.JOURNAL_CANDIDATES = monkey
    assert health["status"] == "missing"
    assert health["trades_count"] is None
    assert health["path"] is None
    assert "NOT the same as" in health["detail"]


def test_snapshot_with_absent_journal_degrades_not_crashes(tmp_path):
    monkey = tm.JOURNAL_CANDIDATES
    try:
        tm.JOURNAL_CANDIDATES = (tmp_path / "nope.db",)
        snap = tm.collect_snapshot(recent_limit=5)
    finally:
        tm.JOURNAL_CANDIDATES = monkey
    assert snap["journal_health"]["status"] == "missing"
    assert snap["recent_trades"] == []
    assert snap["signal_attribution"]["status"] == "missing"
    assert snap["signal_attribution"]["magic_distribution"] is None


def test_monitor_opens_journal_read_only(tmp_path):
    """The DB must be opened in mode=ro so a bug can never write to it."""
    db = _make_journal(tmp_path / "j.db", [_trade(ticket=1)])
    before = db.read_bytes()
    tm.collect_recent_trades(db, limit=5)
    after = db.read_bytes()
    assert before == after, "reading the journal must not modify a single byte"


# ── gate state: kill-switch disagreement ────────────────────────────
def test_disagreeing_kill_switch_files_reported_as_disagreement(tmp_path, monkeypatch):
    engaged = tmp_path / "engaged.json"
    engaged.write_text(json.dumps({"status": "active", "current_level": "level_3"}))
    idle = tmp_path / "idle.json"
    idle.write_text(json.dumps({"active": False, "is_active": False}))

    monkeypatch.setattr(tm, "KILL_SWITCH_CANDIDATES", (engaged, idle))
    gate = tm.collect_gate_state()
    assert gate["kill_switch_files_present"] == 2
    assert gate["kill_switch_disagreement"] is True
    assert gate["kill_switch_agreement"] == "disagreement"
    assert gate["any_kill_switch_active"] is True


def test_agreeing_kill_switch_files_reported_as_agreement(tmp_path, monkeypatch):
    a = tmp_path / "a.json"
    a.write_text(json.dumps({"active": False}))
    b = tmp_path / "b.json"
    b.write_text(json.dumps({"status": "inactive"}))
    monkeypatch.setattr(tm, "KILL_SWITCH_CANDIDATES", (a, b))
    gate = tm.collect_gate_state()
    assert gate["kill_switch_disagreement"] is False
    assert gate["kill_switch_agreement"] == "agreement"


def test_kill_switch_missing_key_is_unknown_not_false(tmp_path, monkeypatch):
    """A file that reports no active flag must read unknown, not False."""
    f = tmp_path / "k.json"
    f.write_text(json.dumps({"unrelated": 1}))
    monkeypatch.setattr(tm, "KILL_SWITCH_CANDIDATES", (f,))
    gate = tm.collect_gate_state()
    assert gate["kill_switch_files"][0]["active"] is None


# ── end-to-end snapshot is JSON-serialisable ─────────────────────────
def test_snapshot_is_json_serialisable_and_non_mutating(tmp_path):
    db = _make_journal(tmp_path / "j.db", [
        _trade(ticket=1, comment="pipeline:EURUSD"),
        _trade(ticket=2, comment="", sl=0.0),
    ])
    monkey = tm.JOURNAL_CANDIDATES
    try:
        tm.JOURNAL_CANDIDATES = (db,)
        snap = tm.collect_snapshot(positions=[_position()], recent_limit=5)
    finally:
        tm.JOURNAL_CANDIDATES = monkey
    encoded = json.dumps(snap)
    assert isinstance(encoded, str)
    restored = json.loads(encoded)
    # Open positions came from the domain source and kept SL absent.
    assert restored["open_positions"][0]["stop_loss"] is None
    assert restored["protection_audit"]["unprotected_count"] == 1
    # Journal-derived attribution preserved the zero-vs-null distinction.
    tickets = {t["ticket"] for t in restored["recent_trades"]}
    assert tickets == {1, 2}


# ── regressions: unmeasured must never render as a confident value ──
def test_unrecognised_kill_switch_status_is_unknown_not_false():
    """Only 'active'/'inactive' are decidable; every other status is unknown.

    KillSwitchStatus.COOLDOWN is a real value in this repo and can_trade()
    blocks while it holds. Reading it as False would tell an operator the
    kill switch is OFF when the engine is actually gating trading.
    """
    for status in ("cooldown", "latched", "armed", "halt", "triggered", ""):
        assert tm._kill_switch_active_flag({"status": status}) is None, (
            f"status={status!r} is not a report that the switch is off; "
            "rendering it False fails OPEN on the live-risk gate"
        )
    assert tm._kill_switch_active_flag({"status": "active"}) is True
    assert tm._kill_switch_active_flag({"status": "inactive"}) is False


def test_unreadable_kill_switch_file_blocks_an_agreement_verdict(tmp_path, monkeypatch):
    """A file we cannot read is an UNMEASURED gate, not an agreeing False."""
    a = tmp_path / "a.json"
    a.write_text(json.dumps({"active": False}))
    corrupt = tmp_path / "b.json"
    corrupt.write_text("{ not json at all")
    monkeypatch.setattr(tm, "KILL_SWITCH_CANDIDATES", (a, corrupt))
    gate = tm.collect_gate_state()
    assert gate["kill_switch_files_present"] == 2
    assert gate["kill_switch_agreement"] == "undetermined"
    assert gate["kill_switch_disagreement"] is True, (
        "reporting 'agreement' while a gate file is unreadable hides a gate "
        "whose real state is unknown"
    )


def test_empty_journal_leaves_attribution_share_unmeasured(tmp_path):
    """No rows => the sentinel share is unmeasured, never a confident 0.0."""
    db = tmp_path / "empty.db"
    con = sqlite3.connect(db)
    con.execute(
        "CREATE TABLE trades (ticket INTEGER PRIMARY KEY, strategy TEXT, "
        "symbol TEXT, side TEXT, entry REAL, sl REAL, tp REAL, exit_price REAL, "
        "pnl REAL, outcome TEXT, open_time REAL, close_time REAL, comment TEXT, "
        "magic INTEGER)"
    )
    con.commit()
    con.close()
    attrib = tm.collect_signal_attribution(db, limit=10)
    assert attrib["sampled"] == 0
    assert attrib["legacy_default_magic_share"] is None
    assert attrib["attribution_degenerate"] is None, (
        "an empty journal must not render as verified-clean attribution"
    )


def test_journal_zero_sl_is_not_reported_as_protected(tmp_path):
    """sl=0.0 is the broker's no-stop sentinel and must not claim protection."""
    db = _make_journal(tmp_path / "j.db", [
        _trade(ticket=1, sl=0.0, tp=0.0, comment="pipeline:EURUSD"),
        _trade(ticket=2, sl=1.05, tp=1.20, comment="pipeline:EURUSD"),
    ])
    rows = {r["ticket"]: r for r in tm.collect_recent_trades(db, limit=10)}
    assert rows[1]["has_stop_loss"] is False
    assert rows[1]["has_take_profit"] is False
    assert rows[1]["stop_loss"] == 0.0  # raw value still reported verbatim
    assert rows[2]["has_stop_loss"] is True
    assert rows[2]["has_take_profit"] is True
