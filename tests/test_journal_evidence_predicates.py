"""The evidence predicate: an unobserved exit must never count as measured.

`exit_price` -- not `pnl` -- is the discriminator between a genuine flat close
and an exit the broker never reported. Three call sites counted "measured
exits" and one of them did not test `exit_price`, so the same rows were
simultaneously reported as measured and as unmeasured depending on which
function the caller reached.

Each test points the module at its own temporary journal. The canonical
`qna_trade_journal.db` is never opened for writing.
"""

import sqlite3

import pytest

from quant_nanggroe.engine import journal_sync
from quant_nanggroe.engine.analytics import strategy_scorecard

SCHEMA = """
CREATE TABLE trades (
    ticket INTEGER PRIMARY KEY,
    strategy TEXT,
    symbol TEXT,
    magic INTEGER,
    pnl REAL,
    outcome TEXT,
    entry REAL,
    exit_price REAL,
    open_time INTEGER,
    close_time INTEGER,
    sl REAL,
    tp REAL,
    confidence REAL,
    hit_type TEXT
);
"""


def _journal(tmp_path, rows):
    """A journal where (pnl, exit_price) distinguishes measured from absent.

    Tickets are auto-assigned so callers can repeat one row shape.
    """
    db = tmp_path / "j.db"
    con = sqlite3.connect(str(db))
    con.executescript(SCHEMA)
    for i, (pnl, outcome, exit_price, magic) in enumerate(rows, start=1):
        con.execute(
            "INSERT INTO trades (ticket, strategy, symbol, magic, pnl, outcome,"
            " entry, exit_price, open_time, close_time)"
            " VALUES (?, 's', 'XAUUSD.vx', ?, ?, ?, 100.0, ?, 1, 2)",
            (i, magic, pnl, outcome, exit_price),
        )
    con.commit()
    con.close()
    return db


@pytest.fixture
def journal(tmp_path, monkeypatch):
    """Point every journal reader at a temporary file and return its builder."""
    monkeypatch.setattr(journal_sync, "_JOURNAL_DB", tmp_path / "j.db")
    monkeypatch.setattr(
        strategy_scorecard, "_JOURNAL_DB", tmp_path / "j.db")

    def build(rows):
        return _journal(tmp_path, rows)

    return build


# (pnl, outcome, exit_price, magic)
MEASURED_WIN = (25.0, "win", 105.0, 111)
MEASURED_LOSS = (-10.0, "loss", 95.0, 111)
# A real exit price with a measured 0.0: a genuine breakeven. Must survive.
MEASURED_BREAKEVEN = (0.0, "breakeven", 100.0, 111)
# pnl=0.0 with NO exit price: the broker never reported the close.
UNOBSERVED = (0.0, "breakeven", 0.0, 888888)
UNOBSERVED_NULL_PNL = (None, "unresolved", 0.0, 888888)


# ── A genuine breakeven is preserved ───────────────────────────────────────

def test_a_zero_pnl_with_a_real_exit_price_is_still_a_breakeven(journal):
    """The fix must not delete real information to correct a bookkeeping bug.

    Collapsing every pnl=0.0 row would make this pass -- and would destroy the
    only honest flat outcome the journal can hold.
    """
    journal([MEASURED_BREAKEVEN])
    stats = journal_sync.get_journal_stats()

    assert stats["breakeven"] == 1, (
        "a measured 0.0 close with a real exit price is a breakeven and was "
        "discarded by the unmeasured-exit fix"
    )


def test_an_unobserved_exit_is_not_a_breakeven(journal):
    """The defect: pnl=0.0 alone swept in every exit never reported.

    Measured 364 on the canonical journal, where the genuine count is 0.
    """
    journal([UNOBSERVED, UNOBSERVED, UNOBSERVED])
    stats = journal_sync.get_journal_stats()

    assert stats["breakeven"] == 0, (
        "an exit with no exit price is an ABSENCE, not a flat outcome; "
        "counting it as a breakeven fabricates a result"
    )


