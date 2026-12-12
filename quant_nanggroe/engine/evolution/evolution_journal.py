"""Append-only SQLite journal for evolution loop.

Tracks closed trades, evolution runs, and strategy snapshots.
All tables use INTEGER PRIMARY KEY for auto-increment.
"""

from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_JDBC_DATETIME = "YYYY-MM-DDTHH:MM:SS.sss"  # ISO-8601 format


_DDL = """
CREATE TABLE IF NOT EXISTS closed_trades (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp       TEXT    NOT NULL,
    symbol          TEXT    NOT NULL,
    strategy        TEXT    NOT NULL,
    timeframe       TEXT,
    direction       TEXT    NOT NULL,
    entry_price     REAL,
    exit_price      REAL,
    pnl             REAL,
    pnl_pct         REAL,
    hold_hours      REAL,
    spread          REAL,
    entry_reason    TEXT,
    sl_type         TEXT,
    tags            TEXT
);

CREATE TABLE IF NOT EXISTS evolution_runs (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp         TEXT    NOT NULL,
    trigger           TEXT,
    account           TEXT,
    total_strategies  INTEGER DEFAULT 0,
    active_after      INTEGER DEFAULT 0,
    disabled_count    INTEGER DEFAULT 0,
    evolved_count     INTEGER DEFAULT 0,
    promoted_count    INTEGER DEFAULT 0,
    status            TEXT    DEFAULT 'pending'
);

CREATE TABLE IF NOT EXISTS strategy_snapshots (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id          INTEGER NOT NULL,
    strategy_name   TEXT    NOT NULL,
    timeframe       TEXT,
    sharpe          REAL,
    sortino         REAL,
    win_rate        REAL,
    profit_factor   REAL,
    max_drawdown    REAL,
    avg_return      REAL,
    trade_count     INTEGER DEFAULT 0,
    action          TEXT,
    action_reason   TEXT,
    FOREIGN KEY (run_id) REFERENCES evolution_runs(id)
);

CREATE INDEX IF NOT EXISTS idx_closed_trades_strategy ON closed_trades(strategy);
CREATE INDEX IF NOT EXISTS idx_closed_trades_timestamp ON closed_trades(timestamp);
CREATE INDEX IF NOT EXISTS idx_snapshots_run_id ON strategy_snapshots(run_id);
"""


