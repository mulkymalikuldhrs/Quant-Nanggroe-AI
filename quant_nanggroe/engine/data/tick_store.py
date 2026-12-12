"""Tick Store (T1) — SQLite tick tape for replay and TCA.

The 1s ``CandleScheduler._tick_loop`` observes every tick but persists
nothing, so replays, slippage audits, and arrival-price TCA are impossible.
This module is the storage half: ``record_tick`` appends (symbol, bid, ask,
timestamp); ``replay`` streams ticks back for a window; ``prune`` enforces
retention. Scheduler wiring is intentionally separate (next step) — the
store is usable standalone today.

SQLite (not TimescaleDB): zero new infra, same pattern as
``engine/trade_history.py``. Graduate to hypertables when volume demands.
"""

from __future__ import annotations

import logging
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).resolve().parents[2] / "data" / "ticks.db"
DEFAULT_RETENTION_DAYS = 90


@dataclass
class Tick:
    symbol: str
    bid: float
    ask: float
    ts: float = 0.0

    def __post_init__(self):
        if not self.ts:
            self.ts = time.time()

    @property
    def mid(self) -> float:
        return (self.bid + self.ask) / 2.0

    @property
    def spread(self) -> float:
        return self.ask - self.bid


class TickStore:
    """Append-only tick tape with windowed replay."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self._db_path = Path(db_path) if db_path else DB_PATH
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._conn() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS ticks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    bid REAL NOT NULL,
                    ask REAL NOT NULL,
                    ts REAL NOT NULL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_ticks_sym_ts ON ticks(symbol, ts)")

    def record_tick(self, tick: Tick) -> int:
        """Append one tick. Returns row id."""
        with self._conn() as conn:
            cur = conn.execute(
                "INSERT INTO ticks (symbol, bid, ask, ts) VALUES (?, ?, ?, ?)",
                (tick.symbol, tick.bid, tick.ask, tick.ts),
            )
            return cur.lastrowid or 0

    def replay(
        self,
        symbol: str,
        start_ts: float,
        end_ts: float,
        limit: int = 100_000,
    ) -> list[Tick]:
        """Ticks for symbol in [start_ts, end_ts], oldest first."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT symbol, bid, ask, ts FROM ticks "
                "WHERE symbol = ? AND ts >= ? AND ts <= ? "
                "ORDER BY ts ASC LIMIT ?",
                (symbol, start_ts, end_ts, limit),
            ).fetchall()
            return [Tick(r["symbol"], r["bid"], r["ask"], r["ts"]) for r in rows]

    def count(self, symbol: Optional[str] = None) -> int:
        with self._conn() as conn:
            if symbol:
                row = conn.execute(
                    "SELECT COUNT(*) AS c FROM ticks WHERE symbol = ?", (symbol,)
                ).fetchone()
            else:
                row = conn.execute("SELECT COUNT(*) AS c FROM ticks").fetchone()
            return int(row["c"]) if row else 0

    def prune(self, retention_days: int = DEFAULT_RETENTION_DAYS) -> int:
        """Delete ticks older than retention. Returns rows removed."""
        cutoff = time.time() - retention_days * 86400.0
        with self._conn() as conn:
            cur = conn.execute("DELETE FROM ticks WHERE ts < ?", (cutoff,))
            return cur.rowcount


__all__ = ["Tick", "TickStore", "DB_PATH", "DEFAULT_RETENTION_DAYS"]
