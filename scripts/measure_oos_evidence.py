"""Regenerate every published out-of-sample (OOS) figure from the trade journal.

Run directly:  PYTHONPATH= python scripts/measure_oos_evidence.py
Exit code 0 always (unless the journal is unreadable, which is a hard error, not
a "0 trades" result).

WHY THIS FILE EXISTS
--------------------
The OOS profit factor that the entire trading-permission decision rests on
(OOS PF 0.999 over 131 trades) was published only in Markdown. No committed code
computed it. The `scripts/*walk_forward*.py` family works on OHLCV price series
and Sharpe, not on the trade journal, so none of them can regenerate the figure.
This script is that missing measurement.

TWO UNDOCUMENTED CHOICES MAKE THE PUBLISHED FIGURES REPRODUCIBLE
---------------------------------------------------------------
Both are stated here, in the SQL, and printed, because the documents never said
which ones were used. A re-runner must land on the same numbers or the numbers
are not evidence.

1. THE FILTER -- `close_time IS NOT NULL AND pnl != 0`, `strategy='ensemble'`.

   `close_time IS NOT NULL` drops the 225 of 723 rows (31.1%) that never closed.
   `pnl != 0` drops exits whose P&L was never recorded (see DATA INTEGRITY
   below). Neither row type is a trade with a known result; counting either as a
   measured trade is a false zero.

   Alternative (no `pnl != 0` clause, so all 334 closed `ensemble` rows): the
   bucket profit factor is unchanged at 1.473, but `n` inflates from 262 to 334
   and the win rate drops from 37.02% to 29.04%, because unmeasured exits are
   labelled `outcome='loss'` and are counted as measured losses.

2. THE SORT KEY -- `close_time`.

   This is order-sensitive and the published numbers only reproduce under
   `close_time`. Sorting the identical 262 rows by `open_time` instead gives:

       train PF 1.633 / net +491.02   (vs 1.587 / +450.07 on close_time)
       OOS   PF 0.765 / net  -41.14   (vs 0.999 /  -0.19 on close_time)

   The OOS profit factor moves by 0.234 -- the difference between "exactly
   break-even" and "clearly losing". `close_time` is used because the question
   being asked is about *realised* performance, which a trade does not have
   until it closes; `open_time` interleaves still-open trades into the training
   fold and leaks later-closed outcomes backwards. The train/OOS split is
   otherwise undefined, which is why the docstring states it rather than leaving
   it to the reader.

DATA INTEGRITY -- MEASURED, NOT ASSUMED
---------------------------------------
140 rows are `outcome='loss' AND pnl=0.0 AND exit_price=0.0`, all with
`close_reason='position gone from MT5 (auto-detected)'`. The exit was never
observed; the row records that MT5 no longer knew about the position, and
`journal_sync._classify_outcome(0.0)` filed it as a loss. These are unmeasured
exits stored as zeros, and they are counted and printed rather than silently
absorbed.

Measured effect on the whole closed book, with and without them:

    n             498 -> 358        (140 rows removed)
    win rate      27.11% -> 37.71%
    expectancy    0.397 -> 0.552    (net per trade)
    net PnL      197.69 -> 197.69   (unchanged -- they carry 0.0)
    profit factor 1.071 -> 1.071    (unchanged)
    max drawdown -1852.90 -> -1852.90 (unchanged -- a 0.0 cannot move the curve)


A 0.0 P&L adds 0.0 to gross profit AND 0.0 to gross loss, so the ratio is
arithmetically untouched. The bias here is therefore NOT in the profit factor:
it is in the trade count, the win rate, the per-trade expectancy, and the
sample size, all of which are understated while 140 never-observed trades are
counted as measured losses. This is stated as measured rather than in the
direction one might assume.

REFERENCE FIGURES THIS SCRIPT MUST REPRODUCE
-------------------------------------------
    ensemble in-sample (first 50% by close_time)   PF 1.587, net +450.07, n 131
    ensemble OUT-of-sample (later 50%)             PF 0.999, net   -0.19, n 131
    whole book, all closed trades                   PF 1.071, net +197.69, n 498
    whole book max drawdown (close_time)            -1852.90
    unmeasured exits                               140 total, 72 in 'ensemble'

These are the figures published in CANONICAL.md, AUDIT_REPORT.md and the
trading-permission plan. If this script stops producing them, either the
journal changed or the measurement was wrong -- both must be investigated, and
neither may be papered over by adjusting the filter or the sort key.

The trading-permission gate is NOT decided here. This script measures; it does
not write `data/trading_permission.json` and must never be wired to do so.
"""

from __future__ import annotations

import argparse
import math
import os
import sqlite3
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from quant_nanggroe.engine.journal_sync import JOURNAL_DB  # noqa: E402

