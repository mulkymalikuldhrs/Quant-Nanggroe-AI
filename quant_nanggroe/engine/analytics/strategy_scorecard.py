"""Strategy Scorecard — compute REAL per-strategy metrics from synced journal.

Reads from qna_trade_journal.db (populated by journal_sync from MT5),
computes expectancy / profit_factor / Sharpe / WR / max_drawdown /
t-statistic per strategy, and produces a KEEP/TUNE/KILL verdict.

This is the bridge between raw MT5 deals and the self-evolve loop.
Without this, lifecycle decisions are blind.

Usage:
    from quant_nanggroe.engine.analytics.strategy_scorecard import (
        compute_all_strategies,
    )
    scores = compute_all_strategies()
"""
from __future__ import annotations

import logging
import math
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

from quant_nanggroe.engine.journal_sync import JOURNAL_DB as _JOURNAL_DB


def _journal_total_trades(db_path: Path = None) -> Optional[int]:
    """The full row count of the journal, before the measured-set exclusions.

    Returned beside the measured count so a reader can see the coverage
    instead of inferring it. `None` when it cannot be read: an unreadable
    journal is not a journal of zero rows, and a 0 here would state the book
    is empty rather than that we could not count it.
    """
    db = db_path or _JOURNAL_DB
    if not db.exists():
        return None
    try:
        con = sqlite3.connect(str(db))
        try:
            return con.execute("SELECT COUNT(*) FROM trades").fetchone()[0]
        finally:
            con.close()
    except Exception:
        return None


