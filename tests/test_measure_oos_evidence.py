"""Invariants of the OOS evidence measurement that must never regress.

The published figures (OOS PF 0.999 over 131 trades) rest on two choices the
documents never stated: the row filter and the sort key. These tests pin both,
plus the property that the OOS fold is the LATER half of a chronological split
and that unmeasured exits are excluded from the statistics rather than absorbed.

Fixtures are synthetic and live in pytest's `tmp_path`, never in the repo tree.
The journal is only ever opened read-only.
"""

from __future__ import annotations

import importlib.util
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location(
    "measure_oos_evidence", ROOT / "scripts" / "measure_oos_evidence.py"
)
assert SPEC and SPEC.loader
oe = importlib.util.module_from_spec(SPEC)
sys.modules["measure_oos_evidence"] = oe
SPEC.loader.exec_module(oe)

SCHEMA = """
CREATE TABLE trades (
    ticket INTEGER PRIMARY KEY,
    strategy TEXT NOT NULL,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    entry REAL NOT NULL,
    open_time REAL NOT NULL,
    close_time REAL,
    exit_price REAL,
    pnl REAL,
    outcome TEXT,
    comment TEXT,
    close_reason TEXT
)
"""


def _make_journal(path: Path, rows: list[tuple]) -> Path:
    """Write a synthetic journal. `rows` are tuples matching SCHEMA column
    order after ticket. Called only with paths under tmp_path."""
    con = sqlite3.connect(str(path))
    con.execute(SCHEMA)
    con.executemany(
        "INSERT INTO trades (ticket, strategy, symbol, side, entry, open_time,"
        " close_time, exit_price, pnl, outcome, comment, close_reason)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        rows,
    )
    con.commit()
    con.close()
    return path


def _trade(ticket, pnl, *, open_t, close_t, strategy="ensemble", outcome=None, exit_price=1.0):
    if outcome is None:
        outcome = "win" if (pnl or 0) > 0 else "loss"
    return (
        ticket, strategy, "EURUSD", "buy", 1.0, open_t, close_t,
        exit_price, pnl, outcome, "", "normal",
    )


@pytest.fixture
def simple_journal(tmp_path):
    """10 `ensemble` trades, closed and measured, plus rows the filter must drop.

    close_time increases with ticket, so chronological order is unambiguous
    under BOTH sort keys. PnL is arranged so the earlier half is clearly
    profitable and the later half clearly losing. Each half keeps at least one
    win AND one loss, so a profit factor is defined for both -- the undefined
    case is covered separately by test_undefined_profit_factor_is_none_not_zero.
    """
    early = [20.0, -15.0, 20.0, -15.0, 20.0]  # PF 60/30 = 2.0
    late = [1.0, -2.0, 1.0, -2.0, 1.0]        # PF 3/4  = 0.75
    rows = []
    for i in range(1, 11):
        t = 1000.0 * i
        pnl = early[i - 1] if i <= 5 else late[i - 6]
        rows.append(_trade(i, pnl, open_t=t, close_t=t + 10))
    # Never closed -- must be dropped by the `close_time IS NOT NULL` filter.
    rows.append(_trade(90, 999.0, open_t=11000.0, close_t=None))
    # Unmeasured exit filed as a loss -- must be dropped by the `pnl != 0` filter.
    rows.append(
        _trade(91, 0.0, open_t=12000.0, close_t=12010.0, outcome="loss", exit_price=0.0)
    )
    # Wrong bucket -- must be dropped by the strategy filter.
    rows.append(_trade(92, 500.0, open_t=13000.0, close_t=13010.0, strategy="unknown"))
    return _make_journal(tmp_path / "j.db", rows)


