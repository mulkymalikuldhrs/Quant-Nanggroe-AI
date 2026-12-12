"""Strategy Evaluator — Rolling backtest + live signal tracking + auto-disable."""
from __future__ import annotations

import json
import logging
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import numpy as np

logger = logging.getLogger("QNA.StrategyEvaluator")

_JOURNAL = Path(__file__).resolve().parents[2] / "data" / "qna_trade_journal.db"
_EVAL_DB = Path(__file__).resolve().parents[3] / "data" / "strategy_eval.db"

MIN_SHARPE = 0.5
MIN_WIN_RATE = 0.35
MIN_TRADES = 5
REVIEW_WINDOW_DAYS = 30

# P3-SIGNAL-QUALITY: WF triage threshold shared with strategy_allocation.
# All-OOS-negative strategies are proven-bad — auto-disabled even with zero
# live trades. No-data strategies stay enabled (unvalidated, fail-open).
MIN_WF_OOS_SHARPE = 0.0
_WF_REGISTRY_PATH = Path(__file__).resolve().parents[3] / "data" / "walk_forward_registry.json"
_WF_CACHE: dict = {}


def wf_proven_bad(strategy: str) -> bool:
    """True when walk-forward OOS windows are ALL below MIN_WF_OOS_SHARPE.

    Registry JSON is READ-ONLY; enforced here at admission time. Returns
    False when no WF data exists (unvalidated) or the file is unreadable.
    """
    try:
        global _WF_CACHE
        if not _WF_CACHE:
            _WF_CACHE = dict(json.loads(_WF_REGISTRY_PATH.read_text(encoding="utf-8")))
        for key in (strategy, f"archive_{strategy}", strategy.removeprefix("archive_")):
            entry = _WF_CACHE.get(key)
            if entry:
                oos = entry.get("oos_sharpes", []) or []
                return bool(oos) and all(float(x) < MIN_WF_OOS_SHARPE for x in oos)
        return False
    except Exception:
        return False


@dataclass
class StrategyStats:
    strategy: str
    symbol: str = ""
    total_trades: int = 0
    wins: int = 0
    losses: int = 0
    win_rate: float = 0.0
    sharpe: float = 0.0
    profit_factor: float = 0.0
    avg_win: float = 0.0
    avg_loss: float = 0.0
    expectancy: float = 0.0
    avg_rr: Optional[float] = None
    enabled: bool = True
    disable_reason: str = ""
    last_updated: str = ""

    def to_dict(self) -> dict:
        return {
            "strategy": self.strategy, "symbol": self.symbol,
            "total_trades": self.total_trades, "wins": self.wins,
            "losses": self.losses, "win_rate": self.win_rate,
            "sharpe": self.sharpe, "profit_factor": self.profit_factor,
            "avg_win": self.avg_win, "avg_loss": self.avg_loss,
            "expectancy": self.expectancy, "avg_rr": self.avg_rr,
            "enabled": self.enabled,
            "disable_reason": self.disable_reason,
            "last_updated": self.last_updated,
        }