def _read_trades(db_path: Path = None) -> List[Dict]:
    db = db_path or _JOURNAL_DB
    if not db.exists():
        return []
    con = sqlite3.connect(str(db))
    con.row_factory = sqlite3.Row
    try:
        # `magic` is selected deliberately. It is the ground truth of a row's
        # ORIGIN, whereas `strategy` is only the label the caller passed when
        # the order was written -- and the historical `_magic_map.get(name,
        # 888888)` default collapsed 81 of 85 registered strategies into that
        # one number. Without this column the scorecard cannot ask whether a
        # bucket is attributable at all, which is precisely the question that
        # decides whether a verdict about it means anything.
        rows = con.execute(
            """SELECT strategy, symbol, pnl, outcome, magic,
               open_time, close_time, exit_price, entry,
               sl, tp, confidence, hit_type
               FROM trades
               WHERE close_time IS NOT NULL AND pnl IS NOT NULL AND pnl != 0.0"""
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def _sharpe(returns: List[float]) -> float:
    if len(returns) < 2:
        return 0.0
    mean = sum(returns) / len(returns)
    var = sum((r - mean) ** 2 for r in returns) / (len(returns) - 1)
    std = math.sqrt(var) if var > 0 else 0.0
    if std == 0:
        return 0.0
    # annualize assuming ~252 trading days, ~1 trade/day avg
    return round(mean / std * math.sqrt(min(len(returns), 252)), 4)


def _t_statistic(values: List[float]) -> float:
    n = len(values)
    if n < 3:
        return 0.0
    mean = sum(values) / n
    var = sum((v - mean) ** 2 for v in values) / (n - 1)
    std = math.sqrt(var) if var > 0 else 0.0
    if std == 0:
        return 0.0
    return round(mean / (std / math.sqrt(n)), 4)


def _max_drawdown(pnl_series: List[float]) -> float:
    cum = 0.0
    peak = 0.0
    max_dd = 0.0
    for p in pnl_series:
        cum += p
        if cum > peak:
            peak = cum
        dd = peak - cum
        if dd > max_dd and peak > 0:
            max_dd = dd
    return round(max_dd / max(abs(peak), 1), 4) if peak > 0 else 0.0


def compute_scorecard(strategy: str, trades: List[Dict]) -> Dict[str, Any]:
    """Compute full scorecard for one strategy from its closed trades."""
    pnls = [float(t["pnl"]) for t in trades]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p < 0]

    n = len(trades)
    total_pnl = round(sum(pnls), 2)
    win_rate = round(len(wins) / n, 4) if n else 0.0
    avg_win = round(sum(wins) / len(wins), 2) if wins else 0.0
    avg_loss = round(abs(sum(losses) / len(losses)), 2) if losses else 0.0

    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    # No losses means the ratio is UNDEFINED, not large. It was published as
    # 999.0 -- a measured-looking figure -- and then fed into the Kelly
    # formula below, where it yields `win_rate - (1-win_rate)/999`, i.e. 100%
    # position sizing derived from a ratio that does not exist. `None` states
    # the fact; the Kelly term then drops out by arithmetic instead of by a
    # magic constant. (pnl_evaluator.py already uses `inf` for this case;
    # the two modules disagreed on how to say "no losses".)
    profit_factor = (
        round(gross_profit / gross_loss, 4) if gross_loss > 0
        else (None if gross_profit > 0 else 0.0)
    )

    expectancy = round(
        win_rate * avg_win - (1 - win_rate) * avg_loss, 4
    ) if n else 0.0

    sharpe = _sharpe(pnls)
    max_dd = _max_drawdown(pnls)
    t_stat = _t_statistic(pnls)
    # An undefined profit factor yields no Kelly edge: with no losses to
    # offset, the observed win rate carries no measured expectancy, and
    # claiming a fraction here would be a position size invented from nothing.
    kelly = (
        round(win_rate - (1 - win_rate) / profit_factor, 4)
        if profit_factor is not None and profit_factor > 0
        else (None if n else 0.0)
    )

    # R-multiple (reward:risk) — derived from each trade's real sl/entry/exit.
    # Direction is inferred from the sign of (exit - entry); risk is |entry - sl|.
    # An empty list means unmeasured: there is no reward:risk data for this
    # bucket, not a measured ratio of 0.0. A measured 0.0 ratio would imply
    # zero reward against finite risk; the code below never produces that
    # because the branch appends only when a positive reward exists.
    rrs = []
    for t in trades:
        try:
            sl = float(t.get("sl") or 0)
            entry = float(t.get("entry") or 0)
            exit_px = float(t.get("exit_price") or 0)
        except (TypeError, ValueError):
            continue
        risk = abs(entry - sl)
        if sl > 0 and entry > 0 and risk > 0 and exit_px > 0:
            rrs.append(abs(exit_px - entry) / risk)
    avg_rr = round(sum(rrs) / len(rrs), 3) if rrs else None

    if n < 10:
        verdict = "INSUFFICIENT_DATA"
    elif (expectancy > 0 and profit_factor is not None
          and profit_factor > 1.3 and sharpe > 0.3
          and win_rate > 0.35 and max_dd < 0.15):
        verdict = "PROVEN_GOOD"
    elif expectancy > 0:
        verdict = "MARGINAL_POSITIVE"
    elif expectancy < 0 and n >= 20:
        verdict = "NEGATIVE_EDGE"
    else:
        verdict = "NEUTRAL"


    # Zero trades is not zero performance. win_rate 0.0 reads as "lost every
    # trade", profit_factor 0.0 as "measured, and lost every trade" - but the
    # strategy simply never traded, which is what a broken strategy looks like.
    # The verdict below is already honest (INSUFFICIENT_DATA at n < 10); these
    # fields are what a caller reads first, and they must not contradict it.
    not_measured = n == 0

    def _unmeasured(value):
        return None if not_measured else value
    return {
        "strategy": strategy,
        "n_trades": n,
        "not_measured": not_measured,
        "total_pnl": _unmeasured(total_pnl),
        "win_rate": _unmeasured(win_rate),
        "avg_win": _unmeasured(avg_win),
        "avg_loss": _unmeasured(avg_loss),
        "avg_rr": _unmeasured(avg_rr),
        "expectancy": _unmeasured(expectancy),
        "profit_factor": _unmeasured(profit_factor),
        "sharpe": _unmeasured(sharpe),
        "max_drawdown": _unmeasured(max_dd),
        "t_statistic": _unmeasured(t_stat),
        "kelly_fraction": _unmeasured(kelly),
        "statistically_significant": (
            None if not_measured else (abs(t_stat) > 2.0 and n >= 20)
        ),
        "verdict": verdict,
        **attribution_of(trades),
    }