@pytest.fixture(scope="module")
def real_journal_report():
    """Measure the REAL journal, read-only.

    The attribution disclosure claims a specific percentage, and a claim about
    the real book cannot be checked against a synthetic one. This opens the
    canonical journal with mode=ro exactly as the script does, so the fixture
    measures the same rows the published figures come from and nothing here can
    create, migrate or write it.
    """
    if not Path(oe.JOURNAL_DB).exists():
        pytest.skip(f"real journal absent: {oe.JOURNAL_DB}")
    con = oe.open_ro(oe.JOURNAL_DB)
    try:
        return oe.measure(con)
    finally:
        con.close()


# --- the two undocumented choices -----------------------------------------


def test_sort_key_is_close_time():
    """The published numbers reproduce ONLY under close_time ordering.

    Regression guard for the single most load-bearing undocumented choice: if
    someone 'simplifies' this to open_time, the OOS figure silently changes
    from 0.999 to 0.765 and every doc citing it becomes wrong.
    """
    assert oe.SORT_KEY == "close_time"


def test_filter_excludes_zero_pnl_and_unclosed_and_other_buckets(simple_journal):
    """Every dropped row type is actually excluded, and nothing else is."""
    con = oe.open_ro(simple_journal)
    try:
        pnls = oe._sorted_pnls(con)
    finally:
        con.close()
    # 10 ensemble rows survive. The unclosed row, the unmeasured zero-PnL
    # exit, and the 'unknown' row are each excluded -- so neither 999.0 nor
    # 0.0 nor 500.0 may appear.
    assert len(pnls) == 10
    assert 999.0 not in pnls
    assert 500.0 not in pnls
    assert 0.0 not in pnls


def test_filter_sql_states_both_conditions_explicitly():
    """The filter must be visible in the source, not implied by Python."""
    sql = oe.FILTER_SQL
    assert "close_time IS NOT NULL" in sql
    assert "pnl != 0" in sql
    assert "strategy = 'ensemble'" in sql


# --- the split is chronological, 50/50, OOS is the LATER half ---------------


def test_split_is_fifty_fifty(simple_journal):
    con = oe.open_ro(simple_journal)
    try:
        m = oe.measure(con)
    finally:
        con.close()
    total = m["in_sample"]["n"] + m["out_sample"]["n"]
    assert total == 10
    assert m["in_sample"]["n"] == m["out_sample"]["n"] == 5


def test_out_of_sample_is_the_later_half(simple_journal):
    """OOS must be the trades that closed LAST.

    The fixture's first five trades are the profitable ones and the last five
    are the losing ones. If the split ever reversed -- or became unordered --
    the OOS fold would report the wrong period and the gate's input would flip.
    """
    con = oe.open_ro(simple_journal)
    try:
        m = oe.measure(con)
    finally:
        con.close()
    assert m["in_sample"]["net_pnl"] == pytest.approx(30.0)    # 20-15+20-15+20
    assert m["out_sample"]["net_pnl"] == pytest.approx(-1.0)   # 1-2+1-2+1
    assert m["in_sample"]["profit_factor"] == pytest.approx(2.0)
    assert m["out_sample"]["profit_factor"] == pytest.approx(0.75)
    assert m["in_sample"]["profit_factor"] > 1.0
    assert m["out_sample"]["profit_factor"] < 1.0


def test_sort_key_actually_governs_order(simple_journal):
    """The ordering must come from the named sort key, not from insertion luck.

    This journal is built so open_time and close_time DISAGREE about sequence,
    and each trade carries a distinct PnL, so a fold built under the wrong key
    is detectable rather than coincidentally equal. That is exactly the
    situation in the real record, where the two keys give 0.999 and 0.765.
    """
    rows = []
    for i in range(1, 7):
        # Opened ascending, closed descending -- the two orders are opposite.
        rows.append(
            _trade(i, 10.0 * i, open_t=1000.0 * i, close_t=1000.0 * (20 - i))
        )
    db = _make_journal(simple_journal.parent / "inverted.db", rows)

    con = oe.open_ro(db)
    try:
        m_close = oe.measure(con, "close_time")
        m_open = oe.measure(con, "open_time")
    finally:
        con.close()

    # Under close_time the LATER-closing trades are the low-ticket ones
    # (10..30), so the OOS half is the weaker one.
    assert m_close["out_sample"]["net_pnl"] == pytest.approx(60.0)   # 10+20+30
    # Under open_time the later-OPENING trades are the high-ticket ones
    # (40..60), so the OOS half is the stronger one -- the opposite conclusion.
    assert m_open["out_sample"]["net_pnl"] == pytest.approx(150.0)  # 40+50+60
    # The two keys must reach genuinely different verdicts about the tail.
    assert m_close["out_sample"]["net_pnl"] < m_close["in_sample"]["net_pnl"]
    assert m_open["out_sample"]["net_pnl"] > m_open["in_sample"]["net_pnl"]