class EvolutionJournal:
    """Append-only SQLite journal for evolution loop data."""

    def __init__(self, path: str | Path = "") -> None:
        if not path:
            path = Path(__file__).resolve().parents[2] / "data" / "evolution_journal.db"
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._trade_source = "unread"
        self._init_db()

    # ── Connection management ────────────────────────────────────────

    @property
    def _conn(self) -> sqlite3.Connection:
        """Thread-local connection."""
        conn: sqlite3.Connection | None = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(str(self._path))
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            self._local.conn = conn
        return conn

    def _init_db(self) -> None:
        self._conn.executescript(_DDL)
        self._conn.commit()

    def close(self) -> None:
        conn: sqlite3.Connection | None = getattr(self._local, "conn", None)
        if conn is not None:
            conn.close()
            self._local.conn = None

    # ── closed_trades ─────────────────────────────────────────────────

    def record_trade(self, trade: dict[str, Any]) -> int:
        """Insert a closed trade. Returns row id."""
        now = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        stmt = """INSERT INTO closed_trades
            (timestamp, symbol, strategy, timeframe, direction,
             entry_price, exit_price, pnl, pnl_pct, hold_hours,
             spread, entry_reason, sl_type, tags)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"""
        cur = self._conn.execute(stmt, (
            trade.get("timestamp", now),
            trade.get("symbol", ""),
            trade.get("strategy", ""),
            trade.get("timeframe"),
            trade.get("direction", ""),
            trade.get("entry_price"),
            trade.get("exit_price"),
            trade.get("pnl"),
            trade.get("pnl_pct"),
            trade.get("hold_hours"),
            trade.get("spread"),
            trade.get("entry_reason"),
            trade.get("sl_type"),
            trade.get("tags"),
        ))
        self._conn.commit()
        return cur.lastrowid  # type: ignore[return-value]

    def get_recent_trades(
        self, strategy_name: str, limit: int = 20
    ) -> list[dict[str, Any]]:
        """Return most recent closed trades for a strategy.

        Falls back to the canonical journal when the evolution table has
        nothing, for the same reason `closed_trades` does: without it every
        per-strategy scan returned trade_count 0 and the evolution loop read
        as a system with no track record rather than one that reads a
        different table.
        """
        cur = self._conn.execute(
            "SELECT * FROM closed_trades WHERE strategy=? ORDER BY id DESC LIMIT ?",
            (strategy_name, limit),
        )
        local = [dict(r) for r in cur.fetchall()]
        if local:
            self._trade_source = "evolution_journal"
            return local

        from quant_nanggroe.engine.evolution.trade_journal_source import (
            read_qualifying_closed_trades,
        )

        self._trade_source = "qna_trade_journal"
        return [
            t for t in read_qualifying_closed_trades()
            if t["strategy"] == strategy_name
        ][:limit]

    def get_strategy_stats(self, strategy_name: str) -> dict[str, Any]:
        """Return aggregate stats for a strategy from all closed trades."""
        cur = self._conn.execute(
            """SELECT
                COUNT(*)                                         AS trade_count,
                COALESCE(AVG(pnl), 0.0)                         AS avg_pnl,
                COALESCE(AVG(pnl_pct), 0.0)                     AS avg_pnl_pct,
                COALESCE(SUM(CASE WHEN pnl > 0 THEN 1 ELSE 0 END), 0) AS wins,
                COALESCE(SUM(CASE WHEN pnl <= 0 THEN 1 ELSE 0 END), 0) AS losses
               FROM closed_trades
               WHERE strategy=?""",
            (strategy_name,),
        )
        row = cur.fetchone()
        if row is None or row["trade_count"] == 0:
            return {"trade_count": 0, "win_rate": 0.0, "avg_pnl": 0.0}

        win_rate = row["wins"] / row["trade_count"] if row["trade_count"] else 0.0
        return {
            "trade_count": row["trade_count"],
            "wins": row["wins"],
            "losses": row["losses"],
            "win_rate": round(win_rate, 4),
            "avg_pnl": round(row["avg_pnl"], 4),
            "avg_pnl_pct": round(row["avg_pnl_pct"], 4),
        }

    def all_trades(self, limit: int = 1000) -> list[dict[str, Any]]:
        """Return recent trades across all strategies."""
        cur = self._conn.execute(
            "SELECT * FROM closed_trades ORDER BY id DESC LIMIT ?", (limit,)
        )
        return [dict(r) for r in cur.fetchall()]

    def closed_trades(self, limit: int | None = None) -> list[dict[str, Any]]:
        """Return closed trades for the evolution gate, newest first.

        `closed_trades` is written only by `record_trade`, whose single call
        site lives in a module the live daemon never imports, so this table is
        empty in practice and always has been. The trades are real: they live
        in the canonical journal that `journal_sync` fills from MT5.

        So the gate reads the canonical journal whenever the evolution table
        has nothing, and this method records which source it used. The
        fallback is read-only and raises if the canonical path cannot be
        verified — it never returns a silent empty list, which would be
        indistinguishable from "no trades yet".
        """
        local = self.all_trades(limit=limit if limit is not None else 5000)
        if local:
            self._trade_source = "evolution_journal"
            return local if limit is None else local[:limit]

        from quant_nanggroe.engine.evolution.trade_journal_source import (
            read_qualifying_closed_trades,
        )

        self._trade_source = "qna_trade_journal"
        return read_qualifying_closed_trades(limit=limit)

    @property
    def trade_source(self) -> str:
        """Name of the source `closed_trades` last resolved from."""
        return self._trade_source

    @property
    def broker_reconciled(self) -> bool:
        """Whether every closed row carries a broker-measured result.

        This is the gate ``autonomous._run_evolution_cycle`` reads before it
        may apply a disable or weight change. It is structural, not a
        statement reconciliation: a closed row with ``pnl IS NULL``,
        ``pnl = 0.0``, or ``outcome='unresolved'`` is an exit the broker never
        measured, and one such row is enough to keep every performance-derived
        action off. Zero qualifying rows is also not authoritative — "no
        trades yet" is not "all trades reconciled".

        The ``pnl = 0.0`` rule matches ``trade_journal_source._QUALIFYING_SQL``.
        Without it the gate could return True while ``closed_trades()`` returns
        an empty list, so evolution would weight-change on a trade list of
        length zero. The journal carries no broker deal identifier, so this
        predicate cannot prove a deal tag; it only proves the row was measured.
        """
        from quant_nanggroe.engine.evolution.trade_journal_source import (
            _connect_ro,
            canonical_journal_path,
        )

        path = canonical_journal_path()
        conn = _connect_ro(path)
        try:
            closed, unmeasured = conn.execute(
                "SELECT "
                " COUNT(*) FILTER (WHERE close_time IS NOT NULL AND close_time > 0), "
                " COUNT(*) FILTER (WHERE close_time IS NOT NULL AND close_time > 0 "
                "   AND (pnl IS NULL OR pnl = 0.0 OR outcome = 'unresolved')) "
                "FROM trades"
            ).fetchone()
        finally:
            conn.close()
        return bool(closed) and not unmeasured

    def strategy_buckets(self) -> dict[str, int]:
        """Qualifying closed trades per strategy, `unknown` bucket included."""
        from quant_nanggroe.engine.evolution.trade_journal_source import (
            strategy_buckets as _buckets,
        )

        return _buckets(self.closed_trades())

    # ── evolution_runs ────────────────────────────────────────────────

    def record_run(self, run: dict[str, Any]) -> int:
        """Insert an evolution run. Returns row id."""
        now = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        stmt = """INSERT INTO evolution_runs
            (timestamp, trigger, account, total_strategies,
             active_after, disabled_count, evolved_count, promoted_count, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"""
        cur = self._conn.execute(stmt, (
            run.get("timestamp", now),
            run.get("trigger", ""),
            run.get("account", ""),
            run.get("total_strategies", 0),
            run.get("active_after", 0),
            run.get("disabled_count", 0),
            run.get("evolved_count", 0),
            run.get("promoted_count", 0),
            run.get("status", "pending"),
        ))
        self._conn.commit()
        return cur.lastrowid  # type: ignore[return-value]

    def get_last_run(self) -> dict[str, Any] | None:
        """Return most recent evolution run."""
        cur = self._conn.execute(
            "SELECT * FROM evolution_runs ORDER BY id DESC LIMIT 1"
        )
        row = cur.fetchone()
        return dict(row) if row else None

    def get_recent_runs(self, limit: int = 10) -> list[dict[str, Any]]:
        """Return recent evolution runs."""
        cur = self._conn.execute(
            "SELECT * FROM evolution_runs ORDER BY id DESC LIMIT ?", (limit,)
        )
        return [dict(r) for r in cur.fetchall()]

    # ── strategy_snapshots ────────────────────────────────────────────

    def record_snapshot(self, snapshot: dict[str, Any]) -> int:
        """Insert a strategy snapshot linked to a run. Returns row id."""
        stmt = """INSERT INTO strategy_snapshots
            (run_id, strategy_name, timeframe, sharpe, sortino,
             win_rate, profit_factor, max_drawdown, avg_return,
             trade_count, action, action_reason)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"""
        cur = self._conn.execute(stmt, (
            snapshot.get("run_id", 0),
            snapshot.get("strategy_name", ""),
            snapshot.get("timeframe"),
            snapshot.get("sharpe"),
            snapshot.get("sortino"),
            snapshot.get("win_rate"),
            snapshot.get("profit_factor"),
            snapshot.get("max_drawdown"),
            snapshot.get("avg_return"),
            snapshot.get("trade_count", 0),
            snapshot.get("action"),
            snapshot.get("action_reason"),
        ))
        self._conn.commit()
        return cur.lastrowid  # type: ignore[return-value]

    def get_snapshots(self, run_id: int) -> list[dict[str, Any]]:
        """Return all snapshots for an evolution run."""
        cur = self._conn.execute(
            "SELECT * FROM strategy_snapshots WHERE run_id=? ORDER BY id",
            (run_id,),
        )
        return [dict(r) for r in cur.fetchall()]

    # ── Dashboard helpers ─────────────────────────────────────────────

    def get_summary_stats(self) -> dict[str, Any]:
        """Return aggregate stats for the dashboard evolution status card."""
        cur = self._conn.execute(
            "SELECT COUNT(*) AS cnt, COALESCE(SUM(pnl), 0.0) AS total_pnl FROM closed_trades"
        )
        trade_row = cur.fetchone()
        total_trades = trade_row["cnt"] if trade_row else 0
        total_pnl = round(trade_row["total_pnl"], 2) if trade_row else 0.0

        cur = self._conn.execute(
            "SELECT COUNT(*) AS cnt FROM strategy_snapshots WHERE action='keep'"
        )
        active_row = cur.fetchone()
        active = active_row["cnt"] if active_row else 0

        cur = self._conn.execute(
            "SELECT COUNT(*) AS cnt FROM strategy_snapshots WHERE action IN ('disable', 'evolve')"
        )
        disabled_row = cur.fetchone()
        disabled = disabled_row["cnt"] if disabled_row else 0

        last_run = self.get_last_run()
        last_run_timestamp = last_run["timestamp"] if last_run else None

        return {
            "total_trades": total_trades,
            "active_strategies": active,
            "disabled_count": disabled,
            "last_run": last_run_timestamp,
            "total_pnl": total_pnl,
        }

    def get_latest_snapshots(self, limit: int = 50) -> list[dict[str, Any]]:
        """Return recent strategy_snapshots joined with evolution_runs timestamp."""
        cur = self._conn.execute(
            """SELECT s.*, r.timestamp AS run_timestamp, r.trigger AS run_trigger
               FROM strategy_snapshots s
               JOIN evolution_runs r ON r.id = s.run_id
               ORDER BY s.id DESC LIMIT ?""",
            (limit,),
        )
        return [dict(r) for r in cur.fetchall()]
