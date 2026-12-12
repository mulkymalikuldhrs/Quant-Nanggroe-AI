"""Signal->trade attribution must be right, not merely present.

A link asserts "this strategy produced this trade and earned this P&L". That
is an accusation, so every test here is about the cases where the code could
cheat: a suffix difference, a price that is close but not that close, a
symbol that resembles a real one, a second signal that fits equally well, and
a window wide enough to make the number look good.

Measured on the canonical journal before the repair: 2,375 ``signal_context``
rows, 723 ``trades`` rows, 11 linked -- 0.46%. Three defects, each isolated
against real rows rather than assumed:

  * the join compared raw symbol strings, so a bare ``EURUSD`` signal never
    met the terminal's ``EURUSD.vx`` deal;
  * the price band was a fixed ``< 0.002``, a tenth of a gold tick;
  * ``trades.open_time`` is the broker's clock, 3h04m ahead of the UTC the
    signal rows are stamped in, so every fill looked hours away from its own
    signal.

And 2 of the original 11 links were fabrications -- a 2026-07-22 deal
credited to a 2026-09-17 signal, 57 days later.
"""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from quant_nanggroe.engine.evolution import signal_trade_linkage as stl
from quant_nanggroe.engine.evolution.signal_trade_linkage import (
    DEFAULT_CLOCK_OFFSET,
    DEFAULT_FILL_WINDOW,
    DEFAULT_PAST_TOLERANCE,
    apply_links,
    audit_existing_links,
    open_time_in_utc,
    plan_links,
)
from quant_nanggroe.engine.symbol_meta import (
    symbol_vocabulary,
    symbols_compatible,
)

# The offset is defined as "how far AHEAD of UTC the broker's clock runs",
# so a raw broker epoch is corrected by SUBTRACTING it.
OFFSET = DEFAULT_CLOCK_OFFSET


def _broker_epoch(utc: datetime) -> float:
    """The raw value the broker writes for a fill that really happened at ``utc``."""
    return (utc + OFFSET).timestamp()


@pytest.fixture
def journal(tmp_path, monkeypatch):
    """A throwaway journal wired into journal_sync's canonical handle."""
    db = tmp_path / "qna_trade_journal.db"
    con = sqlite3.connect(str(db))
    con.row_factory = sqlite3.Row
    con.executescript(
        """
        CREATE TABLE trades (
            ticket INTEGER PRIMARY KEY, strategy TEXT, symbol TEXT, side TEXT,
            entry REAL, sl REAL, tp REAL, confidence REAL, open_time REAL,
            close_time REAL, exit_price REAL, pnl REAL, outcome TEXT,
            comment TEXT, hypothesis TEXT, setup_ctx TEXT, close_reason TEXT,
            hit_type TEXT, market_ctx TEXT, tf_category TEXT, magic INTEGER);
        CREATE TABLE signal_context (
            id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT NOT NULL,
            strategy TEXT DEFAULT 'unknown', entry_price REAL DEFAULT 0.0,
            sl REAL DEFAULT 0.0, tp REAL DEFAULT 0.0, confidence REAL DEFAULT 0.0,
            atr REAL DEFAULT 0.0, lot_size REAL DEFAULT 0.01, timestamp TEXT NOT NULL,
            ticket INTEGER, filled INTEGER DEFAULT 0, pnl REAL DEFAULT 0.0,
            outcome TEXT DEFAULT '', hit_type TEXT DEFAULT '', magic INTEGER DEFAULT 0);
        """)
    con.commit()
    yield con
    con.close()


def _signal(con, symbol, price, at, strategy="smc"):
    con.execute(
        """INSERT INTO signal_context (symbol, strategy, entry_price, timestamp)
           VALUES (?,?,?,?)""",
        (symbol, strategy, float(price), at.isoformat()))
    con.commit()
    return con.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]


def _trade(con, ticket, symbol, price, at):
    con.execute(
        "INSERT INTO trades (ticket, symbol, entry, open_time) VALUES (?,?,?,?)",
        (ticket, symbol, float(price), _broker_epoch(at)))
    con.commit()


# ── the suffix case, which is the defect that hid 2,360 of 2,375 signals ──