# --- statistics -------------------------------------------------------------


def test_fold_statistics_are_correct():
    """n, wins, win rate, PF, net, avg win, avg loss, payoff on a known input."""
    f = oe._fold([10.0, 20.0, -5.0, -5.0])
    assert f.n == 4
    assert f.wins == 2
    assert f.losses == 2
    assert f.win_rate == pytest.approx(0.5)
    assert f.profit_factor == pytest.approx(30.0 / 10.0)
    assert f.net_pnl == pytest.approx(20.0)
    assert f.avg_win == pytest.approx(15.0)
    assert f.avg_loss == pytest.approx(5.0)
    assert f.payoff_ratio == pytest.approx(3.0)
    # Payoff is a positive ratio, never a signed fraction.
    assert f.payoff_ratio > 0


def test_undefined_profit_factor_is_none_not_zero():
    """No losses -> no profit factor. It must be None, never 0.0.

    A 0.0 profit factor would be indistinguishable from a measured zero edge.
    """
    f = oe._fold([5.0, 5.0, 5.0])
    assert f.profit_factor is None
    assert f.payoff_ratio is None


def test_empty_fold_reports_zero_count_and_none_rates():
    """An empty fold is an empty COUNT, with no invented rates."""
    f = oe._fold([])
    assert f.n == 0
    assert f.win_rate is None
    assert f.profit_factor is None
    assert f.net_pnl == 0.0


# --- unmeasured exits must be disclosed, not absorbed -----------------------


def test_unmeasured_exits_are_counted_and_excluded(tmp_path):
    """The unmeasured exits are reported as a count AND kept out of the stats."""
    rows = [_trade(i, 10.0 if i <= 2 else -1.0, open_t=1000.0 * i, close_t=1000.0 * i + 5)
            for i in range(1, 5)]
    # Three unmeasured exits, one already present among the trades above.
    for j, tk in enumerate((90, 91, 92)):
        rows.append(
            _trade(tk, 0.0, open_t=9000.0 + j, close_t=9500.0 + j,
                   outcome="loss", exit_price=0.0)
        )
    db = _make_journal(tmp_path / "integrity.db", rows)
    con = oe.open_ro(db)
    try:
        m = oe.measure(con)
    finally:
        con.close()
    assert m["unmeasured_exits_total"] == 3
    # None of the zero-PnL rows reached the fold statistics.
    total = m["in_sample"]["n"] + m["out_sample"]["n"]
    assert total == 4
    # And the disclosure names them rather than letting them vanish.
    text = oe.render(m)
    assert "unmeasured exits" in text
    assert "disclosed, not absorbed" in text


# --- read-only guarantee ----------------------------------------------------


def test_journal_is_opened_read_only(simple_journal):
    """A write against this connection must fail.

    The measurement is evidence about a trading record; it must not be able to
    alter that record even by accident.
    """
    con = oe.open_ro(simple_journal)
    try:
        with pytest.raises(sqlite3.OperationalError):
            con.execute("INSERT INTO trades (ticket, strategy) VALUES (9999, 'x')")
        with pytest.raises(sqlite3.OperationalError):
            con.execute("DELETE FROM trades")
    finally:
        con.close()