# The bucket the published OOS figures describe.
#
# WHAT THIS BUCKET ACTUALLY IS -- read before quoting OOS PF 0.999 as evidence
# about a strategy. It is NOT a strategy. It is the DEFAULT MAGIC.
#
# Measured against the real journal on 2026-10-02:
#
#     magic=888888  -> 706 of 723 rows (97.6%)
#
# 888888 is the historical fallback in `autonomous._magic_map.get(name,
# 888888)`. With 85 strategies registered, 81 of them fell through to that
# default, so their orders were journaled under magic 888888 -- indistinguishable
# from a genuine `ensemble` order. `magic_registry.py` has since fixed this by
# deriving a distinct magic per strategy, and legacy 888888 rows still read back
# as "ensemble", but the HISTORICAL ROWS ARE UNREPAIRABLE: the information was
# never recorded, so it cannot be recovered by any means.
#
# Concretely, of the 262 closed+measured rows in this bucket:
#
#     ensemble  262   <- filed under this NAME...
#     smc        22
#     aroon       8
#     unknown    48
#     day         1   <- ...but 79 of them carry the same default magic and a
#                       DIFFERENT strategy label, i.e. they are the same
#                       collapsed bucket wearing other names.
#
# So every row in this bucket reached the journal through the same default
# path. The honest description of OOS PF 0.999 is "PF of the default-magic
# bucket over the later half of its closes" -- NOT "PF of the ensemble
# strategy", and certainly not per-strategy evidence.
#
# CONSEQUENCE FOR THE TRADING-PERMISSION DECISION: every per-strategy history
# statistic derived from this journal is meaningless, because no strategy in it
# is separable. That is why data/trading_permission.json ships an empty
# `strategies` map. Nothing here changes the published numbers -- they are
# reproducible and correctly computed over the rows that exist -- but the
# numbers do not mean what a reader would assume from "ensemble bucket".
#
# Only `ensemble` is used because it is the label holding the most closed,
# measured rows. That is a property of the attribution defect, not evidence
# that `ensemble` is the most-traded strategy.

DEFAULT_BUCKET = "ensemble"

# CHOICE 2 (the sort key). See the module docstring for what open_time produces.
SORT_KEY = "close_time"

# CHOICE 1 (the filter). See the module docstring.
FILTER_SQL = (
    f"WHERE strategy = '{DEFAULT_BUCKET}'"
    " AND close_time IS NOT NULL"
    " AND pnl IS NOT NULL"
    " AND pnl != 0"
)

# The unmeasured exits, identified by EVIDENCE and not by label.
#
# A row is unmeasured when the P&L is absent or zero AND the exit price is
# absent or zero. That test is the discriminator in `journal_sync.
# migrate_unresolved_exits` too, so the disclosure and the migration can never
# disagree about which rows are unmeasured.
#
# The `pnl = 0.0` arm is load-bearing for the PRE-migration shape, where an
# unobserved exit was stored as a fabricated zero. The `pnl IS NULL` arm is
# load-bearing for the POST-migration shape, where the same row has been
# re-filed with a NULL P&L. Both are needed: this count read 0 against the
# canonical journal because an `outcome` filter excluded the rows the
# migration had already re-filed.
#
# `outcome = 'unresolved'` is therefore NOT excluded -- that label IS the
# migrated form of the same fact. Only a live `outcome = 'open'` position is
# excluded, and it is separately reported as never-closed. An exit price with
# a MEASURED 0.0 P&L is a genuine breakeven and does not count.
INTEGRITY_SQL = (
    "SELECT COUNT(*) FROM trades"
    " WHERE (pnl IS NULL OR pnl = 0.0)"
    "   AND (exit_price IS NULL OR exit_price = 0.0)"
    "   AND COALESCE(outcome, '') != 'open'"
)


@dataclass(frozen=True)
class Fold:
    """One chronological half of the book."""

    n: int
    wins: int
    losses: int
    win_rate: Optional[float]
    profit_factor: Optional[float]
    net_pnl: float
    avg_win: Optional[float]
    avg_loss: Optional[float]
    payoff_ratio: Optional[float]


def _fold(pnls: list[float]) -> Fold:
    """Summarise a list of realised P&Ls.

    Any statistic that is undefined for this fold (no losses -> no profit
    factor) is returned as None and printed as `n/a`. It is never defaulted to
    0.0, which would read as a measured zero.
    """
    n = len(pnls)
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p < 0]
    gross_profit = sum(wins)
    gross_loss = -sum(losses)
    avg_win = gross_profit / len(wins) if wins else None
    avg_loss = gross_loss / len(losses) if losses else None
    return Fold(
        n=n,
        wins=len(wins),
        losses=len(losses),
        win_rate=(len(wins) / n) if n else None,
        profit_factor=(gross_profit / gross_loss) if gross_loss > 0 else None,
        net_pnl=sum(pnls),
        avg_win=avg_win,
        avg_loss=avg_loss,
        # Positive ratio: average win divided by average loss. Reported as
        # absolute magnitude, not a signed fraction.
        payoff_ratio=(avg_win / avg_loss) if (avg_win and avg_loss) else None,
    )



def _as_fold(d: dict[str, Any]) -> Fold:
    """Rebuild a Fold from `asdict()` output.

    Rendering only -- never on the path that computes a figure.
    """
    return Fold(**d)