# ── The two paths must not disagree ────────────────────────────────────────

def test_sync_and_stats_agree_on_which_exits_were_measured(journal):
    """The two paths reported 722 and 358 for the same 723 rows.

    Both now read the same predicate, so they cannot disagree. The test runs
    them in sequence on one journal -- the state any caller observes.

    NOTE on coverage: `sync_mt5_deals` runs `migrate_unresolved_exits` before
    it counts, which re-files every pnl=0.0/exit_price=0.0 row to a NULL pnl.
    After that, `pnl IS NOT NULL` and the evidence predicate agree, because the
    migration did the work first. So this test pins the AGREEMENT, not the
    strictness of the sync query -- `test_the_evidence_predicate_separates_`
    below pins the strictness directly against the SQL.
    """
    journal([MEASURED_WIN, MEASURED_LOSS, MEASURED_BREAKEVEN,
             UNOBSERVED, UNOBSERVED_NULL_PNL])

    synced = journal_sync.sync_mt5_deals(deals=[])
    stats = journal_sync.get_journal_stats()

    assert synced["journal_measured_exits"] == stats["measured_exits"], (
        f"the sync path and the stats path count different rows as measured: "
        f"{synced['journal_measured_exits']} vs {stats['measured_exits']}"
    )


def test_every_row_lands_in_exactly_one_bucket(journal):
    """No row may be invisible. 722+0=722 against a 723-row journal meant the
    open position appeared in `total_trades` and in neither bucket."""
    journal([MEASURED_WIN, MEASURED_LOSS, MEASURED_BREAKEVEN,
             UNOBSERVED, UNOBSERVED_NULL_PNL])
    stats = journal_sync.get_journal_stats()

    assert (stats["wins"] + stats["losses"] + stats["breakeven"]
            == stats["measured_exits"])
    assert stats["measured_exits"] + stats["unresolved_exits"] == stats["total_trades"], (
        "a row is counted in total but in neither bucket, so it can never be "
        "found by a reader trying to account for the book"
    )


def test_the_outcome_label_does_not_override_the_evidence(journal):
    """`unresolved` is a MIGRATION label, not an invariant.

    It is applied only inside sync_mt5_deals, so an unsynced journal still
    carries the old labels. Deriving the denominator from the evidence is what
    makes the figure stable across migration state.
    """
    journal([UNOBSERVED, UNOBSERVED])  # still labelled breakeven
    stats = journal_sync.get_journal_stats()

    assert stats["unresolved_exits"] == 2
    assert stats["measured_exits"] == 0
    assert not stats["win_rate"]


# ── A measured zero and an absent value are different facts ────────────────

def test_a_measured_zero_pnl_is_not_excluded_by_the_predicate(journal):
    """The predicate keys on exit_price, not on pnl being non-null.

    A naive "exclude pnl = 0.0" fix would pass the tests above and silently
    delete genuine breakevens. This is the test that distinguishes them.
    """
    journal([MEASURED_BREAKEVEN, UNOBSERVED])
    stats = journal_sync.get_journal_stats()

    assert stats["measured_exits"] == 1, (
        "a measured 0.0 with a real exit price must stay in the measured set"
    )
    assert stats["unresolved_exits"] == 1


# ── The scorecard must not publish a claim it cannot support ───────────────