class StrategyEvaluator:
    """Tracks per-strategy performance and auto-disables bad performers."""

    def __init__(self, journal_db: Path | None = None, eval_db: Path | None = None):
        self._journal = journal_db or _JOURNAL
        self._eval_db = eval_db or _EVAL_DB
        self._init_eval_db()

    @contextmanager
    def _conn(self):
        con = sqlite3.connect(str(self._eval_db), timeout=5)
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def _init_eval_db(self) -> None:
        with self._conn() as con:
            con.execute("""
                CREATE TABLE IF NOT EXISTS strategy_stats (
                    strategy TEXT NOT NULL,
                    symbol TEXT NOT NULL DEFAULT '',
                    total_trades INTEGER DEFAULT 0,
                    wins INTEGER DEFAULT 0,
                    losses INTEGER DEFAULT 0,
                    win_rate REAL DEFAULT 0,
                    sharpe REAL DEFAULT 0,
                    profit_factor REAL DEFAULT 0,
                    avg_win REAL DEFAULT 0,
                    avg_loss REAL DEFAULT 0,
                    expectancy REAL DEFAULT 0,
                    avg_rr REAL,
                    enabled INTEGER DEFAULT 1,
                    disable_reason TEXT DEFAULT '',
                    last_updated TEXT,
                    PRIMARY KEY (strategy, symbol)
                )
            """)
            con.execute("""
                CREATE TABLE IF NOT EXISTS signal_outcomes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    strategy TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    ticket INTEGER,
                    entry_price REAL,
                    exit_price REAL DEFAULT 0,
                    pnl REAL DEFAULT 0,
                    outcome TEXT DEFAULT 'open',
                    opened_at TEXT,
                    closed_at TEXT,
                    auto_disabled INTEGER DEFAULT 0
                )
            """)
            # Migration: add avg_rr column if an older strategy_stats exists.
            try:
                con.execute("ALTER TABLE strategy_stats ADD COLUMN avg_rr REAL")
            except Exception:
                pass

    def record_signal(self, strategy: str, symbol: str, ticket: int,
                      entry_price: float, opened_at: str | None = None) -> None:
        # Non-empty strategy guarantee: "ensemble" is the existing fallback
        # convention (autonomous.py trigger_strategy default). Covers ""/None/
        # whitespace slipping past callers' .get("strategy", "ensemble").
        strategy = (strategy.strip() if isinstance(strategy, str) else "") or "ensemble"
        try:
            with self._conn() as con:
                con.execute(
                    """INSERT INTO signal_outcomes
                       (strategy, symbol, ticket, entry_price, opened_at)
                       VALUES (?,?,?,?,?)""",
                    (strategy, symbol, ticket, entry_price,
                     opened_at or datetime.now(timezone.utc).isoformat()))
        except Exception as exc:
            logger.warning("record_signal failed: %s", exc)

    def record_outcome(self, ticket: int, exit_price: float, pnl: float,
                       strategy: str = "unknown", symbol: str = "") -> None:
        try:
            with self._conn() as con:
                outcome = "win" if pnl > 0 else ("loss" if pnl < 0 else "breakeven")
                cur = con.execute(
                    """UPDATE signal_outcomes SET exit_price=?, pnl=?, outcome=?,
                       closed_at=? WHERE ticket=?""",
                    (exit_price, pnl, outcome,
                     datetime.now(timezone.utc).isoformat(), ticket))
                if cur.rowcount == 0:
                    # Insert missing signal so compute_stats can track it
                    strategy = (strategy.strip() if isinstance(strategy, str) else "") or "unknown"
                    con.execute(
                        """INSERT INTO signal_outcomes
                           (strategy, symbol, ticket, entry_price, exit_price,
                            pnl, outcome, closed_at)
                           VALUES (?,?,?,?,?,?,?,?)""",
                        (strategy, symbol, ticket, 0.0, exit_price,
                         pnl, outcome, datetime.now(timezone.utc).isoformat()))
        except Exception as exc:
            logger.warning("record_outcome failed: %s", exc)

    def compute_stats(self, strategy: str, symbol: str = "",
                      window_days: int = REVIEW_WINDOW_DAYS) -> StrategyStats:
        stats = StrategyStats(strategy=strategy, symbol=symbol)
        try:
            with self._conn() as con:
                cutoff = (datetime.now(timezone.utc) - timedelta(days=window_days)).isoformat()
                if symbol:
                    rows = con.execute(
                        """SELECT pnl, outcome FROM signal_outcomes
                           WHERE strategy=? AND symbol=? AND closed_at IS NOT NULL
                             AND closed_at >= ?
                           ORDER BY closed_at""",
                        (strategy, symbol, cutoff)).fetchall()
                else:
                    rows = con.execute(
                        """SELECT pnl, outcome FROM signal_outcomes
                           WHERE strategy=? AND closed_at IS NOT NULL
                             AND closed_at >= ?
                           ORDER BY closed_at""",
                        (strategy, cutoff)).fetchall()

                if not rows:
                    return stats

                pnls = [r[0] for r in rows]
                stats.total_trades = len(pnls)
                stats.wins = sum(1 for p in pnls if p > 0)
                stats.losses = sum(1 for p in pnls if p < 0)
                stats.win_rate = stats.wins / stats.total_trades if stats.total_trades > 0 else 0

                if len(pnls) > 1:
                    mean_ret = np.mean(pnls)
                    std_ret = np.std(pnls, ddof=1)
                    if std_ret > 0:
                        stats.sharpe = mean_ret / std_ret * np.sqrt(252)

                gross_profit = sum(p for p in pnls if p > 0)
                gross_loss = abs(sum(p for p in pnls if p < 0))
                stats.profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf')

                avg_win = np.mean([p for p in pnls if p > 0]) if stats.wins > 0 else 0
                avg_loss = np.mean([p for p in pnls if p < 0]) if stats.losses > 0 else 0
                stats.avg_win = avg_win
                stats.avg_loss = avg_loss
                stats.expectancy = (stats.win_rate * avg_win + (1 - stats.win_rate) * avg_loss)

                if stats.total_trades >= MIN_TRADES:
                    if stats.sharpe < MIN_SHARPE:
                        stats.enabled = False
                        stats.disable_reason = f"Sharpe {stats.sharpe:.2f} < {MIN_SHARPE}"
                    elif stats.win_rate < MIN_WIN_RATE:
                        stats.enabled = False
                        stats.disable_reason = f"Win rate {stats.win_rate:.1%} < {MIN_WIN_RATE:.0%}"

                stats.last_updated = datetime.now(timezone.utc).isoformat()
                stats.avg_rr = self._journal_avg_rr(strategy, symbol)

                con.execute(
                    """INSERT OR REPLACE INTO strategy_stats
                       (strategy, symbol, total_trades, wins, losses, win_rate,
                        sharpe, profit_factor, avg_win, avg_loss, expectancy,
                        avg_rr, enabled, disable_reason, last_updated)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (stats.strategy, stats.symbol, stats.total_trades,
                     stats.wins, stats.losses, stats.win_rate, stats.sharpe,
                     stats.profit_factor, stats.avg_win, stats.avg_loss,
                     stats.expectancy, stats.avg_rr, int(stats.enabled),
                     stats.disable_reason, stats.last_updated))

        except Exception as exc:
            logger.warning("compute_stats failed for %s: %s", strategy, exc)

        return stats

    def is_strategy_enabled(self, strategy: str, symbol: str = "") -> bool:
        # P3 triage: WF-proven-bad is disabled before any live trade.
        if wf_proven_bad(strategy):
            logger.warning("WF triage auto-disabled %s (all OOS Sharpe < %.1f)",
                           strategy, MIN_WF_OOS_SHARPE)
            return False
        try:
            with self._conn() as con:
                row = con.execute(
                    "SELECT enabled FROM strategy_stats WHERE strategy=? AND symbol=?",
                    (strategy, symbol)).fetchone()
                if row:
                    return bool(row[0])
                logger.warning(
                    "No strategy_stats row for %s/%s — treating as disabled "
                    "(missing eligibility evidence is DENY)",
                    strategy, symbol or "*",
                )
                return False
        except Exception as exc:
            logger.warning(
                "strategy_stats read failed for %s/%s: %s — disabled (fail closed)",
                strategy, symbol or "*", exc,
            )
            return False

    def _journal_avg_rr(self, strategy: str, symbol: str = "") -> Optional[float]:
        """R-multiple (reward:risk) per trade, derived from the real journal.

        Direction is inferred from sign of (exit - entry); risk is |entry - sl|.
        Returns ``None`` when no qualifying closed trades exist, and skips rows
        with no measured exit so an unrecorded close cannot manufacture a ratio.
        """
        if not self._journal.exists():
            return None
        try:
            con = sqlite3.connect(str(self._journal), timeout=5)
            con.row_factory = sqlite3.Row
            try:
                if symbol:
                    rows = con.execute(
                        """SELECT sl, entry, exit_price FROM trades
                           WHERE strategy=? AND symbol=? AND close_time IS NOT NULL AND source='live'
                             AND pnl IS NOT NULL AND pnl != 0.0
                             AND exit_price IS NOT NULL AND exit_price != 0.0""",
                        (strategy, symbol)).fetchall()
                else:
                    rows = con.execute(
                        """SELECT sl, entry, exit_price FROM trades
                           WHERE strategy=? AND close_time IS NOT NULL AND source='live'
                             AND pnl IS NOT NULL AND pnl != 0.0
                             AND exit_price IS NOT NULL AND exit_price != 0.0""",
                        (strategy,)).fetchall()
            finally:
                con.close()
        except Exception as exc:
            logger.debug("journal_avg_rr read failed for %s: %s", strategy, exc)
            return None

        rrs = []
        for r in rows:
            try:
                sl = float(r["sl"] or 0)
                entry = float(r["entry"] or 0)
                exit_px = float(r["exit_price"] or 0)
            except (TypeError, ValueError):
                continue
            risk = abs(entry - sl)
            if sl > 0 and entry > 0 and risk > 0 and exit_px > 0:
                rrs.append(abs(exit_px - entry) / risk)
        return round(sum(rrs) / len(rrs), 3) if rrs else None

    def get_all_stats(self, window_days: int = REVIEW_WINDOW_DAYS) -> list[dict]:
        try:
            with self._conn() as con:
                pairs = con.execute(
                    "SELECT DISTINCT strategy, symbol FROM signal_outcomes").fetchall()
                out = [self.compute_stats(s, sym or "", window_days=window_days).to_dict()
                       for s, sym in pairs]
                strategies = {s for s, _ in pairs}
                out += [self.compute_stats(s, window_days=window_days).to_dict()
                        for s in strategies]
                return out
        except Exception:
            return []

    def review_all(self) -> list[dict]:
        report = []
        try:
            with self._conn() as con:
                pairs = con.execute(
                    "SELECT DISTINCT strategy, symbol FROM signal_outcomes").fetchall()

            seen = set()
            for strategy, symbol in pairs:
                stats = self.compute_stats(strategy, symbol or "")
                report.append(stats.to_dict())
                if not stats.enabled:
                    logger.warning(
                        "AUTO-DISABLED %s/%s: %s (trades=%d, sharpe=%.2f, win_rate=%.1f%%)",
                        strategy, symbol, stats.disable_reason,
                        stats.total_trades, stats.sharpe, stats.win_rate * 100)
                    # T1 bridge: propagate evaluator verdict into lifecycle so
                    # StrategyRegistry.create(lifecycle=...) blocks it. Lazy import: no cycle.
                    try:
                        from quant_nanggroe.engine.strategy_lifecycle import StrategyLifecycleManager
                        StrategyLifecycleManager().mark_killed(
                            strategy,
                            f"evaluator: {stats.disable_reason}",
                            # `compute_stats` filters `signal_outcomes` by this
                            # exact strategy (and symbol), so the rows the
                            # verdict was computed from belong to it. Without
                            # an explicit basis the lifecycle guard refuses
                            # every evaluator kill and the verdict never lands.
                            attributable=True,
                        )
                    except Exception as exc:
                        logger.warning("lifecycle propagate failed for %s: %s", strategy, exc)
            for (strategy,) in { (s,) for s, _ in pairs }:
                if strategy in seen:
                    continue
                seen.add(strategy)
                stats = self.compute_stats(strategy)
                report.append(stats.to_dict())
                if not stats.enabled:
                    logger.warning(
                        "AUTO-DISABLED %s: %s (trades=%d, sharpe=%.2f, win_rate=%.1f%%)",
                        strategy, stats.disable_reason,
                        stats.total_trades, stats.sharpe, stats.win_rate * 100)

        except Exception as exc:
            logger.warning("review_all failed: %s", exc)

        return report