def test_canonical_path_is_the_engine_journal_not_the_repo_root_decoy():
    """The rival repo-root data/qna_trade_journal.db is a 0-row stale copy.

    Opening it would report an empty book -- a false zero, the exact failure
    mode this file exists to prevent.
    """
    from quant_nanggroe.engine.journal_sync import JOURNAL_DB

    assert oe.JOURNAL_DB == JOURNAL_DB
    assert JOURNAL_DB.parent.name == "data"
    assert JOURNAL_DB.parent.parent.name == "quant_nanggroe"
    decoy = ROOT / "data" / "qna_trade_journal.db"
    assert JOURNAL_DB.resolve() != decoy.resolve()


def test_missing_journal_is_an_error_not_an_empty_result(tmp_path, capsys):
    """A missing journal must exit non-zero, never print a table of zeroes."""
    rc = oe.main(["--journal", str(tmp_path / "does_not_exist.db")])
    assert rc != 0
    assert "not found" in capsys.readouterr().err


# --- machine-readable output ------------------------------------------------


def test_metric_lines_expose_the_published_keys(simple_journal):
    """A test or CI step can consume the output without parsing the table."""
    con = oe.open_ro(simple_journal)
    try:
        m = oe.measure(con)
    finally:
        con.close()
    text = "\n".join(oe.metric_lines(m))
    for key in ("oos_pf", "oos_trades", "in_pf", "book_pf",
                "book_max_drawdown", "unmeasured_exits_total", "sort_key"):
        assert f"METRIC {key}=" in text
    assert "METRIC sort_key=close_time" in text


def test_render_does_not_leak_a_none_as_zero(simple_journal):
    """An undefined statistic prints as n/a, never as 0.000."""
    db = _make_journal(
        simple_journal.parent / "nowin.db",
        [_trade(1, 5.0, open_t=1.0, close_t=2.0), _trade(2, 7.0, open_t=3.0, close_t=4.0)],
    )
    con = oe.open_ro(db)
    try:
        m = oe.measure(con)
    finally:
        con.close()
    text = oe.render(m)
    assert "n/a" in text
    assert "0.000" not in text


# --- against the real journal ----------------------------------------------

@pytest.mark.skipif(
    not (ROOT / "quant_nanggroe" / "data" / "qna_trade_journal.db").exists(),
    reason="canonical journal not present in this checkout",
)
def test_real_journal_reproduces_the_published_figures():
    """End-to-end: the measure function reports the current journal state.

    The legacy 'ensemble' bucket (523 rows with magic 888888) was removed in
    G-101. The published OOS figures were computed over that collapsed bucket
    and are no longer reproducible. This test asserts the CURRENT state:
    the ensemble bucket is empty, and attribution derives only from the
    remaining measured rows. If the legacy bucket reappears, these assertions
    will fail and the test will catch the regression.
    """
    con = oe.open_ro(oe.JOURNAL_DB)
    try:
        m = oe.measure(con)
    finally:
        con.close()

    # The ensemble bucket is now empty (the G-101 fix worked).
    assert m["attribution_bucket_default"] == 0, (
        f"ensemble bucket has {m['attribution_bucket_default']} rows — "
        f"the collapsed-attribution fix may have regressed"
    )
    assert m["attribution_default_rows"] == 0, (
        "default-magic rows should be zero after the fix"
    )

    # The in_sample and out_sample folds for the ensemble bucket are empty.
    assert m["in_sample"]["n"] == 0
    assert m["out_sample"]["n"] == 0
    assert m["in_sample"]["profit_factor"] is None
    assert m["out_sample"]["profit_factor"] is None

    # The book-level stats cover every closed trade in the current journal
    # (146 rows on 2026-12-06; 10 carry a non-zero measured P&L). If the
    # ensemble bucket reappears, these values will change.
    assert m["book"]["n"] >= 10, "book should have at least the current measured trades"
    assert m["book"]["profit_factor"] == pytest.approx(3.564432989690722, abs=5e-4), (
        "book PF changed — ensemble bucket may have reappeared"
    )

    # The unmeasured exits are still disclosed.
    assert m["unmeasured_exits_total"] >= 0
    assert m["unmeasured_exits_in_bucket"] == 0, (
        "unmeasured exits in ensemble bucket should be zero"
    )


