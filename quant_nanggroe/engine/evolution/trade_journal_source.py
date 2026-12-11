"""Canonical closed-trade source for the evolution gate.

`evolution_journal.db` stays at zero rows permanently, and the reason is
structural rather than accidental: `closed_trades` is written by exactly one
statement, `EvolutionJournal.record_trade`
(`engine/evolution/evolution_journal.py:110`), reached only through
`ClosedTradeHandler.record_trade`
(`engine/evolution/closed_trade_handler.py:28`), whose single call site is
`hedge_fund/portfolio/main.py:963` — a module the live daemon never imports.
`EvolutionScheduler.should_run` then refuses forever on its "20 closed trades"
floor while the trades themselves sit in the canonical journal, unread.

This module is that read. Three properties the loop depends on:

* **The path is verified, not trusted.** It is taken from the single owner of
  the decision (`journal_sync.JOURNAL_DB`) and then checked structurally. A
  0-row, different-schema decoy also exists at repo-root `data/`, and reading
  it is silent — every count simply renders as zero, which is the failure this
  module exists to end. A wrong path raises.
* **Only an observed exit counts.** A real `close_time` and a real non-zero
  `pnl`. An open row, an unresolved exit (`pnl IS NULL`) and a stored `0.0` are
  three distinct facts, and none of them is a closed trade with a result.
* **The journal is opened `mode=ro` and never written.**

Unresolved attribution is kept as an explicit `unknown` bucket and never folded
into a named strategy: an absent signal replaced by a name makes attribution
look complete when it is not.
"""

from __future__ import annotations

import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger("QNA.Evolution.TradeSource")

#: The explicit bucket for a trade whose originating strategy cannot be
#: recovered. Visible in every output; never renamed into a real strategy.
UNKNOWN_STRATEGY = "unknown"

#: Columns the canonical journal must expose. The decoy carries
#: `status`/`timestamp` instead, so this probe catches a wrong path even if the
#: directory layout somehow matched.
_REQUIRED_COLUMNS = frozenset({"close_time", "pnl", "strategy", "side"})

# A trade qualifies for evolution only if it is genuinely closed with a real
# result. `close_time > 0` rejects an unpopulated epoch; `pnl <> 0.0` rejects a
# fabricated zero standing in for an exit the broker never reported.
_QUALIFYING_SQL = (
    "SELECT ticket, strategy, symbol, side, entry, open_time, close_time, "
    "exit_price, pnl, comment, magic, tf_category, outcome "
    "FROM trades "
    "WHERE close_time IS NOT NULL AND close_time > 0 "
    "AND pnl IS NOT NULL AND pnl <> 0.0 "
    "ORDER BY close_time DESC"
)

_SELECT = (
    "ticket, strategy, symbol, side, entry, open_time, close_time, "
    "exit_price, pnl, comment, magic, tf_category, outcome"
)


class TradeJournalPathError(RuntimeError):
    """The canonical trade journal could not be resolved with certainty.

    Raised rather than warned: a silent fallback to a zero-row journal is the
    defect being repaired, and it is indistinguishable from "no trades yet".
    """


def canonical_journal_path() -> Path:
    """Return the one canonical trade journal path, verified structurally.

    Raises TradeJournalPathError if the resolved path is missing, does not sit
    at `<package>/data/qna_trade_journal.db`, or lacks the schema this reader
    depends on.
    """
    from quant_nanggroe.engine.journal_sync import JOURNAL_DB

    path = Path(JOURNAL_DB).resolve()

    if path.name != "qna_trade_journal.db":
        raise TradeJournalPathError(
            f"canonical journal resolved to {path}: unexpected filename; "
            f"refusing to read a path that is not qna_trade_journal.db"
        )
    if path.parent.name != "data" or path.parent.parent.name != "quant_nanggroe":
        raise TradeJournalPathError(
            f"canonical journal resolved to {path}, which is not "
            f"<package>/data/qna_trade_journal.db. The repo-root data/ copy is "
            f"a 0-row, different-schema decoy. Refusing to read it."
        )
    if not path.exists():
        raise TradeJournalPathError(f"canonical journal not found: {path}")

    return path