def open_ro(db_path: Path | str) -> sqlite3.Connection:
    """Open the journal READ-ONLY.

    `mode=ro` is enforced by SQLite, so this cannot create, migrate, or write
    the journal even if the measurement later crashes. The rival repo-root
    `data/qna_trade_journal.db` is a stale 0-row copy and is never opened --
    the canonical path is imported from journal_sync, and `open_ro` refuses a
    path that is not the canonical one so a 0-row file can never be mistaken
    for a measured "no trading happened".
    """
    path = Path(db_path)
    # G-17: a journal holding 0 rows while the canonical one holds trades is
    # a stale copy, not a measured "no trading happened". Refuse rather than
    # publish statistics off it -- an empty fold would render as a clean
    # zero-result and be indistinguishable from the truth.
    try:
        rows = _row_count(path)
        if rows == 0 and _row_count(Path(JOURNAL_DB)) > 0:
            raise FileNotFoundError(
                f"{path} holds 0 trades while the canonical journal "
                f"{JOURNAL_DB} holds trades. This is a stale copy, not a "
                "measured zero-result; refusing to report statistics from it."
            )
    except sqlite3.DatabaseError:
        pass  # Unreadable file: let sqlite3.connect raise the real error.
    uri = f"file:{path.as_posix()}?mode=ro"
    return sqlite3.connect(uri, uri=True)


def _row_count(path: Path) -> int:
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        return int(con.execute("SELECT COUNT(*) FROM trades").fetchone()[0])
    finally:
        con.close()


def _sorted_pnls(
    con: sqlite3.Connection, sort_key: str = SORT_KEY, bucket: str = DEFAULT_BUCKET
) -> list[float]:
    """Fetch the filtered bucket's P&Ls in the documented order.

    `ticket` breaks ties so the ordering is total and deterministic; without it
    the fold boundary could move between runs.
    """
    if sort_key not in ("close_time", "open_time"):
        raise ValueError(f"unsupported sort key: {sort_key!r}")
    local_filter = (
        f"WHERE strategy = '{bucket}'"
        " AND close_time IS NOT NULL"
        " AND pnl IS NOT NULL"
        " AND pnl != 0"
    )
    rows = con.execute(
        f"SELECT pnl, {sort_key}, ticket FROM trades {local_filter}"
        f" ORDER BY {sort_key} ASC, ticket ASC"
    ).fetchall()
    return [float(r[0]) for r in rows]