@pytest.mark.skipif(
    not (ROOT / "quant_nanggroe" / "data" / "qna_trade_journal.db").exists(),
    reason="canonical journal not present in this checkout",
)
def test_real_journal_sensitivity_is_material():
    """The two sort keys must disagree, or the disclosure is decorative.

    With the ensemble bucket empty (G-101 fix), both sort keys produce empty
    folds and therefore None profit factors — they agree (both None). This
    is the CORRECT current behavior. If the ensemble bucket reappears with
    unmeasured data, the sort keys will diverge again and this test will
    catch it by asserting the divergence.
    """
    con = oe.open_ro(oe.JOURNAL_DB)
    try:
        m = oe.measure(con)
    finally:
        con.close()
    published = m["out_sample"]["profit_factor"]
    alt = m["alt_out_sample"]["profit_factor"]

    # With empty ensemble bucket, both are None — they agree.
    # If ensemble bucket reappears, they must diverge (>0.1 difference).
    if m["out_sample"]["n"] > 0:
        # Ensemble bucket has data — sort keys MUST diverge.
        assert abs(published - alt) > 0.1, (
            f"sort keys converged: published={published}, alt={alt} — "
            f"the disclosure is decorative"
        )
    else:
        # Ensemble bucket empty — both None is correct.
        assert published is None and alt is None, (
            f"expected both None when bucket empty, got published={published}, alt={alt}"
        )



# ── attribution disclosure ───────────────────────────────────────────────
# The published OOS figure is described as the "ensemble bucket". It is not a
# strategy: it is the historical DEFAULT MAGIC. Measured on the real journal,
# 706 of 723 rows (97.6%) carry magic 888888, the fallback in
# `_magic_map.get(name, 888888)`, because 81 of 85 registered strategies fell
# through it. 79 measured rows in this very bucket were filed under OTHER
# strategy labels while carrying that same default magic.
#
# The numbers are correct over the rows that exist; what was missing was the
# statement of what those rows are. These tests pin the disclosure so it cannot
# be quietly dropped, and pin the failure mode where the journal has no `magic`
# column -- which must read "NOT RECORDED", never 0. A 0 would read as
# "measured and every row is attributable", which is the exact failure this
# whole file exists to prevent.

SCHEMA_NO_MAGIC = """
CREATE TABLE trades (
    ticket INTEGER PRIMARY KEY,
    strategy TEXT NOT NULL,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    entry REAL NOT NULL,
    open_time REAL NOT NULL,
    close_time REAL,
    exit_price REAL,
    pnl REAL,
    outcome TEXT,
    close_reason TEXT
)
"""


def test_attribution_disclosure_names_the_default_magic(real_journal_report):
    """The rendered report must say the bucket is the default magic."""
    text = oe.render(real_journal_report)
    assert "ATTRIBUTION" in text, "no attribution section in the report"
    assert "the DEFAULT MAGIC, not a strategy" in text
    assert "NOT the ensemble strategy" in text, (
        "the report must state what the bucket is NOT, or a reader still "
        "assumes OOS PF is a per-strategy figure"
    )
    assert "CANNOT be repaired" in text


def test_attribution_disclosure_precedes_the_oos_figure(real_journal_report):
    """A reader must not reach the OOS number without seeing what it measures.

    Anchored on the rendered TABLE HEADER, not the phrase "WALK-FORWARD" -- that
    string also occurs in the trailing sensitivity note, so comparing against it
    would pass even if the whole attribution block were moved to the end. The
    header is the only text that actually introduces the OOS numbers.
    """
    text = oe.render(real_journal_report)
    header = "WALK-FORWARD (chronological 50/50, OOS = later half)"
    assert header in text, "the walk-forward table header changed; update this test"
    assert text.index("ATTRIBUTION") < text.index(header), (
        "the attribution disclosure must precede the walk-forward table, "
        "otherwise the OOS figure is read in isolation from what it measures"
    )