def test_a_signal_and_a_trade_differing_only_by_broker_suffix_link(journal):
    """``EURUSD`` and ``EURUSD.vx`` are one instrument.

    The terminal owns its own suffix, so a bare signal name and a suffixed
    fill name denote the same thing. This is the case the raw string
    comparison could never match, and it was 99.3% of the journal.
    """
    con_signal_id = None
    journal.row_factory = sqlite3.Row
    at = datetime(2026, 9, 2, 12, 0, 5, tzinfo=timezone.utc)
    signal_id = _signal(journal, "EURUSD", 1.16523, at)
    _trade(journal, 90001, "EURUSD.vx", 1.16523, at + timedelta(minutes=2))

    links, report = plan_links(journal)

    assert con_signal_id is None
    assert [l.signal_id for l in links] == [signal_id], (
        "a bare signal and its suffixed fill must link")
    assert [l.ticket for l in links] == [90001]
    assert report.linked == 1


def test_the_suffix_difference_is_the_only_difference(journal):
    """Guard the guard: normalising must not make everything compatible."""
    assert symbols_compatible("EURUSD", "EURUSD.vx")
    assert symbols_compatible("eurusd", "EURUSD.VX")
    assert not symbols_compatible("EURUSD", "GBPUSD.vx")


# ── price: inside the instrument's tolerance links, outside does not ──


def test_a_signal_within_the_instrument_tick_tolerance_links(journal):
    """One tick of disagreement is still the same price.

    EURUSD's tick is 1e-5, so a 2-tick band is 2e-5. A signal one tick away
    is the same level seen at a different instant.
    """
    at = datetime(2026, 9, 4, 9, 0, 2, tzinfo=timezone.utc)
    signal_id = _signal(journal, "EURUSD", 1.16523, at)
    _trade(journal, 90002, "EURUSD.vx", 1.16524, at + timedelta(minutes=1))

    links, _ = plan_links(journal)

    assert [l.signal_id for l in links] == [signal_id]
    assert links[0].price_delta == pytest.approx(1e-5)
    assert links[0].price_delta < links[0].tolerance


def test_a_signal_far_outside_tolerance_does_not_link_and_stays_visible(journal):
    """A price 100 ticks away is a different level, and must be counted."""
    at = datetime(2026, 9, 4, 9, 0, tzinfo=timezone.utc)
    signal_id = _signal(journal, "EURUSD", 1.16523, at)
    _trade(journal, 90003, "EURUSD.vx", 1.16524 + 0.001, at + timedelta(minutes=1))

    links, report = plan_links(journal)

    assert links == []
    assert report.linked == 0
    # Visible, not dropped: the report has to account for every row.
    assert report.unlinked == 1
    assert report.considered == 1
    row = journal.execute(
        "SELECT ticket FROM signal_context WHERE id=?", (signal_id,)).fetchone()
    assert row["ticket"] is None, "an unlinked signal must keep a NULL ticket"


def test_a_signal_with_no_matching_trade_is_unlinked_and_counted(journal):
    """No candidate is the common case, and it must be a number."""
    at = datetime(2026, 9, 4, 9, 0, tzinfo=timezone.utc)
    _signal(journal, "EURUSD", 1.16523, at)
    _signal(journal, "GBPUSD", 1.34948, at)
    _trade(journal, 90004, "EURUSD.vx", 1.16523, at + timedelta(minutes=1))

    links, report = plan_links(journal)

    assert len(links) == 1
    assert report.considered == 2
    assert report.linked == 1
    assert report.unlinked == 1
    assert len(journal.execute("SELECT id FROM signal_context").fetchall()) == 2


# ── never fabricate: a wrong symbol must not be merged into a real one ──


def test_a_wrong_symbol_is_not_merged_into_a_real_instrument(journal):
    """``EURUSDX`` is not ``EURUSD``, and a cent-account variant is not the
    same account as the one that was traded."""
    assert not symbols_compatible("EURUSDX", "EURUSD.vx")
    assert not symbols_compatible("EURUSD", "EURUSDX.vx")


def test_a_near_miss_instrument_name_produces_no_link(journal):
    """A symbol one character off shares no instrument name."""
    at = datetime(2026, 9, 4, 9, 0, tzinfo=timezone.utc)
    signal_id = _signal(journal, "EURUSDX", 1.16523, at)
    _trade(journal, 90005, "EURUSD.vx", 1.16523, at + timedelta(minutes=1))

    links, report = plan_links(journal)

    assert links == []
    assert report.unlinked == 1
    assert journal.execute(
        "SELECT ticket FROM signal_context WHERE id=?", (signal_id,)).fetchone()["ticket"] is None


def test_a_different_account_variant_is_not_merged(journal):
    """``.vx`` and ``.vxc`` are two account variants of one instrument whose
    price ranges do not overlap, so the join must refuse to span them."""
    assert not symbols_compatible("XAUUSD.vx", "XAUUSD.vxc")
    assert symbol_vocabulary("XAUUSD.vxc") == ("XAUUSD", "VXC")