# The magic that `_magic_map.get(name, 888888)` fell back to for every
# strategy not in its four-entry dict. It is NOT in the derived space of
# magic_registry.py, so it can never be produced deliberately again.
LEGACY_DEFAULT_MAGIC = 888888


def attribution_of(trades: List[Dict]) -> Dict[str, Any]:
    """Can these rows be trusted as evidence about the strategy they are
    labelled with?

    The `strategy` column is a label. The `magic` column is the origin. They
    agreed until the historical default swallowed 81 of 85 registered
    strategies, and they still disagree in the journal today.

    Measured on the real journal, for the 358 measured closed rows this module
    actually reads:

        ensemble  n=262  100.0% default magic
        smc       n= 22  100.0% default magic
        aroon     n=  8  100.0% default magic
        day       n=  1  100.0% default magic
        unknown   n= 65   73.8% default magic

    So `ensemble` is not a strategy finding, it is the collapsed bucket wearing
    one name -- and `smc` / `unknown` were being issued NEGATIVE_EDGE verdicts
    from rows that may not be theirs at all. A KILL verdict on an unattributable
    bucket is not a cautious measurement; it is an unforced error.

    `attributable` is False whenever ANY row in the bucket carries the legacy
    default, because one unattributable row is enough to make a per-strategy
    verdict unsupportable -- and a partial bucket cannot be split reliably after
    the fact, since the strategy name was never stored.
    """
    if not trades:
        return {
            "attributable": None,
            "attribution_reason": "no measured rows",
            "default_magic_rows": 0,
            "distinct_magics": 0,
        }

    magics = [t.get("magic") for t in trades]
    recorded = [m for m in magics if m is not None]
    if not recorded:
        return {
            "attributable": None,
            "attribution_reason": (
                "NOT RECORDED: these rows carry no magic column, so the "
                "origin of each cannot be established"
            ),
            "default_magic_rows": 0,
            "distinct_magics": 0,
        }

    default_rows = sum(1 for m in recorded if m == LEGACY_DEFAULT_MAGIC)
    # `None` means "unmeasured", never False-as-a-measurement. A journal with
    # no magic column is not an unattributable journal, it is an unread one.
    if default_rows == 0:
        reason = "every row carries a strategy-specific magic"
    elif default_rows == len(recorded):
        reason = (
            "ALL rows carry the historical default magic 888888, so this "
            "bucket is not evidence about the strategy it is labelled with"
        )
    else:
        reason = (
            f"{default_rows} of {len(recorded)} rows carry the historical "
            f"default magic 888888 and cannot be attributed"
        )
    return {
        "attributable": default_rows == 0,
        "attribution_reason": reason,
        "default_magic_rows": default_rows,
        "distinct_magics": len(set(recorded)),
    }