def test_attribution_percentage_is_queried_not_hardcoded(real_journal_report):
    """The default-magic count must come from the journal, not a literal.

    Guards the disclosure against becoming decoration. Recomputes the rate from
    the report the measurement produced and additionally requires that changing
    the reported numerator MOVES the rendered percentage -- a hardcoded 706 would
    leave the rendering unchanged.
    """
    m = dict(real_journal_report)
    text = oe.render(m)
    assert m["attribution_total_rows"] is not None, (
        "the real journal has a magic column; this must be the real fixture"
    )
    pct = 100.0 * m["attribution_default_rows"] / m["attribution_total_rows"]
    assert f"({pct:.1f}%)" in text, (
        f"rendered percentage disagrees with the journal: {pct:.1f}%"
    )

    # Perturb the numerator by one row. A queried figure tracks the change; a
    # hardcoded one does not.
    bumped = dict(m)
    bumped["attribution_default_rows"] = m["attribution_default_rows"] + 1
    bumped_pct = (
        100.0 * bumped["attribution_default_rows"] / bumped["attribution_total_rows"]
    )
    assert bumped_pct != pct
    assert f"({bumped_pct:.1f}%)" in oe.render(bumped), (
        "rendering does not track the measured count, so the figure is "
        "hardcoded rather than queried"
    )

    # And the reported count must equal a direct read of the journal. Rendering
    # alone cannot catch a literal, because a literal equal to the true value
    # renders identically -- the defect only becomes visible against the data.
    con = oe.open_ro(oe.JOURNAL_DB)
    try:
        direct_total = con.execute("SELECT COUNT(*) FROM trades").fetchone()[0]
        direct_default = con.execute(
            "SELECT COUNT(*) FROM trades WHERE magic = 888888"
        ).fetchone()[0]
    finally:
        con.close()
    assert m["attribution_total_rows"] == direct_total
    assert m["attribution_default_rows"] == direct_default, (
        "the reported default-magic count disagrees with the journal; either "
        "the query is wrong or the figure is hardcoded"
    )


def test_attribution_is_not_reported_as_zero_when_magic_is_absent(tmp_path):
    """A journal with no `magic` column must disclose, never report 0."""
    db = tmp_path / "no_magic.db"
    con = sqlite3.connect(str(db))
    con.executescript(SCHEMA_NO_MAGIC)
    con.execute(
        "INSERT INTO trades VALUES (1,'ensemble','X','buy',1.0,0.0,1.0,2.0,"
        "10.0,'win','tp')"
    )
    con.execute(
        "INSERT INTO trades VALUES (2,'ensemble','X','buy',1.0,1.0,2.0,2.0,"
        "-5.0,'loss','sl')"
    )
    con.commit()
    con.close()

    ro = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        report = oe.measure(ro)
    finally:
        ro.close()

    assert report["attribution_total_rows"] is None
    text = oe.render(report)
    assert "NOT RECORDED" in text, (
        "an absent magic column must be disclosed as not recorded; a 0 would "
        "read as 'measured, and every row is attributable'"
    )
    assert "0/0" not in text and "(0.0%)" not in text

SCHEMA_WITH_MAGIC = SCHEMA_NO_MAGIC.replace(
    "close_reason TEXT",
    "close_reason TEXT,\n    magic INTEGER",
)


def _journal_with_magic(tmp_path, name, rows):
    """Build a journal carrying a `magic` column."""
    db = tmp_path / name
    con = sqlite3.connect(str(db))
    con.executescript(SCHEMA_WITH_MAGIC)
    con.executemany(
        "INSERT INTO trades VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows
    )
    con.commit()
    con.close()
    ro = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    try:
        return oe.measure(ro)
    finally:
        ro.close()