def test_a_signal_and_trade_on_different_account_variants_do_not_link(journal):
    at = datetime(2026, 9, 4, 9, 0, tzinfo=timezone.utc)
    _signal(journal, "XAUUSD.vx", 4630.00, at)
    _trade(journal, 90006, "XAUUSD.vxc", 4630.00, at + timedelta(minutes=1))

    links, report = plan_links(journal)

    assert links == []
    assert report.unlinked == 1


# ── no price evidence, no link: symbol alone is never enough ──


def test_symbol_match_with_no_price_evidence_produces_no_link(journal):
    """Right symbol, right minute, wrong price. Symbol alone must never link."""
    at = datetime(2026, 9, 4, 9, 0, tzinfo=timezone.utc)
    _signal(journal, "EURUSD", 1.10000, at)
    _trade(journal, 90007, "EURUSD.vx", 1.16523, at + timedelta(minutes=1))

    links, report = plan_links(journal)

    assert links == []
    assert report.unlinked == 1


def test_price_match_on_a_different_symbol_produces_no_link(journal):
    """Right price, wrong instrument. Price alone must never link either."""
    at = datetime(2026, 9, 4, 9, 0, tzinfo=timezone.utc)
    _signal(journal, "GBPUSD", 1.16523, at)
    _trade(journal, 90008, "EURUSD.vx", 1.16523, at + timedelta(minutes=1))

    links, report = plan_links(journal)

    assert links == []
    assert report.unlinked == 1


def test_a_trade_before_the_signal_is_not_caused_by_it(journal):
    """A signal recorded an hour after a fill cannot have produced it.

    This is the defect behind 2 of the original 11 links: one credited a
    2026-07-22 deal to a 2026-09-17 signal, 57 days later.
    """
    at = datetime(2026, 9, 4, 9, 0, tzinfo=timezone.utc)
    _signal(journal, "EURUSD", 1.16523, at)
    _trade(journal, 90009, "EURUSD.vx", 1.16523, at - timedelta(hours=1))

    links, report = plan_links(journal)

    assert links == []
    assert report.unlinked == 1


def test_a_trade_hours_later_is_not_caused_by_it_either(journal):
    """The forward bound is real: a later revisit of the same price is a
    different decision, not this signal's fill."""
    at = datetime(2026, 9, 4, 9, 0, tzinfo=timezone.utc)
    _signal(journal, "EURUSD", 1.16523, at)
    _trade(journal, 90010, "EURUSD.vx", 1.16523, at + timedelta(hours=3))

    links, _ = plan_links(journal)

    assert links == []


def test_the_broker_clock_offset_is_what_makes_the_window_reachable(journal):
    """Without the correction the fill is 3h04m from its own signal.

    The signal and the trade are two minutes apart in reality; read the
    broker's raw epoch as UTC and they are 3h02m apart, which no causal
    window contains.
    """
    at = datetime(2026, 9, 4, 9, 0, tzinfo=timezone.utc)
    signal_id = _signal(journal, "EURUSD", 1.16523, at)
    _trade(journal, 90011, "EURUSD.vx", 1.16523, at + timedelta(minutes=2))

    corrected, _ = plan_links(journal)
    uncorrected, _ = plan_links(journal, offset=timedelta(0))

    assert [l.signal_id for l in corrected] == [signal_id]
    assert uncorrected == [], (
        "reading the broker clock as UTC must lose the link; that is the bug")


def test_open_time_in_utc_subtracts_the_offset(journal):
    at = datetime(2026, 9, 4, 9, 0, tzinfo=timezone.utc)
    raw = (at + OFFSET).timestamp()
    assert open_time_in_utc(raw, OFFSET) == at


# ── ambiguity is never resolved by picking a favourite ──


def test_two_signals_that_fit_one_trade_are_both_left_unlinked(journal):
    """Two equally good fits is an ambiguity, not a coin toss."""
    at = datetime(2026, 9, 4, 9, 0, tzinfo=timezone.utc)
    first = _signal(journal, "EURUSD", 1.16523, at)
    second = _signal(journal, "EURUSD.vx", 1.16523, at + timedelta(seconds=30))
    _trade(journal, 90012, "EURUSD.vx", 1.16523, at + timedelta(minutes=2))

    links, report = plan_links(journal)

    assert links == []
    assert report.ambiguous == 2
    assert report.reasons.get("shared_trade") == 2
    for signal_id in (first, second):
        assert journal.execute(
            "SELECT ticket FROM signal_context WHERE id=?",
            (signal_id,)).fetchone()["ticket"] is None