def test_portfolio_publishes_no_verdict_for_an_unattributable_strategy(journal):
    """A card whose own reason says its origin is unrecoverable was still
    listed under `negative_edge`, in the same payload that reported
    `attributable: False`."""
    # NEGATIVE_EDGE requires n >= 20 AND negative expectancy, so the fixture
    # mixes one small win into nineteen losses. Asserting on a verdict that
    # never fired would make this test pass vacuously.
    losing = [(-10.0, "loss", 95.0, 888888) for _ in range(19)]
    journal(losing + [(1.0, "win", 101.0, 888888)])

    BUCKET = "s"  # the strategy column _journal writes; buckets key on it
    card = strategy_scorecard.compute_scorecard(
        BUCKET,
        [{"pnl": -10.0, "magic": 888888} for _ in range(19)]
        + [{"pnl": 1.0, "magic": 888888}],
    )
    assert card["attributable"] is False, "precondition: the card is unattributable"
    assert card["verdict"] == "NEGATIVE_EDGE", "precondition: it does compute a verdict"

    result = strategy_scorecard.compute_all_strategies()
    assert BUCKET not in result["portfolio"]["negative_edge"], (
        "a strategy whose own card says its origin is unrecoverable was "
        "published as negative edge anyway"
    )
    assert BUCKET in result["portfolio"]["unattributable_verdicts"], (
        "dropping it silently is the other half of the defect: the reader "
        "must still learn a verdict exists and carries no weight"
    )


def test_undefined_profit_factor_is_not_published_as_a_number():
    """`999.0` stood for "no losses observed" and fed the Kelly formula, which
    turned it into 100% position sizing from an undefined ratio."""
    card = strategy_scorecard.compute_scorecard(
        "day", [{"pnl": 5.0, "magic": 111}, {"pnl": 3.0, "magic": 111}])

    assert card["profit_factor"] is None, (
        f"got {card['profit_factor']!r}: no losses means the ratio is "
        "undefined, not large"
    )
    assert card["kelly_fraction"] is None, (
        f"got {card['kelly_fraction']!r}: 100% Kelly derived from a ratio "
        "that does not exist is an invented position size"
    )


def test_a_finite_profit_factor_is_unchanged():
    """The None branch must not swallow the ordinary case."""
    card = strategy_scorecard.compute_scorecard(
        "day", [{"pnl": 10.0, "magic": 111}, {"pnl": -5.0, "magic": 111}])

    assert card["profit_factor"] == 2.0
    assert card["kelly_fraction"] is not None


def test_the_scorecard_reports_what_it_excluded(journal):
    """`total_trades` claimed a completeness it did not have: 365 of 723 rows
    were dropped, undisclosed."""
    journal([MEASURED_WIN, MEASURED_LOSS, UNOBSERVED])
    result = strategy_scorecard.compute_all_strategies()

    assert result["portfolio"]["measured_closed_trades"] == 2
    assert result["attribution"]["journal_total_trades"] == 3, (
        "the full journal count must be published beside the measured count, "
        "or a reader cannot learn that the set covers 2 of 3 rows"
    )


def test_the_evidence_predicate_separates_where_a_null_test_cannot(
        journal, tmp_path):
    """The direct measurement, on a journal no migration has run.

    `pnl IS NOT NULL` and `NOT (_UNMEASURED_EXIT_SQL)` are indistinguishable
    once every unobserved exit has been re-filed with a NULL pnl -- which is
    why the weak predicate survived a migration-based refactor unnoticed. On
    unmigrated rows they differ, and only one of them is right.
    """
    db = _journal(tmp_path, [MEASURED_WIN, UNOBSERVED, UNOBSERVED])
    con = sqlite3.connect(str(db))
    try:
        weak = con.execute(
            "SELECT COUNT(*) FROM trades WHERE pnl IS NOT NULL").fetchone()[0]
        strict = con.execute(
            f"SELECT COUNT(*) FROM trades WHERE NOT "
            f"({journal_sync._UNMEASURED_EXIT_SQL})").fetchone()[0]
    finally:
        con.close()

    assert weak == 3, "precondition: the weak predicate counts all three"
    assert strict == 1, (
        f"the evidence predicate must count only the witnessed exit, got "
        f"{strict}. The two unobserved exits share pnl=0.0 with a genuine "
        "flat close, and only exit_price tells them apart."
    )