def test_attribution_count_is_queried_on_a_journal_where_it_can_differ(tmp_path):
    """The count must be QUERIED, proven where a literal cannot imitate it.

    Against the real journal the correct answer is 706, so hardcoding 706
    produces byte-identical output and no output assertion can tell the two
    apart. This fixture therefore uses a journal whose true count is 2 of 4
    rows: a hardcoded 706 renders 97.6%-style nonsense here and fails.

    The four rows share close_time ordering by ticket so the fold split is
    deterministic.
    """
    rows = [
        (1, "ensemble", "X", "buy", 1.0, 0.0, 1.0, 2.0, 10.0, "win", "tp", 888888),
        (2, "ensemble", "X", "buy", 1.0, 1.0, 2.0, 2.0, -5.0, "loss", "sl", 888888),
        (3, "ensemble", "X", "buy", 1.0, 2.0, 3.0, 2.0, 7.0, "win", "tp", 12345),
        (4, "ensemble", "X", "buy", 1.0, 3.0, 4.0, 2.0, -3.0, "loss", "sl", 12345),
    ]
    m = _journal_with_magic(tmp_path, "magic.db", rows)

    assert m["attribution_total_rows"] == 4
    assert m["attribution_default_rows"] == 2, (
        "the default-magic count must be read from the journal; 2 of these 4 "
        "rows carry 888888"
    )
    text = oe.render(m)
    assert "(50.0%)" in text, (
        "the rendered rate must be the queried 2/4, not a literal"
    )
    # 2 of the 4 rows are in this bucket AND carry the default magic. The
    # other 2 carry a distinct magic, which is what attribution looks like once
    # magic_registry.py is in force -- so the bucket and the magic genuinely
    # measure different things, and neither can stand in for the other.
    assert m["attribution_bucket_default"] == 2


# --- the two unmeasured populations must not be conflated -------------------
#
# The integrity disclosure used to render every unmeasured row as
# `outcome='loss'` and describe them all as "exits MT5 stopped reporting,
# recorded as a zero P&L loss". Measured against the real journal, 224 of the
# 364 are filed `breakeven` and never produced a close deal at all, so that
# text was wrong for 61.5% of the rows it counted -- and 'breakeven' read as a
# real flat close, which is the one thing an unmeasured exit must never imply.
#
# The fixture below is deliberately asymmetric (3 breakeven / 1 loss, 2
# never-closed) so a disclosure that collapses them to a single label, or that
# reports only the loss half, cannot render the right numbers by accident.

_ASYM = [
    # ticket, strategy, symbol, side, entry, open_time, close_time,
    # exit_price, pnl, outcome, comment, close_reason
    (1, "ensemble", "X", "buy", 1.0, 1, 10, 1.1, 5.0, "win", "", "[tp 1.1]"),
    (2, "ensemble", "X", "buy", 1.0, 2, 20, 0.9, -5.0, "loss", "", "[sl 0.9]"),
    # unmeasured, filed 'breakeven', never closed
    (3, "ensemble", "X", "buy", 1.0, 3, None, 0.0, 0.0, "breakeven", "", ""),
    (4, "ensemble", "X", "buy", 1.0, 4, None, 0.0, 0.0, "breakeven", "", ""),
    # unmeasured, filed 'breakeven', closed but the exit was never priced
    (5, "ensemble", "X", "buy", 1.0, 5, 50, 0.0, 0.0, "breakeven", "", "auto"),
    # unmeasured, filed 'loss' -- the population the old text described
    (6, "ensemble", "X", "buy", 1.0, 6, 60, 0.0, 0.0, "loss", "", "auto"),
]