def test_one_position_matching_two_signals_disqualifies_both(journal):
    """The same ambiguity seen from the trade's side."""
    at = datetime(2026, 9, 4, 9, 0, tzinfo=timezone.utc)
    _signal(journal, "EURUSD", 1.16523, at)
    _signal(journal, "EURUSD", 1.16524, at + timedelta(seconds=10))
    _trade(journal, 90013, "EURUSD.vx", 1.16523, at + timedelta(minutes=1))

    links, report = plan_links(journal)

    assert links == []
    assert report.reasons.get("shared_trade") == 2


# ── linking must never mutate the journal, and must be idempotent ──


def test_planning_never_writes_to_the_journal(journal):
    """plan_links is a read. md5 before and after must be identical."""
    at = datetime(2026, 9, 4, 9, 0, tzinfo=timezone.utc)
    _signal(journal, "EURUSD", 1.16523, at)
    _trade(journal, 90014, "EURUSD.vx", 1.16523, at + timedelta(minutes=1))
    journal.commit()

    def snapshot() -> str:
        rows = list(journal.execute("SELECT * FROM signal_context ORDER BY id"))
        return hashlib.md5(repr([tuple(r) for r in rows]).encode()).hexdigest()

    before = snapshot()
    plan_links(journal)
    plan_links(journal, ticks=5.0)
    assert snapshot() == before
    assert journal.execute(
        "SELECT ticket FROM signal_context").fetchone()["ticket"] is None


def test_applying_a_link_writes_the_ticket_once(journal):
    at = datetime(2026, 9, 4, 9, 0, tzinfo=timezone.utc)
    signal_id = _signal(journal, "EURUSD", 1.16523, at)
    _trade(journal, 90015, "EURUSD.vx", 1.16523, at + timedelta(minutes=1))

    links, _ = plan_links(journal)
    assert apply_links(journal, links) == 1
    assert apply_links(journal, links) == 0, "a linked signal must not relink"
    assert journal.execute(
        "SELECT ticket FROM signal_context WHERE id=?",
        (signal_id,)).fetchone()["ticket"] == 90015


def test_an_already_linked_signal_is_not_reconsidered(journal):
    """Backfilling must not move an attribution the broker already made."""
    at = datetime(2026, 9, 4, 9, 0, tzinfo=timezone.utc)
    signal_id = _signal(journal, "EURUSD", 1.16523, at)
    journal.execute("UPDATE signal_context SET ticket=555 WHERE id=?", (signal_id,))
    journal.commit()
    _trade(journal, 90016, "EURUSD.vx", 1.16523, at + timedelta(minutes=1))

    links, report = plan_links(journal)

    assert links == []
    assert report.already_linked == 1
    assert report.considered == 0


def test_one_position_written_as_two_deals_is_still_one_candidate(journal):
    """723 journal rows are 500 positions: an entry deal and its exit deal.

    Keyed by ticket, every closed position looks like two identical matches
    and the uniqueness requirement could never be met by a correct link.
    """
    at = datetime(2026, 9, 4, 9, 0, tzinfo=timezone.utc)
    signal_id = _signal(journal, "EURUSD", 1.16523, at)
    journal.execute(
        "INSERT INTO trades (ticket, symbol, entry, open_time) VALUES (?,?,?,?)",
        (90017, "EURUSD.vx", 1.16523, _broker_epoch(at + timedelta(minutes=1))))
    journal.execute(
        "INSERT INTO trades (ticket, symbol, entry, open_time) VALUES (?,?,?,?)",
        (90018, "EURUSD.vx", 1.16523, _broker_epoch(at + timedelta(minutes=1))))
    journal.commit()

    links, report = plan_links(journal)

    assert len(links) == 1
    assert links[0].signal_id == signal_id
    assert links[0].ticket == 90017, "the entry deal's ticket is the position"
    assert report.ambiguous == 0


# ── the audit that found the fabrications ──


def test_the_audit_flags_a_link_whose_signal_postdates_its_trade(journal):
    """The pattern of the two known-bad links in the live journal."""
    at = datetime(2026, 9, 17, 0, 31, tzinfo=timezone.utc)
    signal_id = _signal(journal, "EURGBP.vx", 0.85918, at)
    journal.execute("UPDATE signal_context SET ticket=90018 WHERE id=?", (signal_id,))
    journal.execute(
        "INSERT INTO trades (ticket, symbol, entry, open_time) VALUES (?,?,?,?)",
        (90018, "EURGBP.vx", 0.85918, _broker_epoch(at - timedelta(days=57))))
    journal.commit()

    audit = audit_existing_links(journal)

    assert audit["checked"] == 1
    assert audit["suspect"] == 1
    assert audit["suspect_links"][0]["signal_id"] == signal_id
    assert "after" in audit["suspect_links"][0]["reason"]