def _connect_ro(path: Path) -> sqlite3.Connection:
    """Open the journal strictly read-only."""
    conn = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _verify_schema(conn: sqlite3.Connection, path: Path) -> None:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(trades)")}
    missing = _REQUIRED_COLUMNS - cols
    if missing:
        raise TradeJournalPathError(
            f"journal at {path} lacks the columns this reader requires "
            f"({', '.join(sorted(missing))}); it is not the canonical schema"
        )


def _iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat(
        timespec="seconds"
    )


def _normalise(row: sqlite3.Row) -> dict[str, Any]:
    """Map a canonical journal row onto the evolution journal's schema.

    Emitting the SAME keys as `EvolutionJournal.closed_trades` means every
    downstream consumer (`EvolutionScheduler`, `PerformanceScanner`, the
    `/api/evolution` routes) keeps working unchanged.
    """
    entry = float(row["entry"] or 0.0)
    exit_price = float(row["exit_price"] or 0.0)
    side = (row["side"] or "").strip().lower()

    # Real return for the Sharpe series. `pnl_pct` is a plain percentage of
    # the entry price, signed by side: a short that fell made money.
    pnl_pct = 0.0
    if entry > 0 and exit_price > 0:
        move = (exit_price - entry) / entry * 100.0
        pnl_pct = -move if side == "sell" else move

    open_time = float(row["open_time"] or 0.0)
    close_time = float(row["close_time"] or 0.0)
    hold_hours = (close_time - open_time) / 3600.0 if open_time > 0 else 0.0

    return {
        "timestamp": _iso(close_time),
        "symbol": row["symbol"] or "",
        "strategy": _strategy_bucket(row["strategy"]),
        "timeframe": row["tf_category"] or "",
        "direction": side,
        "entry_price": entry,
        "exit_price": exit_price,
        "pnl": float(row["pnl"]),
        "pnl_pct": round(pnl_pct, 6),
        "hold_hours": round(hold_hours, 4),
        "spread": 0.0,
        "entry_reason": f"ticket:{row['ticket']}",
        "sl_type": None,
        "tags": f"outcome={row['outcome']} magic={row['magic']} "
                f"comment={row['comment']!r}",
    }


def _strategy_bucket(raw: Any) -> str:
    """Keep an unresolved origin unresolved.

    An empty or `unknown` journal strategy becomes the explicit `unknown`
    bucket. It is never substituted with a named strategy, and never dropped,
    so it stays countable in the operator's output.
    """
    name = (str(raw) if raw is not None else "").strip()
    return name or UNKNOWN_STRATEGY


def read_qualifying_closed_trades(limit: int | None = None) -> list[dict[str, Any]]:
    """Return real closed trades from the canonical journal.

    Args:
        limit: Cap on returned rows, newest first. `None` returns all.

    Raises:
        TradeJournalPathError: the canonical path could not be verified, or
            the file is not the canonical schema. Never degrades to [] — an
            empty list is what "no trades yet" looks like, which is the exact
            ambiguity this module removes.
    """
    path = canonical_journal_path()
    conn = _connect_ro(path)
    try:
        _verify_schema(conn, path)
        rows = conn.execute(_QUALIFYING_SQL).fetchall()
    finally:
        conn.close()

    if limit is not None:
        rows = rows[: max(0, int(limit))]
    return [_normalise(r) for r in rows]


def strategy_buckets(trades: list[dict[str, Any]]) -> dict[str, int]:
    """Count qualifying trades per strategy bucket, `unknown` included."""
    counts: dict[str, int] = {}
    for t in trades:
        counts[t["strategy"]] = counts.get(t["strategy"], 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))