def compute_all_strategies() -> Dict[str, Any]:
    """Compute scorecards for ALL strategies in the journal."""
    trades = _read_trades()
    by_strategy: Dict[str, List[Dict]] = {}
    for t in trades:
        s = t.get("strategy", "unknown")
        by_strategy.setdefault(s, []).append(t)

    results: Dict[str, Any] = {}
    for strat, trades_list in sorted(by_strategy.items()):
        results[strat] = compute_scorecard(strat, trades_list)

    # Portfolio-level summary
    all_pnls = [float(t["pnl"]) for t in trades]
    portfolio_pnl = round(sum(all_pnls), 2)

    # A verdict on an unattributable bucket is not a verdict. Every card here
    # computes `attributable`, and the portfolio block then published
    # `negative_edge: ['smc', 'unknown']` while reporting
    # `attributable: False` in the same payload -- two cards whose own
    # attribution_reason says "ALL rows carry the historical default magic",
    # named as negative edge. The reason the command that produced the verdict
    # also produced its refutation.
    #
    # So both lists filter on attributability, and the strategies that WOULD
    # have been listed are published under their own key. A verdict that
    # exists but carries no weight must be visible as such rather than
    # silently dropped or silently believed.
    proven = [
        s for s, d in results.items()
        if d["verdict"] == "PROVEN_GOOD" and d.get("attributable")
    ]
    negative = [
        s for s, d in results.items()
        if d["verdict"] == "NEGATIVE_EDGE" and d.get("attributable")
    ]
    unattributable_verdicts = sorted(
        s for s, d in results.items()
        if not d.get("attributable") and d["verdict"] != "NO_DATA"
    )

    # The portfolio figure aggregates every bucket, so it inherits every
    # bucket's attribution problem and cannot be more attributable than its
    # least attributable part. Stated once, here, so no caller reports it
    # without the caveat attached.
    total_default_magic = sum(
        d.get("default_magic_rows") or 0 for d in results.values()
    )
    portfolio_attributable = None
    portfolio_reason = "no measured rows"
    if results:
        if total_default_magic == 0:
            portfolio_attributable = True
            portfolio_reason = "every row carries a strategy-specific magic"
        else:
            portfolio_attributable = False
            portfolio_reason = (
                f"{total_default_magic} of {len(trades)} measured rows carry the "
                "historical default magic 888888; the per-strategy split "
                "cannot be trusted, and neither can this total"
            )

    return {
        "strategies": results,
        "attribution": {
            "attributable": portfolio_attributable,
            "attribution_reason": portfolio_reason,
            "default_magic_rows": total_default_magic,
            "share_default_magic": (
                round(total_default_magic / len(trades), 4) if trades else None
            ),
            "legacy_default_magic": LEGACY_DEFAULT_MAGIC,
            # Coverage of the measured set, so a reader can see how much of
            # the book it covers. `journal_total_trades` is the full row
            # count; the difference is rows with no observed exit.
            "journal_total_trades": _journal_total_trades(),
            "measured_rows": len(trades),
        },
        "portfolio": {
            # The row set here is EXCLUDED: `_read_trades` drops every row with
            # no close_time, no pnl, or a pnl of 0.0 -- 365 of 723 on the
            # canonical journal. Publishing that as "total_trades" claims
            # completeness over half the book, with no way for a reader to
            # learn otherwise. The measured count is right; the NAME was the
            # defect, so it now says what it actually counts and the excluded
            # rows are reported beside it.
            "measured_closed_trades": len(trades),
            "total_pnl": portfolio_pnl,
            "proven_good": proven,
            "negative_edge": negative,
            "n_proven": len(proven),
            "n_negative": len(negative),
            # NAMED for its denominator. The same concept -- rows with no
            # recoverable strategy origin -- is published by journal_sync as
            # `unknown_attribution` over ALL rows, and here as this key over
            # measured closed rows only. Measured: 65 here against 167 there,
            # 2.6x apart, with nothing saying they were not meant to match. The
            # name now carries the population it counts over.
            "n_unknown_attr_measured_rows": results.get("unknown", {}).get(
                "n_trades", 0),
            # Names that carry a computed verdict which cannot be acted on,
            # because their origin is not recoverable. Reported so the count
            # of unresolved strategies is never mistaken for "no negative
            # edge found".
            "unattributable_verdicts": unattributable_verdicts,
            "n_unattributable_verdicts": len(unattributable_verdicts),
        },
        "timestamp": "",
    }