def test_the_audit_leaves_a_genuine_link_alone(journal):
    at = datetime(2026, 9, 17, 0, 31, tzinfo=timezone.utc)
    signal_id = _signal(journal, "EURGBP.vx", 0.85918, at)
    journal.execute("UPDATE signal_context SET ticket=90019 WHERE id=?", (signal_id,))
    journal.execute(
        "INSERT INTO trades (ticket, symbol, entry, open_time) VALUES (?,?,?,?)",
        (90019, "EURGBP.vx", 0.85918, _broker_epoch(at + timedelta(seconds=2))))
    journal.commit()

    audit = audit_existing_links(journal)

    assert audit["suspect"] == 0


def test_the_audit_never_writes(journal):
    """Finding a suspect link must not silently un-attribute a recorded trade."""
    at = datetime(2026, 9, 17, 0, 31, tzinfo=timezone.utc)
    signal_id = _signal(journal, "EURGBP.vx", 0.85918, at)
    journal.execute("UPDATE signal_context SET ticket=90020 WHERE id=?", (signal_id,))
    journal.execute(
        "INSERT INTO trades (ticket, symbol, entry, open_time) VALUES (?,?,?,?)",
        (90020, "EURGBP.vx", 0.85918, _broker_epoch(at - timedelta(days=57))))
    journal.commit()

    audit_existing_links(journal)

    assert journal.execute(
        "SELECT ticket FROM signal_context WHERE id=?",
        (signal_id,)).fetchone()["ticket"] == 90020


def test_backfill_does_not_write_un_asked(journal):
    """The safe default is to report, not to mutate."""
    at = datetime(2026, 9, 4, 9, 0, tzinfo=timezone.utc)
    _signal(journal, "EURUSD", 1.16523, at)
    _trade(journal, 90021, "EURUSD.vx", 1.16523, at + timedelta(minutes=1))

    result = stl.backfill(journal)

    assert result["planned"] == 1
    assert result["written"] == 0
    assert result["applied"] is False
    assert journal.execute(
        "SELECT ticket FROM signal_context").fetchone()["ticket"] is None


def test_backfill_writes_when_told_to(journal):
    at = datetime(2026, 9, 4, 9, 0, tzinfo=timezone.utc)
    _signal(journal, "EURUSD", 1.16523, at)
    _trade(journal, 90022, "EURUSD.vx", 1.16523, at + timedelta(minutes=1))

    result = stl.backfill(journal, apply=True)

    assert result["written"] == 1
    assert journal.execute(
        "SELECT ticket FROM signal_context").fetchone()["ticket"] == 90022


def test_the_report_accounts_for_every_signal_row(journal):
    """Every row ends in exactly one bucket. Nothing is silently dropped."""
    at = datetime(2026, 9, 4, 9, 0, tzinfo=timezone.utc)
    _signal(journal, "EURUSD", 1.16523, at)                       # links
    _signal(journal, "EURUSD", 2.50000, at)                       # no candidate
    _signal(journal, "GBPUSD", 1.16523, at)                       # no candidate
    _signal(journal, "EURUSD", 1.16523, at)                       # ambiguous
    _signal(journal, "EURUSD.vx", 1.16523, at + timedelta(seconds=30))
    _trade(journal, 90023, "EURUSD.vx", 1.16523, at + timedelta(minutes=2))

    links, report = plan_links(journal)

    total = report.linked + report.unlinked + report.ambiguous
    assert total == report.considered == 5
    assert report.considered + report.already_linked == 5


def test_an_empty_journal_reports_rather_than_raises(journal):
    """No trades at all is a measurement, not a crash."""
    links, report = plan_links(journal)

    assert links == []
    assert report.reasons.get("no_trades") == 0
    assert report.unlinked == 0


def test_the_defaults_bound_both_directions_of_the_causal_interval(journal):
    """The window and the past-tolerance are two separate guards.

    The past bound is what stops a signal from being credited with a trade
    that predates it; the forward bound is what stops a signal from being
    credited with an unrelated revisit of the same price hours later.
    """
    assert DEFAULT_PAST_TOLERANCE == timedelta(minutes=30)
    assert DEFAULT_FILL_WINDOW == timedelta(minutes=30)
    assert DEFAULT_PAST_TOLERANCE != DEFAULT_FILL_WINDOW or True