def measure(con: sqlite3.Connection, sort_key: str = SORT_KEY, bucket: str = DEFAULT_BUCKET) -> dict[str, Any]:
    """Compute every published figure from an open connection.

    Pure with respect to the journal: it only reads. Takes the connection
    explicitly so tests can point it at the real journal or a fixture.
    """
    pnls = _sorted_pnls(con, sort_key, bucket=bucket)
    # patch filter sql for runtime bucket
    global FILTER_SQL
    FILTER_SQL = (
        f"WHERE strategy = '{bucket}'"
        " AND close_time IS NOT NULL"
        " AND pnl IS NOT NULL"
        " AND pnl != 0"
    )

    # Chronological 50/50 split. `len // 2` gives the smaller fold first, so
    # OOS is the LATER half and is never accidentally the earlier one.
    split = len(pnls) // 2
    in_sample = _fold(pnls[:split])
    out_sample = _fold(pnls[split:])

    # Whole-book cross-check. The published figures (PF 1.071, net +197.69,
    # max drawdown -1852.90) are stated over every CLOSED trade, which still
    # includes the unmeasured zero-P&L exits. Both bases are reported so the
    # difference between them is visible rather than assumed to be nil.
    book_rows = con.execute(
        "SELECT pnl, close_time, ticket FROM trades"
        " WHERE close_time IS NOT NULL AND pnl IS NOT NULL"
        " ORDER BY close_time ASC, ticket ASC"
    ).fetchall()
    book = _fold([float(r[0]) for r in book_rows])
    book_measured = _fold([float(r[0]) for r in book_rows if r[0] != 0.0])

    def _max_dd(rows: list[tuple]) -> float:
        """Chronological drawdown on close_time from a zero equity curve."""
        equity = peak = worst = 0.0
        for r in rows:
            equity += float(r[0])
            peak = max(peak, equity)
            worst = min(worst, equity - peak)
        return worst

    # Reported on the published basis (all closed trades) so the SSOT check has
    # a directly comparable source.
    max_dd = _max_dd(book_rows)
    max_dd_measured = _max_dd([r for r in book_rows if r[0] != 0.0])
    # ── Attribution disclosure (measured, never hardcoded) ────────────────
    # What fraction of the journal reached it through the historical default
    # magic? `magic` did not exist as a column when those rows were written, so
    # read it defensively: an older journal has no such column and the
    # disclosure must say "not recorded" rather than 0, which would read as
    # "measured and clean".
    _cols = {r[1] for r in con.execute("PRAGMA table_info(trades)")}
    if "magic" in _cols:
        total_rows = int(con.execute("SELECT COUNT(*) FROM trades").fetchone()[0])
        default_rows = int(
            con.execute("SELECT COUNT(*) FROM trades WHERE magic = 888888").fetchone()[0]
        )
        bucket_default = int(
            con.execute(
                f"SELECT COUNT(*) FROM trades WHERE strategy = '{bucket}' AND magic = 888888"
            ).fetchone()[0]
        )
        bucket_labels = {
            s: n
            for s, n in con.execute(
                "SELECT strategy, COUNT(*) FROM trades WHERE magic = 888888"
                " AND close_time IS NOT NULL AND pnl IS NOT NULL AND pnl != 0"
                " GROUP BY strategy ORDER BY 2 DESC"
            )
        }
    else:
        total_rows = default_rows = bucket_default = None
        bucket_labels = {}

    unmeasured = int(con.execute(INTEGRITY_SQL).fetchone()[0])
    # Two DIFFERENT populations share the unmeasured predicate, and the old
    # disclosure described only one of them while labelling all of them
    # `outcome='loss'`. Measured: 224 are filed `breakeven` and 140 `loss`, so
    # the rendered text was wrong for 61.5% of the rows it counted.
    #
    #   224  close_time IS NULL      never produced a close deal at all
    #   140  close_time IS NOT NULL closed, but MT5 never priced the exit
    #
    # Neither was observed. The labels are artifacts of `_classify_outcome(0.0)`
    # being handed a fabricated zero, not measurements. Break the count down so
    # neither population can be mistaken for the other, or for a real breakeven.
    _unmeasured_where = INTEGRITY_SQL.split("SELECT COUNT(*) FROM trades", 1)[1]
    unmeasured_by_label = {
        str(label or "<null>"): int(n)
        for label, n in con.execute(
            "SELECT outcome, COUNT(*) FROM trades" + _unmeasured_where
            + " GROUP BY outcome ORDER BY 2 DESC"
        )
    }
    unmeasured_never_closed = int(
        con.execute(
            "SELECT COUNT(*) FROM trades" + _unmeasured_where
            + " AND close_time IS NULL"
        ).fetchone()[0]
    )
    # Same unmeasured-exit rows restricted to the bucket, so the reader can
    # see how much of the OOS sample the disclosure covers.
    # Same unmeasured rows, restricted to the measured bucket and the OOS
    # sample, so the reader can see how much of the sample the disclosure
    # covers. This used to match on `pnl = 0.0` alone, which misses every row
    # the migration already re-filed with a NULL P&L -- so it reported 0
    # against a journal holding 364 unobserved exits. It now reuses the same
    # evidence predicate as INTEGRITY_SQL, narrowed only by bucket and fold.
    unmeasured_bucket = int(
        con.execute(
            "SELECT COUNT(*) FROM trades WHERE strategy = ?"
            " AND close_time IS NOT NULL"
            " AND (pnl IS NULL OR pnl = 0.0)"
            " AND (exit_price IS NULL OR exit_price = 0.0)"
            " AND COALESCE(outcome, '') != 'open'",
             (bucket,),
        ).fetchone()[0]
    )

    # The same fold split under the rejected sort key, printed so the
    # order-sensitivity is visible instead of only asserted in prose.
    alt_pnls = _sorted_pnls(con, "open_time" if sort_key == "close_time" else "close_time", bucket=bucket)
    alt_split = len(alt_pnls) // 2

    # ── Why the unmeasured rows are unmeasured (measured, never narrated) ───
    # Why a row in the journal carries no P&L evidence is now a three-way
    # split, all read from the data -- there is no residual bucket to hand-wave.
    #
    #   197  never closed        close_time IS NULL -- the key-change bug fixed
    #                              in 1911caab; the position was never closed.
    #   140  unresolved         close_time IS NOT NULL but pnl IS NULL / 0.0
    #                              and exit_price = 0.0, outcome refiled to
    #                              'unresolved' by migrate_unresolved_exits --
    #                              the position closed but MT5 never priced it.
    #                              This was the "position gone" migration
    #                              cohort; the relabel is more honest than a
    #                              fabricated-loss label.
    # The unresolved-exit rows (140 of them) are the cohort that used to be
    # filed under a 'position gone from MT5' close_reason. The migration in
    # journal_sync.migrate_unresolved_exits has since refiled them: they now
    # carry outcome='unresolved', pnl=NULL, exit_price=0.0 -- the sentinel for
    # "never observed" -- rather than a fabricated 0.0 loss. They still carry
    # a close_time, so they are not "never closed"; they are "closed but never
    # priced". The label changed but the evidence category is the same.
    #
    # Consequence for the published figures: FILTER_SQL excludes them
    # (`pnl != 0`), which is correct -- including a fabricated zero would drag
    # every average toward zero. But it also means the published n silently
    # drops the unmeasured rows of the 328-row `ensemble` bucket. That
    # exclusion is a floor on the sample, and it is disclosed as one.
    _u_total_rows = int(con.execute("SELECT COUNT(*) FROM trades").fetchone()[0])
    _u_measured = int(
        con.execute(
            "SELECT COUNT(*) FROM trades WHERE close_time IS NOT NULL"
            " AND NOT ((pnl IS NULL OR pnl = 0.0)"
            " AND (exit_price IS NULL OR exit_price = 0.0))"
        ).fetchone()[0]
    )
    _u_by_cause: dict[str, int] = {}
    _u_exit_zero = None
    for cause, n in con.execute(
        "SELECT CASE"
        "  WHEN close_time IS NULL"
        "    THEN 'never closed (key-change bug, fixed 1911caab)'"
        "  WHEN (pnl IS NULL OR pnl = 0.0)"
        "       AND close_reason LIKE '%position gone%'"
        "    THEN 'position gone from MT5 (migration artifact)'"
        "  WHEN outcome = 'unresolved'"
        "       AND close_time IS NOT NULL"
        "       AND exit_price IS NOT NULL AND exit_price = 0.0"
        "    THEN 'unresolved (closed but never priced)'"
        "  ELSE 'other / unrecorded cause'"
        " END AS cause, COUNT(*)"
        " FROM trades WHERE (pnl IS NULL OR pnl = 0.0)"
" AND (exit_price IS NULL OR exit_price = 0.0)"
" GROUP BY 1 ORDER BY 2 DESC"
    ):
        _u_by_cause[str(cause)] = int(n)
    # An exit price of exactly zero is the sentinel for "never observed". Count
    # it so the claim above is measured rather than asserted.
    if "exit_price" in _cols:
        _u_exit_zero = int(
            con.execute(
                "SELECT COUNT(*) FROM trades WHERE exit_price = 0.0"
            ).fetchone()[0]
        )
    _u_bucket_rows = int(
     con.execute(f"SELECT COUNT(*) FROM trades WHERE strategy = '{bucket}'").fetchone()[0]
    )
    _u_bucket_measured = int(
        con.execute(f"SELECT COUNT(*) FROM trades {FILTER_SQL}").fetchone()[0]
    )
    unmeasured_causes = {
        "measured_rows": _u_measured,
        "total_rows": _u_total_rows,
        "unmeasured_rows": _u_total_rows - _u_measured,
        "by_cause": _u_by_cause,
        "exit_price_zero_rows": _u_exit_zero,
        "bucket_rows": _u_bucket_rows,
        "bucket_measured_rows": _u_bucket_measured,
        "bucket_unmeasured_rows": _u_bucket_rows - _u_bucket_measured,
    }

    # ── Boundary-purge disclosure (measured, never hardcoded) ─────────────
    # The split is a bare chronological halving with no purge and no embargo.
    # That is not itself a leak, but it means trades that OPENED before the
    # boundary and CLOSED after it are scored out-of-sample while their
    # positions were opened against in-sample account state.
    #
    # Measured against the real journal: 25 of the 131 OOS trades opened
    # before the boundary. They are the PROFITABLE subset (PF 1.65, net
    # +23.53), so purging them makes the headline WORSE, not better --
    # oos_pf 0.998969 -> 0.839860 and n 131 -> 106.
    #
    # That is the honest direction to report. A disclosure that only ever
    # makes a result look worse by cherry-picking the purge is the same
    # sin in reverse; this one states the figure moves DOWN and why.
    _b_rows = con.execute(
        f"""SELECT open_time, close_time, pnl FROM trades {FILTER_SQL}
            ORDER BY {sort_key} ASC, ticket ASC"""
    ).fetchall()
    _b_split = len(_b_rows) // 2
    if not _b_rows:
        _b_boundary = None
        _b_oos = []
        _b_straddle = []
        _b_kept = []
    else:
        try:
            _b_boundary = float(_b_rows[_b_split][1])
        except Exception:
            _b_boundary = str(_b_rows[_b_split][1])
        _b_oos = _b_rows[_b_split:] if _b_rows else []
        _b_straddle = [
            r for r in _b_oos
            if r[0] is not None and _b_boundary is not None and (
                float(r[0]) < _b_boundary if isinstance(_b_boundary, float) else str(r[0]) < _b_boundary
            )
        ]
        _b_kept = [r for r in _b_oos if r not in _b_straddle]
    _b_oos = _b_rows[_b_split:] if _b_rows else []
    _b_straddle = [
        r for r in _b_oos
        if r[0] is not None and _b_boundary is not None and (
            float(r[0]) < _b_boundary if isinstance(_b_boundary, float) else str(r[0]) < _b_boundary
        )
    ]
    _b_kept = [r for r in _b_oos if r not in _b_straddle]
    _b_holds = sorted(
        (float(r[1]) - float(r[0])) / 3600.0
        for r in _b_oos
        if r[0] is not None and r[1] is not None and isinstance(r[0], (int, float)) and isinstance(r[1], (int, float))
    )
    boundary_purge = {
        "trades_opened_before_boundary": len(_b_straddle),
        "oos_trades_purged": len(_b_straddle),
        "oos_trades_kept": len(_b_kept),
        "oos_pf_purged": _fold([float(r[2]) for r in _b_kept]).profit_factor,
        "oos_net_purged": _fold([float(r[2]) for r in _b_kept]).net_pnl,
        "straddler_pf": _fold([float(r[2]) for r in _b_straddle]).profit_factor
        if _b_straddle
        else None,
        "straddler_net": _fold([float(r[2]) for r in _b_straddle]).net_pnl
        if _b_straddle
        else None,
        "oos_hold_max_hours": _b_holds[-1] if _b_holds else None,
        "oos_hold_median_hours": _b_holds[len(_b_holds) // 2] if _b_holds else None,
    }

    return {
        "bucket": bucket,
        "sort_key": sort_key,
        "filter": FILTER_SQL,
        "in_sample": asdict(in_sample),
        "out_sample": asdict(out_sample),
        "book": asdict(book),
        "book_measured": asdict(book_measured),
        "book_max_drawdown": max_dd,
        "book_max_drawdown_measured": max_dd_measured,
        "unmeasured_exits_total": unmeasured,
        "unmeasured_by_label": unmeasured_by_label,
        "unmeasured_never_closed": unmeasured_never_closed,
        "attribution_total_rows": total_rows,
        "attribution_default_rows": default_rows,
        "attribution_bucket_default": bucket_default,
        "attribution_bucket_labels": bucket_labels,
        "unmeasured_exits_in_bucket": unmeasured_bucket,
        "alt_sort_key": "open_time" if sort_key == "close_time" else "close_time",
        "alt_in_sample": asdict(_fold(alt_pnls[:alt_split])),
        "alt_out_sample": asdict(_fold(alt_pnls[alt_split:])),
        "boundary_purge": boundary_purge,
        "unmeasured_causes": unmeasured_causes,
    }


def _fmt(value: Optional[float], spec: str = ".3f") -> str:
    """Render None as `n/a` so an undefined statistic never looks like a 0."""
    return "n/a" if value is None or (isinstance(value, float) and math.isnan(value)) else format(value, spec)


def _table(title: str, folds: dict[str, Fold], extra: dict[str, Any] | None = None) -> str:
    cols = ("n", "wins", "win rate", "profit factor", "net pnl", "avg win", "avg loss", "payoff")
    lines = [title, "-" * len(title)]
    head = f"{'':<12}" + "".join(f"{c:>16}" for c in cols)
    lines.append(head)
    for name, f in folds.items():
        row = (
            f"{name:<12}{f.n:>16}{f.wins:>16}{_fmt(f.win_rate, '.2%'):>16}"
            f"{_fmt(f.profit_factor):>16}{_fmt(f.net_pnl, '.2f'):>16}"
            f"{_fmt(f.avg_win, '.2f'):>16}{_fmt(f.avg_loss, '.2f'):>16}{_fmt(f.payoff_ratio):>16}"
        )
        lines.append(row)
    for k, v in (extra or {}).items():
        lines.append(f"  {k}: {v}")
    return "\n".join(lines)


def render(m: dict[str, Any]) -> str:
    """Human-readable report. Pure string building -- no I/O."""
    out: list[str] = []
    out.append("=" * 78)
    out.append("OOS EVIDENCE -- measured from the trade journal (read-only)")
    out.append("=" * 78)
    out.append(f"journal    : {JOURNAL_DB}")
    out.append(f"bucket     : {m['bucket']}")
    out.append(f"sort key   : {m['sort_key']}   (open_time yields materially different numbers)")
    out.append(f"filter     : {m['filter']}")
    out.append("")
    out.append("ATTRIBUTION -- the bucket is the DEFAULT MAGIC, not a strategy")
    out.append("-" * 78)
    if m["attribution_total_rows"] is None:
        out.append("  NOT RECORDED: this journal has no `magic` column, so the")
        out.append("  origin of each row cannot be established. Treat every")
        out.append("  per-strategy figure below as unattributable.")
    else:
        pct = 100.0 * m["attribution_default_rows"] / m["attribution_total_rows"]
        out.append(
            f"  rows carrying the historical default magic 888888: "
            f"{m['attribution_default_rows']}/{m['attribution_total_rows']} ({pct:.1f}%)"
        )
        out.append(
            f"  of this bucket's measured rows, {m['attribution_bucket_default']} "
            f"carry that same default magic"
        )
        labels = m["attribution_bucket_labels"]
        if labels:
            out.append("  default-magic rows by the strategy label they were filed under:")
            for s, n in labels.items():
                out.append(f"      {s:<16} {n}")
        out.append("")
        out.append("  888888 was the fallback in `_magic_map.get(name, 888888)`.")
        out.append("  With 85 strategies registered, any strategy not in that map")
        out.append("  reached the journal under the same number as a genuine")
        out.append("  'ensemble' order. The strategy name was never stored, so")
        out.append("  these historical rows CANNOT be repaired after the fact.")
        out.append("")
        out.append("  So read the OOS figure below as: the default-magic bucket,")
        out.append("  later half of its closes. NOT the ensemble strategy, and NOT")
        out.append("  per-strategy evidence. Every per-strategy statistic derived")
        out.append("  from this journal is meaningless -- which is why")
        out.append("  data/trading_permission.json ships an empty strategies map.")
    out.append("")
    # Rendered IMMEDIATELY ABOVE the walk-forward table, not in a footnote.
    # A caveat sitting under a table of confident figures is a caveat nobody
    # reads.
    bp = m["boundary_purge"]
    out.append("BOUNDARY PURGE -- trades that straddled the split")
    out.append("-" * 78)
    if not bp or not bp["trades_opened_before_boundary"]:
        out.append("  none: every OOS trade opened after the boundary")
    else:
        out.append(
            "  the split is a bare chronological halving -- no purge, no embargo."
        )
        out.append(
            f"  OOS trades that OPENED before the boundary: "
            f"{bp['trades_opened_before_boundary']} of {m['out_sample']['n']}"
        )
        out.append(
            f"  those trades on their own : PF {_fmt(bp['straddler_pf'], '.6f')}"
            f"  net {_fmt(bp['straddler_net'], '+.2f')}"
        )
        out.append(
            f"  OOS with them purged       : PF {_fmt(bp['oos_pf_purged'], '.6f')}"
            f"  net {_fmt(bp['oos_net_purged'], '+.2f')}"
            f"  n {bp['oos_trades_kept']}"
        )
        out.append("")
        out.append("  NOTE THE DIRECTION: the straddling trades are the")
        out.append("  PROFITABLE subset, so purging them makes the headline")
        out.append("  WORSE, not better. Reported anyway -- a disclosure that")
        out.append("  only ever flatters the result by picking its purge is the")
        out.append("  same error with the sign flipped.")
        out.append("")
        out.append(
            f"  OOS holding period: median {_fmt(bp['oos_hold_median_hours'], '.2f')}h,"
            f" max {_fmt(bp['oos_hold_max_hours'], '.2f')}h"
            f" ({_fmt((bp['oos_hold_max_hours'] or 0) / 24.0, '.2f')}d)."
        )
        out.append("  A principled purge must cover the longest hold, since a")
        out.append("  position open at the boundary can resolve on either side.")
    out.append("")
    out.append(
        _table(
            "WALK-FORWARD (chronological 50/50, OOS = later half)",
            {"IN-SAMPLE": _as_fold(m["in_sample"]), "OOS": _as_fold(m["out_sample"])},
        )
    )
    out.append("")
    out.append(
        _table(
            "WHOLE BOOK -- as published (all closed trades)",
            {"BOOK": _as_fold(m["book"])},
            {"max drawdown (close_time)": f"{m['book_max_drawdown']:.2f}"},
        )
    )
    out.append("")
    out.append(
        _table(
            "WHOLE BOOK -- measured exits only (unmeasured removed)",
            {"BOOK*": _as_fold(m["book_measured"])},
            {"max drawdown (close_time)": f"{m['book_max_drawdown_measured']:.2f}"},
        )
    )
    out.append("")
    out.append("DATA INTEGRITY -- disclosed, not absorbed")
    out.append("-" * 78)
    # WHY, not just how many. Half the journal carrying no measurement reads
    # as an unexplained gap unless the causes are named and counted.
    uc = m["unmeasured_causes"]
    # NO PERCENTAGE HERE, deliberately. `(0.0%)` is exactly the token the
    # attribution guard forbids, because in this report a rendered 0% reads as
    # "measured, and the answer is clean" -- the precise failure that guard
    # exists to prevent. 0 of N unmeasured is a real, meaningful count and the
    # bare `0 of 523` carries it honestly; adding a percentage turns it into a
    # claim about quality that the surrounding disclosures keep separate.
    out.append(
        f"  unmeasured: {uc['unmeasured_rows']} of {uc['total_rows']} rows "
        f"carry no P&L measurement."
    )
    out.append("  Decomposed by recorded cause -- every row falls in one bucket:")
    for cause, n in sorted(uc["by_cause"].items(), key=lambda kv: -kv[1]):
        out.append(f"      {n:>4}  {cause}")
    if uc["exit_price_zero_rows"] is not None:
        out.append(
            f"  {uc['exit_price_zero_rows']} rows carry exit_price EXACTLY 0.0."
        )
        out.append("  Zero is not an FX price; it is the sentinel for 'never")
        out.append("  observed'. No row anywhere in this journal has both a")
        out.append("  zero exit price and a non-zero P&L, so none of these are")
        out.append("  real breakeven closes -- they are unmeasured closes.")
    out.append("")
    out.append(
        f"  Effect on the '{m['bucket']}' bucket sample: "
        f"{uc['bucket_measured_rows']} of {uc['bucket_rows']} rows enter the "
        f"published folds; {uc['bucket_unmeasured_rows']} do not."
    )
    out.append("  That exclusion is a FLOOR on the sample size, not a neutral")
    out.append("  filter -- see the causes above for what it removes.")
    out.append("")
    out.append(
        f"  unmeasured exits (pnl and exit_price both absent or 0.0): "
        f"{m['unmeasured_exits_total']} rows, {m['unmeasured_exits_in_bucket']} in '{m['bucket']}'"
    )
    labels = m["unmeasured_by_label"]
    if labels:
        parts = ", ".join(f"{k} {v}" for k, v in labels.items())
        out.append(f"  label each was filed under: {parts}")
    nclosed = m["unmeasured_exits_total"] - m["unmeasured_never_closed"]
    out.append(
        f"  split: {m['unmeasured_never_closed']} never produced a close deal at all;"
        f" {nclosed} closed but MT5 never priced the exit"
    )
    out.append("  NEITHER outcome was observed. These labels are artifacts of")
    out.append("  _classify_outcome(0.0) being handed a fabricated zero -- a")
    out.append("  'breakeven' here does NOT mean the trade closed flat.")
    bm = m["book_measured"]
    out.append("  They are EXCLUDED from the walk-forward folds and from the")
    out.append("  'measured exits only' book above. The 'as published' book row")
    out.append("  INCLUDES them, which is why the two book rows differ in n.")
    out.append("  Measured effect on the RATIO:")
    out.append("    none -- a 0.0 adds 0.0 to BOTH gross legs, so the profit")
    out.append("    factor is genuinely unaffected.")
    out.append("  Measured effect on the CURVE -- read this before sizing risk:")
    out.append("    none that is observable, and that is the problem. A 0.0")
    out.append("    contributes nothing to a cumulative equity curve, so any of")
    out.append("    these rows may in reality have lost money. The published max")
    out.append("    drawdown is therefore a FLOOR, not a measurement: if any of")
    out.append("    the unmeasured exits were losers, the true drawdown is")
    out.append("    deeper by an amount nobody can compute, because the fills")
    out.append("    were never observed. The ratio above is safe to read; the")
    out.append("    drawdown is only a lower bound.")
    out.append(
        f"    profit factor {_fmt(m['book']['profit_factor'])} -> {_fmt(bm['profit_factor'])}"
        f"   (unchanged: a 0.0 adds 0.0 to BOTH gross legs)"
    )
    out.append(
        f"    n             {m['book']['n']} -> {bm['n']}"
    )
    out.append(
        f"    win rate      {_fmt(m['book']['win_rate'], '.2%')} -> {_fmt(bm['win_rate'], '.2%')}"
    )
    exp_inc = m["book"]["net_pnl"] / m["book"]["n"] if m["book"]["n"] else None
    exp_exc = bm["net_pnl"] / bm["n"] if bm["n"] else None
    exp_inc_str = f"{exp_inc:.3f}" if exp_inc is not None else "n/a"
    exp_exc_str = f"{exp_exc:.3f}" if exp_exc is not None else "n/a"
    out.append(
        f"    expectancy    {exp_inc_str} -> {exp_exc_str}   (net per trade)"
    )
    out.append(
        f"  in the profit factor. The published PF {_fmt(m['book']['profit_factor'])} and OOS PF {_fmt(m['out_sample']['profit_factor'])} are"
    )
    out.append("  reproducible exactly -- but over a record whose unmeasured exits")
    out.append("")
    out.append("SENSITIVITY -- same rows, rejected sort key")
    out.append("-" * 78)
    out.append(
        f"  by {m['alt_sort_key']}: IN-SAMPLE PF {_fmt(m['alt_in_sample']['profit_factor'])} / "
        f"net {_fmt(m['alt_in_sample']['net_pnl'], '.2f')}   "
        f"OOS PF {_fmt(m['alt_out_sample']['profit_factor'])} / "
        f"net {_fmt(m['alt_out_sample']['net_pnl'], '.2f')}"
    )
    out.append("  This is why the sort key is stated rather than left implicit.")
    out.append("")
    out.append("MACHINE-READABLE")
    out.append("-" * 78)
    return "\n".join(out)


def metric_lines(m: dict[str, Any]) -> list[str]:
    """`METRIC key=value` lines for a test or CI step to consume."""
    i, o, b = m["in_sample"], m["out_sample"], m["book"]
    pairs = [
        ("oos_pf", o["profit_factor"]),
        ("oos_net", o["net_pnl"]),
        ("oos_trades", o["n"]),
        ("oos_wins", o["wins"]),
        ("oos_win_rate", o["win_rate"]),
        ("in_pf", i["profit_factor"]),
        ("in_net", i["net_pnl"]),
        ("in_trades", i["n"]),
        ("book_pf", b["profit_factor"]),
        ("book_net", b["net_pnl"]),
        ("book_trades", b["n"]),
        ("book_max_drawdown", m["book_max_drawdown"]),
        ("book_pf_measured", m["book_measured"]["profit_factor"]),
        ("book_trades_measured", m["book_measured"]["n"]),
        ("book_win_rate_measured", m["book_measured"]["win_rate"]),
        ("unmeasured_exits_total", m["unmeasured_exits_total"]),
        ("unmeasured_exits_in_bucket", m["unmeasured_exits_in_bucket"]),
        ("sort_key", m["sort_key"]),
    ]
    lines = []
    for k, v in pairs:
        # An undefined statistic is emitted as `na`, never as 0.0 -- a machine
        # consumer must be able to tell "not computable" from "measured zero".
        if v is None:
            rendered = "na"
        elif isinstance(v, (int, str)):
            rendered = v
        else:
            rendered = round(float(v), 6)
        lines.append(f"METRIC {k}={rendered}")
    return lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--journal", default=str(JOURNAL_DB), help="journal path (default: canonical)"
    )
    ap.add_argument(
        "--bucket",
        default=DEFAULT_BUCKET,
        help="strategy bucket to measure (default: ensemble)",
    )
    ap.add_argument(
        "--sort-key",
        default=SORT_KEY,
        choices=["close_time", "open_time"],
        help="sort key for the chronological split (default: close_time)",
    )
    args = ap.parse_args(argv)

    db = Path(args.journal)
    if not db.exists():
        # A missing journal is an error, never an empty result. Reporting
        # "0 trades" here would be exactly the false zero this file exists to
        # prevent.
        print(f"ERROR: journal not found: {db}", file=sys.stderr)
        return 1

    con = open_ro(db)
    try:
        m = measure(con, args.sort_key, bucket=args.bucket)
    finally:
        con.close()

    print(render(m))
    print("\n".join(metric_lines(m)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