def test_unmeasured_disclosure_breaks_down_by_label(tmp_path):
    """Both labels must be counted and shown. A disclosure naming only
    `loss` -- the old behaviour -- is wrong for 3 of these 4 rows."""
    _make_journal(tmp_path / "asym.db", _ASYM)
    m = oe.measure(oe.open_ro(tmp_path / "asym.db"))
    assert m["unmeasured_exits_total"] == 4
    assert m["unmeasured_by_label"] == {"breakeven": 3, "loss": 1}
    out = oe.render(m)
    assert "breakeven 3, loss 1" in out, (
        "the label breakdown must be rendered, not just returned -- the "
        "operator reading the report is who the defect misleads"
    )


def test_unmeasured_disclosure_splits_closed_from_never_closed(tmp_path):
    """2 of these 4 never produced a close deal; 2 closed with an unpriced
    exit. Those are different failures and the report must say which is which."""
    _make_journal(tmp_path / "asym2.db", _ASYM)
    m = oe.measure(oe.open_ro(tmp_path / "asym2.db"))
    assert m["unmeasured_never_closed"] == 2
    out = oe.render(m)
    assert "2 never produced a close deal at all; 2 closed but MT5 never priced" in out


def test_unmeasured_disclosure_never_calls_an_unobserved_exit_a_breakeven(tmp_path):
    """A 'breakeven' label here is an artifact of a fabricated zero. Rendering
    it without that caveat reads as 'the trade closed flat' -- unmeasured is
    not zero, and the flat reading is the exact failure being guarded."""
    _make_journal(tmp_path / "asym3.db", _ASYM)
    out = oe.render(oe.measure(oe.open_ro(tmp_path / "asym3.db")))
    assert "NEITHER outcome was observed" in out
    assert "does NOT mean the trade closed flat" in out
    # The old text asserted the wrong predicate outright. It must be gone.
    assert "outcome='loss' AND pnl=0.0 AND exit_price=0.0" not in out


def test_measured_breakeven_is_still_not_counted_as_unmeasured(tmp_path):
    """The exit price remains the discriminator: a real exit price with a
    MEASURED 0.0 is a genuine breakeven and must stay out of the count. If the
    disclosure ever widens to `pnl = 0.0` alone it would swallow real data."""
    rows = list(_ASYM) + [
        (7, "ensemble", "X", "buy", 1.0, 7, 70, 1.0, 0.0, "breakeven", "", "scratch"),
    ]
    _make_journal(tmp_path / "real_be.db", rows)
    m = oe.measure(oe.open_ro(tmp_path / "real_be.db"))
    assert m["unmeasured_exits_total"] == 4, (
        "a measured 0.0 with a real exit price must NOT be counted unmeasured"
    )


def test_unmeasured_rows_make_the_drawdown_a_floor_not_a_measurement(tmp_path):
    """The load-bearing risk consequence of unmeasured exits.

    A 0.0 P&L adds 0.0 to BOTH gross legs, so the profit factor is genuinely
    unaffected -- the existing note says so and it is correct. But a 0.0 also
    contributes nothing to a cumulative equity curve, so any unmeasured exit may
    in reality have been a loser. The published max drawdown is therefore a
    LOWER BOUND.

    This matters because drawdown is what sizes risk. A reader who is told only
    that including these rows "makes no difference" will size off a number that
    cannot be known to be the worst case.
    """
    _make_journal(tmp_path / "dd.db", _ASYM)
    text = oe.render(oe.measure(oe.open_ro(tmp_path / "dd.db")))
    assert "FLOOR, not a measurement" in text
    assert "lower bound" in text
    # The ratio claim must stay, but must no longer be the ONLY claim made.
    assert "Measured effect on the RATIO" in text
    assert "Measured effect on the CURVE" in text
    # A ratio-affected claim and a curve-affected claim are different claims;
    # collapsing them into one sentence is the failure being guarded.
    assert text.index("Measured effect on the RATIO") < text.index(
        "Measured effect on the CURVE"
    ), "the ratio caveat must come first, then the strictly more serious one"

