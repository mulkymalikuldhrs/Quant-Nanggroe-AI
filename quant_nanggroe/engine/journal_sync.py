"""MT5 -> Journal Sync - closes the feedback loop."""
from __future__ import annotations

import logging
import os
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger("QNA.JournalSync")
_DEFAULT_JOURNAL_DB = Path(__file__).resolve().parents[1] / "data" / "qna_trade_journal.db"
_JOURNAL_DB = _DEFAULT_JOURNAL_DB
# Public canonical handle. Five modules used to re-derive this path
# independently and two of them derived the repo-root `data/` copy, which holds
# a stale 0-row journal. Import this instead of recomputing it.
JOURNAL_DB = _JOURNAL_DB
# An exit the broker never reported. Stored with pnl IS NULL and counted
# separately by every aggregate: a measured 0.0 and an unobserved exit are
# different facts and must never render as the same number.
OUTCOME_UNRESOLVED = "unresolved"
OUTCOME_WIN = "win"
OUTCOME_LOSS = "loss"
OUTCOME_BREAKEVEN = "breakeven"
OUTCOME_OPEN = "open"
# Outcomes whose pnl is a real observation of the exit. Anything else is
# excluded from P&L statistics and reported as an unmeasured exit.
MEASURED_OUTCOMES = (OUTCOME_WIN, OUTCOME_LOSS, OUTCOME_BREAKEVEN)
_LAST_SYNC_KEY = "last_sync_ts"
_DEAL_TYPE_BUY = 0
_DEAL_ENTRY_IN = 0
_DEAL_ENTRY_OUT = 1
_DEAL_ENTRY_INOUT = 2
_DEAL_ENTRY_OUT_BY = 3

# Reverse lookup comes from the canonical registry so a magic stamped at send
# time and a magic read back at sync time can never disagree. The fixed
# entries below are the producers that predate the registry and are already
# present in the journal; derived magics are added lazily by
# magic_registry.strategy_for_magic.
import re

from quant_nanggroe.engine.evolution.signal_trade_linkage import (  # noqa: E402
    DEFAULT_CLOCK_OFFSET,
    DEFAULT_FILL_WINDOW,
    DEFAULT_PAST_TOLERANCE,
    linkage_report,
    open_time_in_utc,
    plan_links,
)
from quant_nanggroe.engine.magic_registry import (  # noqa: E402
    UNKNOWN_MAGIC,
    magic_for_strategy,
    strategy_for_magic,
)
from quant_nanggroe.engine.symbol_meta import (  # noqa: E402
    DEFAULT_TICKS,
    _base_symbol,
    price_tolerance_for,
    symbols_compatible,
    tick_size_for,
)

_KNOWN = [
    "aroon", "smc", "ensemble", "amdx", "kaufman", "mean_rev",
    "multi_timeframe", "trend_follow", "momentum", "scalp",
    "day", "swing", "trailing_stop", "ict", "algebra",
    "hedge_fund_v3", "hedge_fund_multipair", "exchange_mt5_broker",
]

# The legacy default magic. 706 of 723 journal rows carry it, so it says
# "this deal was not tagged" rather than "this deal was ensemble". Resolving it
# to a strategy name manufactured attribution out of an absent signal.
_LEGACY_DEFAULT_MAGIC = 888888

# ── The evidence predicate for "this exit was actually observed" ────────────
#
# ONE definition, used by the migration, the sync summary and the stats query,
# so the three can never disagree about which rows are unmeasured. They did:
# the sync path counted `pnl IS NOT NULL` (722) while the stats path counted the
# evidence (358), and a comment at the stats site asserted they never could.
#
# `exit_price` is the discriminator, not `pnl`. A real exit price with a
# MEASURED 0.0 is a genuine breakeven and must be preserved -- collapsing that
# would destroy real information to fix a bookkeeping problem. A zero/zero row
# is an exit the broker never reported, stored as a fabricated zero.
_UNMEASURED_EXIT_SQL = (
    "(pnl IS NULL OR pnl = 0.0) AND (exit_price IS NULL OR exit_price = 0.0)"
)

# The complement: an exit we actually witnessed. The positive exit price is
# what makes a zero PnL a breakeven rather than an absence. The parentheses are
# load-bearing: "NOT " + SQL parses as (NOT (pnl ...)) AND (exit ...), which
# classifies every priced exit as unmeasured and yields a zero denominator.
_MEASURED_EXIT_SQL = "NOT (" + _UNMEASURED_EXIT_SQL + ")"

# Word-boundary match, not substring. The previous `if k in c` matched 'day'
# inside 'intraday', which was the sole source of the one-row 'day' bucket, and
# would map 'ict' out of 'strict' or 'predict'.
_KNOWN_RE = re.compile(
    r"(?<![a-z0-9])(" + "|".join(sorted(map(re.escape, _KNOWN), key=len, reverse=True)) + r")(?![a-z0-9])"
)

def _get_db() -> Path:
    """Write target for journal mutations.

    Precedence:
    1. A test that monkeypatched `_JOURNAL_DB` wins. That is an explicit,
       per-test statement about where its rows belong.
    2. `QNA_JOURNAL_DB` when set. The suite sets it once per session so a run
       cannot append fixture fills to the operator's real journal —
       `ExecutionManager.execute_order` calls `record_open()` on every fill,
       which used to write straight into
       `quant_nanggroe/data/qna_trade_journal.db` (measured: 128 -> 145 rows in
       one full run).
    3. The real journal.

    Readers must NOT use this: `read_trades()` and `journal_trade_sum()` go
    through `_read_db()` so a redirected write target can never make the real
    journal look empty.
    """
    if _JOURNAL_DB != _DEFAULT_JOURNAL_DB:
        p = _JOURNAL_DB
    else:
        override = os.environ.get("QNA_JOURNAL_DB")
        p = Path(override) if override else _DEFAULT_JOURNAL_DB
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _read_db() -> Path:
    """Read target: always the canonical journal (or the test's own patch).

    Deliberately ignores `QNA_JOURNAL_DB`. A reader redirected to an empty
    fixture database would report "no trades" for a populated journal — the
    exact split-brain this module exists to prevent.
    """
    return _JOURNAL_DB


def read_trades(
    limit: int = 50,
    symbol: str | None = None,
    strategy: str | None = None,
    closed_only: bool = True,
    measured_only: bool = False,
) -> list[dict[str, Any]]:
    """Read trades from the single canonical journal database.

    The trade journal used to be readable from three different locations
    (`quant_nanggroe/data/`, repo-root `data/`, and `paper_state/trades.json`),
    and two of those disagreed by hundreds of rows. Everything that reports
    P&L must come through here so the dashboard and the risk engine cannot
    show different trade histories on the same screen.

    Raises sqlite3.Error on an unreadable journal rather than returning []:
    an empty list is indistinguishable from "no trades yet", which is exactly
    the failure this function exists to stop.
    """
    db = _read_db()
    if not db.exists():
        return []
    clauses: list[str] = []
    params: list[Any] = []
    if closed_only:
        clauses.append("close_time IS NOT NULL")
    if measured_only:
        # Rows whose exit was never observed. Aggregating over them is the
        # defect this schema change exists to stop; listing them is fine,
        # which is why this is opt-in rather than the default.
        clauses.append("pnl IS NOT NULL")
    if symbol:
        clauses.append("symbol = ?")
        params.append(symbol)
    if strategy:
        clauses.append("strategy = ?")
        params.append(strategy)
    sql = "SELECT * FROM trades"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY COALESCE(close_time, open_time) DESC LIMIT ?"
    params.append(int(limit))

    con = sqlite3.connect(str(db))
    try:
        con.row_factory = sqlite3.Row
        rows = con.execute(sql, params).fetchall()
    finally:
        con.close()
    return [dict(r) for r in rows]


def journal_trade_sum() -> float:
    """Realised P&L recorded in the journal, or 0.0 when there is no journal.

    Used as a floor for account value: a total that is lower than realised P&L
    already booked is a reporting bug, not a losing account.
    """
    db = _read_db()
    if not db.exists():
        return 0.0
    con = sqlite3.connect(str(db))
    try:
        row = con.execute("SELECT SUM(pnl) FROM trades").fetchone()
    finally:
        con.close()
    return float(row[0] or 0.0) if row else 0.0


def _migrate_trades_composite_identity(con) -> bool:
    """Rebuild `trades` when it still carries the legacy UNIQUE(ticket).

    SQLite cannot drop an inline column UNIQUE via ALTER TABLE, so the legacy
    schema (``ticket INTEGER UNIQUE``) must be rebuilt: rename, recreate with
    the composite identity ``UNIQUE(broker_id, account_login, ticket)``, copy
    every row, drop the legacy table. A global ticket constraint is not an
    acceptable advisory index: the second account's fill must be *accepted*,
    not collided away.

    Idempotent: keyed on the legacy DDL text in sqlite_master; the new DDL
    does not match and the rebuild is skipped. Row-preserving: ids, tickets,
    timestamps and P&L are copied verbatim; broker_id defaults to 'mt5'.
    """
    row = con.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='trades'"
    ).fetchone()
    if row is None:
        return False  # fresh database: CREATE TABLE below builds the new shape
    sql = row[0] or ""
    if "UNIQUE" not in sql.upper() or "ticket" not in sql.lower():
        return False
    # Only the *inline column* UNIQUE(ticket) is legacy. The new DDL carries a
    # table-level UNIQUE(broker_id, account_login, ticket), which is fine.
    import re as _re
    if not _re.search(r"ticket\s+INTEGER\s+UNIQUE", sql, _re.IGNORECASE):
        return False

    con.execute("PRAGMA foreign_keys=off")
    con.execute("BEGIN")
    try:
        con.execute("DROP INDEX IF EXISTS idx_trades_ticket")
        con.execute("DROP INDEX IF EXISTS idx_trades_account")
        con.execute("ALTER TABLE trades RENAME TO trades_legacy_t192")
        con.execute("""
            CREATE TABLE trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticket INTEGER,
                strategy TEXT DEFAULT 'unknown',
                symbol TEXT NOT NULL,
                side TEXT DEFAULT 'buy',
                entry REAL DEFAULT 0.0,
                sl REAL,
                tp REAL,
                confidence REAL DEFAULT 0.0,
                open_time INTEGER,
                close_time INTEGER,
                exit_price REAL,
                pnl REAL,
                outcome TEXT DEFAULT 'unresolved',
                comment TEXT DEFAULT '',
                hypothesis TEXT DEFAULT '',
                setup_ctx TEXT DEFAULT '',
                close_reason TEXT DEFAULT '',
                hit_type TEXT DEFAULT '',
                market_ctx TEXT DEFAULT '',
                tf_category TEXT DEFAULT 'intraday',
                magic INTEGER DEFAULT 888888,
                source TEXT DEFAULT 'live',
                account_login INTEGER DEFAULT 0,
                broker_id TEXT DEFAULT 'mt5',
                quantity REAL,
                UNIQUE(broker_id, account_login, ticket)
            )
        """)
        # The legacy table may predate any of these columns; select only the
        # columns it actually has and fall back to the DDL defaults for the
        # rest. (Verified: SELECT of a missing column raises in SQLite even
        # inside COALESCE.)
        legacy_cols = {r[1] for r in con.execute(
            "PRAGMA table_info(trades_legacy_t192)")}
        _ALL_COLUMNS = [
            ("id", "id"), ("ticket", "ticket"), ("strategy", "strategy"),
            ("symbol", "symbol"), ("side", "side"), ("entry", "entry"),
            ("sl", "sl"), ("tp", "tp"), ("confidence", "confidence"),
            ("open_time", "open_time"), ("close_time", "close_time"),
            ("exit_price", "exit_price"), ("pnl", "pnl"),
            ("outcome", "outcome"), ("comment", "comment"),
            ("hypothesis", "hypothesis"), ("setup_ctx", "setup_ctx"),
            ("close_reason", "close_reason"), ("hit_type", "hit_type"),
            ("market_ctx", "market_ctx"), ("tf_category", "tf_category"),
            ("magic", "magic"), ("source", "source"), ("quantity", "quantity"),
        ]
        _DEFAULTS = {
            "id": "NULL",
            "ticket": "NULL",
            "strategy": "'unknown'",
            "symbol": "''",
            "side": "'buy'",
            "entry": "0.0",
            "sl": "NULL",
            "tp": "NULL",
            "confidence": "0.0",
            "open_time": "NULL",
            "close_time": "NULL",
            "exit_price": "NULL",
            "pnl": "NULL",
            "outcome": "'unresolved'",
            "comment": "''",
            "hypothesis": "''",
            "setup_ctx": "''",
            "close_reason": "''",
            "hit_type": "''",
            "market_ctx": "''",
            "tf_category": "'intraday'",
            "magic": "888888",
            "source": "'live'",
            "quantity": "NULL",
        }
        dest_cols, sel_cols = [], []
        for name, src in _ALL_COLUMNS:
            dest_cols.append(name)
            sel_cols.append(src if src in legacy_cols else _DEFAULTS[name])
        # Composite-key legs get their documented defaults explicitly.
        dest_cols.append("account_login")
        sel_cols.append("COALESCE(account_login, 0)"
                        if "account_login" in legacy_cols else "0")
        dest_cols.append("broker_id")
        sel_cols.append("COALESCE(broker_id, 'mt5')"
                        if "broker_id" in legacy_cols else "'mt5'")
        con.execute(f"""
            INSERT INTO trades ({', '.join(dest_cols)})
            SELECT {', '.join(sel_cols)}
            FROM trades_legacy_t192
        """)
        con.execute("DROP TABLE trades_legacy_t192")
        con.execute("COMMIT")
        logger.warning(
            "Journal migration T19.2: trades rebuilt with composite identity "
            "(broker_id, account_login, ticket); legacy UNIQUE(ticket) removed"
        )
        return True
    except Exception:
        con.execute("ROLLBACK")
        raise


def _ensure_schema(db_path):
    con = sqlite3.connect(str(db_path))
    con.execute(
        "CREATE TABLE IF NOT EXISTS _sync_meta"
        " (key TEXT PRIMARY KEY, value TEXT)")
    _migrate_trades_composite_identity(con)
    con.execute("""
        CREATE TABLE IF NOT EXISTS trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            -- Ticket is unique WITHIN one (broker_id, account_login) only.
            -- A global UNIQUE(ticket) dropped other accounts' fills (T19.2).
            ticket INTEGER,
            strategy TEXT DEFAULT 'unknown',
            symbol TEXT NOT NULL,
            side TEXT DEFAULT 'buy',
            entry REAL DEFAULT 0.0,
            sl REAL,
            tp REAL,
            confidence REAL DEFAULT 0.0,
            open_time INTEGER,
            close_time INTEGER,
            exit_price REAL,
            -- NULL means "this exit was never observed", which is a
            -- different fact from a measured 0.0. See OUTCOME_UNRESOLVED.
            pnl REAL,
            -- T19.4 PnL provenance components: broker-reported commission
            -- and swap for the close. NULL = not reported by any source;
            -- a measured 0.0 is a real 0.0.
            commission REAL,
            swap REAL,
            outcome TEXT DEFAULT 'unresolved',
            comment TEXT DEFAULT '',
            hypothesis TEXT DEFAULT '',
            setup_ctx TEXT DEFAULT '',
            close_reason TEXT DEFAULT '',
            hit_type TEXT DEFAULT '',
            market_ctx TEXT DEFAULT '',
            tf_category TEXT DEFAULT 'intraday',
            -- The INSERT at sync time writes `magic`, so a journal created by
            -- this DDL must have the column. The real journal carries it via
            -- an ALTER added after the table was first created; without it
            -- here every first sync into a fresh journal raised
            -- "table trades has no column named magic" and wrote nothing.
            magic INTEGER DEFAULT 888888,
            source TEXT DEFAULT 'live',
            -- Broker login that produced the deal. 0 = unknown/legacy row;
            -- rows from different accounts must never be summed as one book.
            account_login INTEGER DEFAULT 0,
            -- Venue identity. One string per broker/venue adapter; 'mt5'
            -- covers every legacy row so the composite key is honest about
            -- its third leg from the first insert.
            broker_id TEXT DEFAULT 'mt5',
    quantity REAL,
            -- The identity of a trade is venue + account + broker ticket.
            -- Ticket alone is only unique within one account: two accounts
            -- (or demo/live pairs) legitimately reuse ticket numbers, and a
            -- global UNIQUE(ticket) silently dropped the second account's
            -- fill. NULL tickets (never broker-assigned) are exempt.
            UNIQUE(broker_id, account_login, ticket)
        )
    """)
    con.execute("CREATE INDEX IF NOT EXISTS idx_trades_ticket ON trades(ticket)")
    con.execute("CREATE INDEX IF NOT EXISTS idx_trades_symbol ON trades(symbol)")
    con.execute("CREATE INDEX IF NOT EXISTS idx_trades_strategy ON trades(strategy)")
    con.execute("CREATE INDEX IF NOT EXISTS idx_trades_open_time ON trades(open_time)")
    # Signal context: stores sl/tp/confidence from pipeline, linked to deals via ticket
    con.execute("""
        CREATE TABLE IF NOT EXISTS signal_context (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            strategy TEXT DEFAULT 'unknown',
            entry_price REAL DEFAULT 0.0,
            sl REAL DEFAULT 0.0,
            tp REAL DEFAULT 0.0,
            confidence REAL DEFAULT 0.0,
            atr REAL DEFAULT 0.0,
            lot_size REAL DEFAULT 0.01,
            timestamp TEXT NOT NULL,
            ticket INTEGER,
            filled INTEGER DEFAULT 0,
            pnl REAL DEFAULT 0.0,
            outcome TEXT DEFAULT '',
            hit_type TEXT DEFAULT '',
            magic INTEGER DEFAULT 0
        )
    """)
    con.execute("CREATE INDEX IF NOT EXISTS idx_sigctx_symbol ON signal_context(symbol)")
    con.execute("CREATE INDEX IF NOT EXISTS idx_sigctx_ticket ON signal_context(ticket)")
    con.execute("CREATE INDEX IF NOT EXISTS idx_sigctx_timestamp ON signal_context(timestamp)")
    # Idempotent and row-preserving: existing rows keep their ticket, entry
    # and timestamps. Only pnl/outcome of never-observed exits change.
    migrated = migrate_unresolved_exits(con)
    if migrated["reclassified"]:
        logger.warning(
            "Journal migration: %d of %d exits were never measured "
            "(pnl 0.0, no exit price) and are now 'unresolved' with NULL pnl",
            migrated["reclassified"], migrated["scanned"],
        )
    _cols = {r[1] for r in con.execute("PRAGMA table_info(trades)")}
    if "source" not in _cols:
        con.execute("ALTER TABLE trades ADD COLUMN source TEXT DEFAULT 'live'")
    con.execute("UPDATE trades SET source='live' WHERE source IS NULL")
    if "quantity" not in _cols:
        con.execute("ALTER TABLE trades ADD COLUMN quantity REAL")
    if "account_login" not in _cols:
        con.execute("ALTER TABLE trades ADD COLUMN account_login INTEGER DEFAULT 0")
    # T19.4 PnL provenance: where the close's PnL came from and its raw
    # components. close_reason already exists in the base DDL; older
    # journals may predate it, and commission/swap are new columns.
    if "close_reason" not in _cols:
        con.execute("ALTER TABLE trades ADD COLUMN close_reason TEXT DEFAULT ''")
    if "commission" not in _cols:
        con.execute("ALTER TABLE trades ADD COLUMN commission REAL")
    if "swap" not in _cols:
        con.execute("ALTER TABLE trades ADD COLUMN swap REAL")
    con.execute(
        "CREATE INDEX IF NOT EXISTS idx_trades_account ON trades(account_login)"
    )
    _sig_cols = {r[1] for r in con.execute("PRAGMA table_info(signal_context)")}
    if "magic" not in _sig_cols:
        con.execute("ALTER TABLE signal_context ADD COLUMN magic INTEGER DEFAULT 0")
    con.commit()
    con.close()


def _trade_columns(con) -> set[str]:
    return {r[1] for r in con.execute("PRAGMA table_info(trades)")}


def migrate_unresolved_exits(con) -> Dict[str, int]:
    """Re-file exits the broker never observed as `unresolved` with NULL pnl.

    Before this, a position whose close deal MT5 no longer reported was
    written with `exit_price=0.0, pnl=0.0`, and `_classify_outcome(0.0)`
    filed it as `loss`. That is an unmeasured exit stored as a measured
    zero-P&L loss: it drags the win rate down, dilutes expectancy, and is
    arithmetically invisible to the profit factor (a 0.0 adds 0.0 to both
    gross legs). The defect is in the counts, not the ratio.

    A row is only unmeasured when the evidence is unanimous:

      * `pnl IS NULL` or `pnl = 0.0`, AND
      * `exit_price IS NULL` or `exit_price = 0.0`, AND
      * it is not a live open position.

    A row with a real exit price and a real non-zero pnl keeps its outcome.
    A row with a real exit price and a MEASURED `pnl = 0.0` is a genuine
    breakeven and is deliberately left alone -- `pnl = 0.0` alone is not
    enough evidence, so the exit price is the discriminator.

    Idempotent: rows already `unresolved` match nothing on a second run.
    """
    cols = _trade_columns(con)
    if not {"pnl", "exit_price", "outcome"} <= cols:
        return {"scanned": 0, "reclassified": 0, "unresolved": 0}

    # `is_open` distinguishes a still-live position (outcome='open', which
    # legitimately has no exit yet) from a position that was declared closed
    # with an exit the broker never priced.
    is_open = "AND COALESCE(outcome, '') != 'open'" if "outcome" in cols else ""
    # A row with close_time IS NULL never produced a close deal at all. That
    # is the same unmeasured fact as a vanished position -- the writer filed
    # both as a fabricated zero -- so both migrate together. Only an explicit
    # `outcome='open'` marks a position the writer knows is still live, and
    # only already-`unresolved` rows are excluded, so `rowcount` means "rows
    # this run actually changed" rather than re-reporting the same rows on
    # every sync forever.
    unresolved_pred = (
        "(pnl IS NULL OR pnl = 0.0)"
        " AND (exit_price IS NULL OR exit_price = 0.0)"
        + is_open
        + " AND COALESCE(outcome, '') != '"
        + OUTCOME_UNRESOLVED + "'"
    )

    scanned = int(con.execute(
        "SELECT COUNT(*) FROM trades").fetchone()[0])
    # Preserve the close timestamp: the position DID close in the broker's
    # book, we simply never saw the fill. Clearing close_time would hide the
    # row from every "closed trades" query and lose that fact too.
    cur = con.execute(
        "UPDATE trades SET outcome=?, pnl=NULL WHERE " + unresolved_pred,
        (OUTCOME_UNRESOLVED,),
    )
    con.commit()
    resolved = int(con.execute(
        "SELECT COUNT(*) FROM trades WHERE outcome = ?", (OUTCOME_UNRESOLVED,)
    ).fetchone()[0])
    return {"scanned": scanned, "reclassified": cur.rowcount,
            "unresolved": resolved}


def record_signal_context(symbol: str, strategy: str, entry_price: float,
                          sl: float, tp: float, confidence: float,
                          atr: float = 0.0, lot_size: float = 0.01, magic: int = 0) -> None:
    """Record signal context (sl/tp/confidence) for later linking to MT5 deals."""
    # Non-empty strategy guarantee — same "ensemble" fallback convention as
    # autonomous.py trigger_strategy default.
    strategy = (strategy.strip() if isinstance(strategy, str) else "") or "ensemble"
    try:
        db = _get_db()
        _ensure_schema(db)
        con = sqlite3.connect(str(db))
        con.execute(
            """INSERT INTO signal_context
               (symbol, strategy, entry_price, sl, tp, confidence, atr, lot_size, timestamp, magic)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (_base_symbol(symbol), strategy, entry_price, sl, tp, confidence, atr, lot_size,
             datetime.now(timezone.utc).isoformat(), magic))
        con.commit()
        con.close()
    except Exception as exc:
        logger.warning("record_signal_context failed: %s", exc)


def link_signal_to_ticket(symbol: str, entry_price: float, ticket: int,
                          tolerance: Optional[float] = None,
                          ticks: Optional[float] = None,
                          max_gap_seconds: Optional[float] = None,
                          clock_offset_seconds: Optional[float] = None) -> bool:
    """Link an unlinked signal_context to an MT5 deal ticket, or refuse to.

    The send-time caller (``execution/manager.py:669``) passes the broker
    ticket the instant a fill returns, which is the only exact attribution
    path the codebase has. It is also the path the 9 good links in the
    journal came through.

    That path has three weaknesses, all repaired here:

    1. The signal is recorded AFTER the order is sent
       (``agentic/autonomous.py:1411`` runs execution, :1463 records the
       signal). So a fresh fill has no signal row to match yet, and a
       journal that has not yet synced has no trade row to match against.
       This function therefore verifies a link and, when nothing has landed
       yet, records the broker's own claim so the next sync can confirm it
       against real rows instead of losing it.
    2. It matched the RAW symbol string, so a bare ``EURUSD`` signal never
       met the terminal's ``EURUSD.vx`` fill.
    3. It took the newest unlinked signal inside the price band, with no
       check that the signal came before the fill and no check that another
       signal fit equally well. On the live journal that produced 2 wrong
       links out of 11 -- including one that attributed a July trade to a
       September signal 57 days later.

    Every condition below is a necessary one. When any of them fails the
    function returns False and the signal stays unlinked; it is never guessed.
    """
    if tolerance is None:
        tolerance = price_tolerance_for(symbol, DEFAULT_TICKS if ticks is None else ticks)
    if clock_offset_seconds is None:
        clock_offset_seconds = DEFAULT_CLOCK_OFFSET.total_seconds()
    if max_gap_seconds is None:
        max_gap_seconds = DEFAULT_FILL_WINDOW.total_seconds()
    try:
        con = sqlite3.connect(str(_get_db()))
        con.row_factory = sqlite3.Row
        candidates = con.execute(
            """SELECT id, symbol, timestamp FROM signal_context
               WHERE ticket IS NULL AND entry_price IS NOT NULL
                 AND ABS(entry_price - ?) < ?
               ORDER BY timestamp ASC""",
            (float(entry_price), float(tolerance))).fetchall()
        compatible = [c for c in candidates
                      if symbols_compatible(symbol, c["symbol"])]

        # Fresh fill: the signal has not been recorded yet (or the journal
        # has not synced yet). Nothing can be verified from the journal, so
        # record what the broker asserted and let the next sync confirm it.
        if not compatible:
            return _stage_broker_claim(con, symbol, entry_price, int(ticket))

        earliest = min(datetime.fromisoformat(c["timestamp"]).astimezone(timezone.utc)
                       for c in compatible)
        fill_at = _fill_time_hint(con, int(ticket))
        if fill_at is not None:
            opened = fill_at + timedelta(seconds=float(clock_offset_seconds))
            if not (0.0 <= (opened - earliest).total_seconds() <= float(max_gap_seconds)):
                logger.debug(
                    "link_signal_to_ticket declined %s: fill at %s is outside the "
                    "window after the earliest compatible signal at %s",
                    ticket, opened.isoformat(), earliest.isoformat())
                con.close()
                return False

        from quant_nanggroe.engine.evolution.signal_trade_linkage import (
            apply_links,
            plan_links,
        )
        links, _report = plan_links(
            con, ticks=(float(tolerance) / tick_size_for(symbol))
            if tick_size_for(symbol) else DEFAULT_TICKS,
            offset=timedelta(seconds=clock_offset_seconds),
        )
        for link in links:
            if link.ticket == int(ticket):
                written = apply_links(con, [link])
                con.commit()
                con.close()
                return bool(written)
        con.close()
    except Exception as exc:
        logger.debug("link_signal_to_ticket(%s, %s, %s) declined: %s",
                     symbol, entry_price, ticket, exc)
    return False


def _stage_broker_claim(con, symbol: str, entry_price: float,
                        ticket: int) -> bool:
    """Hold a broker-confirmed fill whose signal row has not landed yet.

    Written to a separate claim table, never to ``signal_context.ticket``:
    ``ticket`` means "this signal produced this fill" and nothing else, and
    assigning it from the broker alone would assert a linkage no signal row
    supports yet. :func:`confirm_staged_claims` promotes the claim once a
    signal that genuinely fits appears, and leaves it staged otherwise.
    """
    try:
        con.execute(
            """CREATE TABLE IF NOT EXISTS broker_ticket_claims (
                   ticket INTEGER PRIMARY KEY,
                   symbol TEXT NOT NULL,
                   entry_price REAL NOT NULL,
                   claimed_at REAL NOT NULL,
                   confirmed INTEGER DEFAULT 0,
                   confirmed_signal_id INTEGER
               )""")
        con.execute(
            """INSERT INTO broker_ticket_claims (ticket, symbol, entry_price, claimed_at)
               VALUES (?,?,?,?)
               ON CONFLICT(ticket) DO UPDATE SET
                   symbol=excluded.symbol, entry_price=excluded.entry_price,
                   claimed_at=excluded.claimed_at""",
            (int(ticket), str(symbol), float(entry_price), time.time()))
        con.commit()
        return True
    except sqlite3.Error as exc:
        logger.warning("could not stage broker claim for %s: %s", ticket, exc)
        return False


def confirm_staged_claims(con, *, ticks: Optional[float] = None,
                          max_gap_seconds: Optional[float] = None,
                          clock_offset_seconds: Optional[float] = None) -> Dict[str, int]:
    """Promote staged broker claims that a real signal now supports.

    A claim is confirmed only when exactly one unlinked signal fits it on
    instrument, account variant, tick tolerance and time. Claims with no
    such signal stay staged, and claims with several stay ambiguous -- both
    are counted and left alone.
    """
    ticks = DEFAULT_TICKS if ticks is None else float(ticks)
    if max_gap_seconds is None:
        max_gap_seconds = DEFAULT_FILL_WINDOW.total_seconds()
    if clock_offset_seconds is None:
        clock_offset_seconds = DEFAULT_CLOCK_OFFSET.total_seconds()
    summary = {"confirmed": 0, "ambiguous": 0, "unmatched": 0}
    try:
        claims = [dict(r) for r in con.execute(
            "SELECT ticket, symbol, entry_price, claimed_at FROM broker_ticket_claims"
            " WHERE confirmed=0")]
    except sqlite3.Error:
        return summary
    for claim in claims:
        tolerance = price_tolerance_for(claim["symbol"], ticks)
        rows = con.execute(
            """SELECT id, symbol, timestamp FROM signal_context
               WHERE ticket IS NULL AND entry_price IS NOT NULL
                 AND ABS(entry_price - ?) < ?
               ORDER BY timestamp ASC""",
            (float(claim["entry_price"]), float(tolerance))).fetchall()
        fits = []
        for row in rows:
            if not symbols_compatible(claim["symbol"], row["symbol"]):
                continue
            at = datetime.fromisoformat(row["timestamp"]).astimezone(timezone.utc)
            gap = (claim["claimed_at"] - at).total_seconds()
            if 0.0 <= gap <= float(max_gap_seconds):
                fits.append((int(row["id"]), at))
        if len(fits) == 1:
            signal_id, _ = fits[0]
            con.execute(
                """UPDATE signal_context SET ticket=?, filled=1 WHERE id=? AND ticket IS NULL""",
                (int(claim["ticket"]), signal_id))
            con.execute(
                """UPDATE broker_ticket_claims SET confirmed=1, confirmed_signal_id=?
                   WHERE ticket=?""",
                (signal_id, int(claim["ticket"])))
            summary["confirmed"] += 1
        elif len(fits) > 1:
            summary["ambiguous"] += 1
        else:
            summary["unmatched"] += 1
    con.commit()
    return summary


def _fill_time_hint(con, ticket: int) -> Optional[float]:
    """Best available UTC instant for a fill, from whichever row has landed.

    On the send-time path the trade has usually not reached the journal yet,
    so this returns None and the time check is skipped rather than guessed.
    Once the row exists, ``open_time`` is the broker's own epoch and
    :func:`open_time_in_utc` puts it on the same timeline as the signal.
    """
    row = con.execute(
        "SELECT open_time FROM trades WHERE ticket=? ORDER BY open_time LIMIT 1",
        (int(ticket),)).fetchone()
    if row and row[0] is not None:
        return open_time_in_utc(row[0], DEFAULT_CLOCK_OFFSET)
    claim = con.execute(
        "SELECT claimed_at FROM broker_ticket_claims WHERE ticket=?",
        (int(ticket),)).fetchone()
    if claim and claim[0] is not None:
        return datetime.fromtimestamp(float(claim[0]), tz=timezone.utc)
    return None


def _match_signal_context(con, *, symbol: str, entry_price: float,
                          fill_at: datetime, ticket: int,
                          ticks: Optional[float] = None,
                          max_gap_seconds: Optional[float] = None,
                          past_gap_seconds: Optional[float] = None):
    """The one signal->deal rule, or ``None`` when the evidence is insufficient.

    A deal is attributed to a signal only when ALL of these hold:

    1. Same instrument. ``EURUSD`` and ``EURUSD.vx`` are one instrument --
       the terminal alone knows its own suffix -- so they match.
       ``XAUUSD.vx`` and ``XAUUSD.vxc`` are two account variants whose
       price ranges do not overlap and must never be merged. A synthetic or
       misspelled symbol shares no instrument name with a real one and so
       matches nothing.
    2. Price within the instrument's own tick tolerance. Never a fixed
       absolute epsilon: 0.001 is a tenth of a gold tick, and at ~81,000 it
       is 10,000x below one bitcoin tick.
    3. The fill falls inside the causal interval, on a UTC-corrected clock:
       within ``past_gap_seconds`` before the signal row (which is written
       after the order, so it can legitimately land just after the fill) and
       no further ahead than ``max_gap_seconds``. Measured against the 9
       provably-correct links, the gap runs -16.9 min to +13.3 min.
       ``fill_at`` must already be on the UTC timeline.
    4. No competing signal fits this deal equally well.

    Returns the ``signal_context`` row, or ``None``. ``None`` is a real
    outcome and is the common one: it is the difference between "this signal
    produced no attributable trade" and a fabricated attribution.
    """
    ticks = DEFAULT_TICKS if ticks is None else float(ticks)
    if max_gap_seconds is None:
        max_gap_seconds = DEFAULT_FILL_WINDOW.total_seconds()
    if past_gap_seconds is None:
        past_gap_seconds = DEFAULT_PAST_TOLERANCE.total_seconds()
    tolerance = price_tolerance_for(symbol, ticks)
    # An entry at 0.0 is an unreported price, not a real quote. Matching it
    # would pair the deal with any signal whose price is also near zero.
    if not entry_price:
        return None

    rows = con.execute(
        """SELECT rowid, symbol, entry_price, timestamp, sl, tp, confidence,
                  atr, lot_size
           FROM signal_context
           WHERE ticket IS NULL AND entry_price IS NOT NULL
             AND ABS(entry_price - ?) < ?
           ORDER BY timestamp ASC""",
        (float(entry_price), float(tolerance))).fetchall()

    fits = []
    for row in rows:
        if not symbols_compatible(symbol, row["symbol"]):
            continue
        at = datetime.fromisoformat(row["timestamp"]).astimezone(timezone.utc)
        gap = (fill_at - at).total_seconds()
        if -float(past_gap_seconds) <= gap <= float(max_gap_seconds):
            fits.append(row)

    if len(fits) != 1:
        if len(fits) > 1:
            logger.debug(
                "deal %s (%s @ %s): %d signals fit equally well; leaving "
                "unlinked rather than picking one", ticket, symbol, entry_price,
                len(fits))
        return None
    return fits[0]


def get_signal_context_by_ticket(ticket: int) -> dict | None:
    """Retrieve signal context for a given MT5 ticket."""
    try:
        con = sqlite3.connect(str(_read_db()))
        con.row_factory = sqlite3.Row
        row = con.execute(
            "SELECT * FROM signal_context WHERE ticket=?", (ticket,)).fetchone()
        con.close()
        return dict(row) if row else None
    except Exception:
        return None


def _read_last_sync(con):
    try:
        r = con.execute(
            "SELECT value FROM _sync_meta WHERE key=?",
            (_LAST_SYNC_KEY,)).fetchone()
        return float(r[0]) if r else 0.0
    except Exception:
        return 0.0


def _write_last_sync(con, ts):
    con.execute(
        "INSERT OR REPLACE INTO _sync_meta VALUES (?,?)",
        (_LAST_SYNC_KEY, str(ts)))
    con.commit()


def _classify_outcome(pnl):
    """Label a realised P&L. `None` means the exit was never measured.

    The unresolved branch is the whole point: calling this with a fabricated
    0.0 for a missing close is what produced rows that read as measured
    zero-P&L losses.
    """
    if pnl is None:
        return OUTCOME_UNRESOLVED
    if pnl > 0:
        return OUTCOME_WIN
    if pnl < 0:
        return OUTCOME_LOSS
    return OUTCOME_BREAKEVEN


def _detect_hit_type(close_reason, pnl):
    # An explicit tag in the broker's own comment is direct evidence about
    # which level was hit, and it survives a missing P&L. Only the pnl-sign
    # fallback needs a measurement, so that is the part that is gated.
    cr = close_reason.lower()
    if "take_profit" in cr or "[tp]" in cr:
        return "tp"
    if "stop_loss" in cr or "[sl]" in cr:
        return "sl"
    if "trailing" in cr:
        return "trail"
    if pnl is None:
        # Without an exit price or a P&L, which level was hit is unknown.
        return "unknown"
    if pnl > 0:
        return "tp"
    if pnl < 0:
        return "sl"
    return "unknown"



def _attribute_strategy(magic, comment, symbol):
    # Evidence is RANKED, not simply ordered.
    #
    # 1. A SPECIFIC magic identifies one strategy by construction (either a
    #    fixed assignment or the sha256 derivation), and outranks a comment
    #    naming a different strategy.
    # 2. The legacy DEFAULT magic 888888 carries no identity -- it was the
    #    silent fallback for 706 of 723 journal rows -- so a comment that
    #    names a strategy wins over it.
    # 3. Failing both, admitted_for_symbol can disambiguate when exactly one
    #    strategy is admitted for the symbol.
    specific = strategy_for_magic(magic)
    if specific and magic != _LEGACY_DEFAULT_MAGIC:
        return specific

    if comment and len(comment) > 2:
        m = _KNOWN_RE.search(comment.strip().lower())
        if m:
            return m.group(1)

    try:
        from quant_nanggroe.engine.strategy_allocation import (
            admitted_for_symbol,
        )
        admitted = admitted_for_symbol(symbol)
        if admitted and len(admitted) == 1:
            return admitted[0]
    except Exception:
        pass
    return "unknown"


def sync_mt5_deals(backfill_days: int = 0, deals=None,
                   account_login: int = 0) -> Dict[str, Any]:
    """Pull closed deals from active MT5 terminal into the trade journal.

    v8.0.11 FIX: Accept optional ``deals`` parameter to avoid calling
    MT5 C-API from daemon threads (not thread-safe). Caller in
    CandleScheduler's asyncio loop fetches deals on the main thread
    and passes them here.

    Args:
        backfill_days: If >0, override last-sync and look back this many days.
        deals: Pre-fetched MT5 deal objects. If None, fetch via mt5 module.
    """
    db_path = _get_db()
    _ensure_schema(db_path)

    # 0 = unknown. Pre-fetched deal batches (the daemon path) carry no account
    # info, so their rows stay untagged rather than guessing a login —
    # unless the caller states the account explicitly (account_login param).
    sync_account_login = int(account_login or 0)

    if deals is None:
        try:
            import MetaTrader5 as mt5
        except ImportError:
            logger.error("MetaTrader5 lib missing - cannot sync")
            return {"synced": 0, "inserted": 0, "updated": 0, "total_pnl": 0.0,
                    "errors": ["MetaTrader5 not installed"]}

        if not mt5.initialize():
            err = mt5.last_error()
            logger.error("MT5 initialize failed: %s", err)
            return {"synced": 0, "inserted": 0, "updated": 0, "total_pnl": 0.0,
                    "errors": [f"MT5 init failed: {err}"]}
        acct = mt5.account_info()
        # Keep the caller-stated login as fallback: only a live account_info
        # probe with a usable login may override it (T19.2 composite identity).
        if acct:
            try:
                probed = int(getattr(acct, "login", 0) or 0)
                if probed:
                    sync_account_login = probed
            except (TypeError, ValueError):
                pass
            logger.info("Journal sync on account %s (%s)", acct.login, acct.server)

        con = sqlite3.connect(str(db_path))
        con.row_factory = sqlite3.Row

        now = time.time()
        last_sync = _read_last_sync(con)
        if backfill_days > 0:
            from_dt = datetime.now(timezone.utc) - timedelta(days=backfill_days)
        elif last_sync > 0:
            from_dt = datetime.fromtimestamp(last_sync, tz=timezone.utc) - timedelta(hours=1)
        else:
            from_dt = datetime.now(timezone.utc) - timedelta(days=365)

        to_dt = datetime.now(timezone.utc)

        try:
            deals = mt5.history_deals_get(from_dt, to_dt)
        except Exception as e:
            logger.error("history_deals_get failed: %s", e)
            con.close()
            return {"synced": 0, "inserted": 0, "updated": 0, "total_pnl": 0.0,
                    "errors": [str(e)]}

        if not deals:
            logger.info("No new MT5 deals found (%s to %s)", from_dt.date(), to_dt.date())
            _write_last_sync(con, now)
            con.close()
            return {"synced": 0, "inserted": 0, "updated": 0, "total_pnl": 0.0,
                    "errors": []}
    else:
        con = sqlite3.connect(str(db_path))
        con.row_factory = sqlite3.Row
        now = time.time()
        logger.info("Journal sync using %d pre-fetched deals", len(deals))

    # Group by position_id: pair open+close
    position_map = {}
    for d in deals:
        pid = getattr(d, "position_id", 0) or getattr(d, "order", 0)
        if pid:
            position_map.setdefault(pid, []).append(d)

    inserted = 0
    updated = 0
    total_pnl = 0.0
    errors = []

    for pid, pos_deals in position_map.items():
        try:
            opens = [d for d in pos_deals if d.entry == _DEAL_ENTRY_IN]
            closes = [d for d in pos_deals if d.entry in (_DEAL_ENTRY_OUT, _DEAL_ENTRY_INOUT, _DEAL_ENTRY_OUT_BY)]
            if not opens:
                continue
            open_deal = opens[0]
            close_deal = closes[-1] if closes else None

            # KEY ON THE OPEN DEAL'S TICKET, ALWAYS.
            #
            # This was `close_deal.ticket if close_deal else
            # open_deal.ticket`, which made the row's primary key CHANGE when
            # the close arrived. The lookup below (`WHERE ticket=?`) then
            # missed the row inserted by the open deal, the code fell through
            # to the INSERT branch, and a SECOND row was created for the same
            # position. The original open row kept close_time=NULL forever.
            #
            # This is not 225 individually-bad trades -- it is one key-change
            # bug producing 225 immortal rows. Measured against the real
            # journal: 201 groups share (symbol, side, entry, open_time); 197
            # of them have the never-closed ticket strictly BELOW the closed
            # twin, with ZERO exceptions in the other direction. 212 of the
            # 225 never-closed rows sit in such a group. On 2026-09-04 the
            # close/never pattern is NCNCNCNC... with a longest run of 1 --
            # positions opened at the identical second, one closing and one
            # not.
            #
            # The open ticket is the stable identity of the position; the
            # close deal's ticket is a different deal, not a different trade.
            ticket = getattr(open_deal, "ticket", None)
            if ticket is None:
                # The open deal should always carry a ticket, but the sibling
                # reads below (`magic`, `comment`) are all `getattr` with a
                # default for exactly this reason. Fall back to the close
                # deal's ticket rather than raising, so a malformed deal
                # degrades to the old key instead of aborting the whole sync
                # and losing every other deal in the batch.
                ticket = getattr(close_deal, "ticket", 0) if close_deal else 0
            symbol = open_deal.symbol
            side = "buy" if open_deal.type == _DEAL_TYPE_BUY else "sell"
            entry_price = open_deal.price
            open_ts = open_deal.time
            magic = getattr(open_deal, "magic", 888888)
            comment = getattr(open_deal, "comment", "") or ""
            volume = getattr(open_deal, "volume", None)

            if close_deal:
                exit_price = close_deal.price
                close_ts = close_deal.time
                pnl = (getattr(close_deal, "profit", 0.0)
                       + getattr(close_deal, "commission", 0.0)
                       + getattr(close_deal, "swap", 0.0))
                close_reason = getattr(close_deal, "comment", "") or ""
            else:
                # No close deal: the exit was never observed. Store NULL, not
                # 0.0. A fabricated zero here is what filed these rows as
                # `loss` and dragged every count that included them.
                exit_price = None
                close_ts = None
                pnl = None
                close_reason = ""

            # `pnl` is None only when the exit was never measured, so it adds
            # nothing to realised P&L. It is never folded in as 0.0.
            if pnl is not None:
                total_pnl += pnl
            outcome = _classify_outcome(pnl)
            hit_type = (_detect_hit_type(close_reason, pnl)
                        if close_deal else "")
            strategy = _attribute_strategy(magic, comment, symbol)
            if close_deal:
                evaluate_strategy(strategy, symbol, int(ticket), exit_price, pnl)

            existing = con.execute(
                "SELECT ticket, pnl FROM trades WHERE ticket=? AND account_login=?",
                (ticket, sync_account_login),
            ).fetchone()

            # Look up the signal context that produced this deal.
            #
            # This used to be a raw-string symbol match inside a hardcoded
            # `ABS(entry_price - ?) < 0.002`, taking the newest row it found.
            # Three defects, all measured against the live journal:
            #
            #  * bare `EURUSD` signals never met the terminal's `EURUSD.vx`
            #    deals -- 2,360 of 2,375 signal rows were invisible;
            #  * 0.002 is a tenth of a gold tick and 10,000x below one bitcoin
            #    tick, so it could not mean "the same price" on either;
            #  * "newest row it found" is not attribution. It produced two
            #    demonstrably wrong links (a 2026-07-22 deal attributed to a
            #    2026-09-17 signal, 57 days later) and it claims the same
            #    signal for a trade that a different signal fits equally well.
            #
            # `_match_signal_context` applies the one agreed rule: same
            # instrument (and account variant), inside the instrument's tick
            # tolerance, decided at or before the fill and inside the window
            # on a UTC-corrected clock, with no competing fit. It returns
            # None when the evidence does not support a link, and the row is
            # then left unlinked and counted rather than approximated.
            sig_row = _match_signal_context(
                con, symbol=symbol, entry_price=entry_price,
                fill_at=open_time_in_utc(open_ts, DEFAULT_CLOCK_OFFSET),
                ticket=int(ticket))
            sig_ctx = None
            if sig_row is not None:
                sig_ctx = {"sl": sig_row["sl"], "tp": sig_row["tp"],
                           "confidence": sig_row["confidence"],
                           "atr": sig_row["atr"], "lot_size": sig_row["lot_size"]}
                con.execute(
                    "UPDATE signal_context SET ticket=?, filled=1, pnl=?, outcome=?, hit_type=? WHERE rowid=?",
                    (ticket, pnl, outcome, hit_type, sig_row["rowid"]))

            _sl = sig_ctx["sl"] if sig_ctx else None
            _tp = sig_ctx["tp"] if sig_ctx else None
            _conf = sig_ctx["confidence"] if sig_ctx else 0.0

            if existing:
                # Broker deal truth overwrites an estimate. This used to skip
                # every row whose stored PnL was non-zero, so a close-side
                # (exit-entry)*qty estimate — or a stale manual number — could
                # never be corrected by the broker's realized profit, and no
                # conflict was ever flagged.
                if close_deal and existing["pnl"] not in (None, 0.0):
                    try:
                        _stale = float(existing["pnl"])
                    except (TypeError, ValueError):
                        _stale = None
                    if _stale is not None and pnl is not None and abs(_stale - pnl) > 0.005:
                        logger.warning(
                            "journal sync: ticket %s PnL corrected %.4f -> %.4f "
                            "(broker deal truth)",
                            ticket, _stale, pnl,
                        )
                if close_deal or existing["pnl"] is None or existing["pnl"] == 0.0:
                    con.execute(
                        """UPDATE trades SET close_time=?, exit_price=?,
                           pnl=?, outcome=?, close_reason=?, hit_type=?,
                           sl=?, tp=?, confidence=?, magic=?, quantity=?,
                           account_login=CASE WHEN account_login > 0
                                              THEN account_login ELSE ? END
                           WHERE ticket=? AND account_login=?""",
                        (close_ts, exit_price, pnl, outcome, close_reason, hit_type,
                         _sl, _tp, _conf, magic, volume, sync_account_login, ticket,
                         sync_account_login))
                    updated += 1
                    # Wire to strategy_evaluator for auto-disable tracking
                    if close_deal:
                        try:
                            from quant_nanggroe.engine.agentic.strategy_evaluator import StrategyEvaluator
                            StrategyEvaluator().record_outcome(ticket, exit_price, pnl, strategy, symbol)
                            # B1 fallback: entry side records the MT5 *position*
                            # ticket (not the close-deal ticket); also close by
                            # position_id so the evaluator join can match.
                            if pid and pid != ticket:
                                StrategyEvaluator().record_outcome(pid, exit_price, pnl, strategy, symbol)
                        except Exception:
                            pass
            else:
                con.execute(
                    """INSERT INTO trades (ticket, strategy, symbol, side, entry,
                       sl, tp, confidence, open_time, close_time, exit_price,
                       pnl, outcome, comment, hypothesis, setup_ctx,
                       close_reason, hit_type, market_ctx, tf_category, magic, quantity,
                       account_login)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (ticket, strategy, symbol, side, entry_price,
                     _sl, _tp, _conf, open_ts, close_ts, exit_price,
                     pnl, outcome, comment, f"magic={magic}", "",
                     close_reason, hit_type, "", "intraday", magic, volume,
                     sync_account_login))
                inserted += 1
                # Wire to strategy_evaluator for auto-disable tracking
                if close_deal:
                    try:
                        from quant_nanggroe.engine.agentic.strategy_evaluator import StrategyEvaluator
                        StrategyEvaluator().record_outcome(ticket, exit_price, pnl, strategy, symbol)
                        # B1 fallback (see above): also close by position_id.
                        if pid and pid != ticket:
                            StrategyEvaluator().record_outcome(pid, exit_price, pnl, strategy, symbol)
                    except Exception:
                                            pass
            if volume is not None and ticket:
                try:
                    con.execute(
                        "UPDATE trades SET quantity = ? WHERE ticket = ? AND quantity IS NULL",
                        (float(volume), int(ticket)),
                    )
                except Exception:
                    pass
        except Exception as exc:
            errors.append(f"deal {pid}: {exc}")
            logger.warning("Deal %s sync error: %s", pid, exc)

    _write_last_sync(con, now)
    con.commit()

    # summary stats
    total_count = con.execute("SELECT COUNT(*) FROM trades").fetchone()[0]
    # SUM ignores NULL, so unresolved exits contribute nothing -- which is
    # correct. COALESCE covers the degenerate all-NULL journal, where SUM
    # returns NULL and round(None) would raise.
    net_pnl = con.execute(
        "SELECT ROUND(COALESCE(SUM(pnl), 0.0), 2) FROM trades").fetchone()[0]
    unresolved = con.execute(
        "SELECT COUNT(*) FROM trades WHERE outcome = ?",
        (OUTCOME_UNRESOLVED,)).fetchone()[0]
    # Same predicate as get_journal_stats. `pnl IS NOT NULL` counted a
    # pnl=0.0/exit_price=0.0 row as measured, which is precisely an unobserved
    # exit stored as a fabricated zero -- so the sync summary reported 722
    # measured exits while the stats query reported 358, on the same file, in
    # the same second.
    measured = con.execute(
        f"SELECT COUNT(*) FROM trades WHERE NOT ({_UNMEASURED_EXIT_SQL})"
    ).fetchone()[0]
    con.close()

    result = {
        "synced": len(position_map),
        "inserted": inserted,
        "updated": updated,
        "total_pnl": round(total_pnl, 2),
        "journal_total_trades": total_count,
        "journal_measured_exits": measured,
        "journal_unresolved_exits": unresolved,
        "journal_net_pnl": round(net_pnl, 2),
        "errors": errors,
    }
    logger.info(
        "Journal sync: %d positions, +%d new, ~%d updated, "
        "session PnL=%.2f, journal total=%d trades (%d measured, "
        "%d unresolved) PnL=%.2f",
        len(position_map), inserted, updated, total_pnl, total_count,
        measured, unresolved, net_pnl,
    )
    return result


def journal_row_count(db_path: Path | str | None = None) -> int:
    """Rows in `db_path` (canonical journal by default). 0 when unreadable.

    Exists so the G-17 split-brain guard can compare a candidate journal
    against the canonical one without opening the candidate for writing.
    """
    p = Path(db_path) if db_path is not None else _read_db()
    if not p.exists():
        return 0
    try:
        con = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)
        try:
            return int(con.execute("SELECT COUNT(*) FROM trades").fetchone()[0])
        finally:
            con.close()
    except sqlite3.Error:
        return 0


def evaluate_strategy(strategy: str, symbol: str, ticket: int, exit_price, pnl) -> None:
    """Closed-trade feedback hook for the strategy evaluator (live only)."""
    try:
        from quant_nanggroe.engine.agentic.strategy_evaluator import StrategyEvaluator
        StrategyEvaluator().record_outcome(ticket, exit_price, pnl, strategy, symbol)
    except Exception as exc:  # pragma: no cover - feedback is best-effort
        logger.debug("evaluate_strategy skipped: %s", exc)


def _wf_oos_sharpe(strategy: str) -> float:
    """Best out-of-sample Sharpe from the walk-forward registry (0.0 if unknown)."""
    if not strategy:
        return 0.0
    try:
        import json

        path = Path(__file__).resolve().parents[2] / "data" / "walk_forward_registry.json"
        if not path.exists():
            return 0.0
        data = json.loads(path.read_text(encoding="utf-8"))
        meta = data.get(str(strategy), {}) if isinstance(data, dict) else {}
        sharpes = list(meta.get("oos_sharpes") or [])
        for wf in meta.get("walk_forward_results") or []:
            if isinstance(wf, dict) and wf.get("test_sharpe") is not None:
                try:
                    sharpes.append(float(wf["test_sharpe"]))
                except (TypeError, ValueError):
                    continue
        finite = [float(x) for x in sharpes if isinstance(x, (int, float))]
        return max(finite) if finite else 0.0
    except Exception:
        return 0.0


def _signal_direction(signal: Any) -> str:
    if isinstance(signal, dict):
        for key in ("direction", "signal", "side", "action"):
            value = signal.get(key)
            if value is not None:
                return str(value).strip().lower()
    if hasattr(signal, "direction"):
        return str(getattr(signal, "direction")).strip().lower()
    if isinstance(signal, (tuple, list)) and signal:
        return str(signal[0]).strip().lower()
    return ""


def _signal_confidence(signal: Any) -> float:
    if isinstance(signal, dict):
        for key in ("confidence", "score", "conviction"):
            value = signal.get(key)
            if value is not None:
                try:
                    return float(value)
                except (TypeError, ValueError):
                    return 0.0
    if hasattr(signal, "confidence"):
        try:
            return float(getattr(signal, "confidence"))
        except (TypeError, ValueError):
            return 0.0
    if isinstance(signal, (tuple, list)) and len(signal) > 1:
        try:
            return float(signal[1])
        except (TypeError, ValueError):
            return 0.0
    return 0.0


def _signal_strategy(signal: Any) -> str:
    if isinstance(signal, dict):
        for key in ("strategy", "strategy_name", "name"):
            value = signal.get(key)
            if value is not None:
                return str(value).strip()
    if hasattr(signal, "strategy"):
        return str(getattr(signal, "strategy")).strip()
    if hasattr(signal, "strategy_name"):
        return str(getattr(signal, "strategy_name")).strip()
    if isinstance(signal, (tuple, list)) and len(signal) >= 5:
        return str(signal[4]).strip()
    return ""


def resolve_conflicts(signals: Any, symbol: str | None = None) -> list[Any]:
    """Remove opposing buy/sell signals for one symbol.

    The winner is the direction with the highest confidence; an exact tie is
    broken by the best walk-forward out-of-sample Sharpe of the contributing
    strategy.  Hold signals are never treated as a conflict.
    """
    items = list(signals or [])
    if len(items) < 2:
        return items

    directions = {_signal_direction(item) for item in items}
    actionable = {d for d in directions if d in {"buy", "sell"}}
    if len(actionable) <= 1:
        return list(items)

    best_dir = None
    best_key: tuple[float, float, int] | None = None
    for direction in sorted(actionable):
        candidates = [item for item in items if _signal_direction(item) == direction]
        max_confidence = max((_signal_confidence(item) for item in candidates), default=0.0)
        max_sharpe = max((_wf_oos_sharpe(_signal_strategy(item)) for item in candidates), default=0.0)
        # Confidence first, then walk-forward edge, then a deterministic buy bias.
        key = (max_confidence, max_sharpe, 1 if direction == "buy" else 0)
        if best_key is None or key > best_key:
            best_dir = direction
            best_key = key

    if best_dir is None:
        return list(items)
    return [item for item in items if _signal_direction(item) in {best_dir, "hold"}]


def record_open(
    symbol: str,
    strategy: str = "unknown",
    side: str = "buy",
    entry: float = 0.0,
    sl: float | None = None,
    tp: float | None = None,
    confidence: float = 0.0,
    ticket: int = 0,
    magic: int = 0,
    source: str = "live",
    quantity: float | None = None,
    account_login: int = 0,
    **kwargs: Any,
) -> bool:
    """Record an accepted/open fill without blocking execution on journal errors."""
    quantity = kwargs.pop("quantity", quantity)
    try:
        _ensure_schema(_get_db())
        con = sqlite3.connect(str(_get_db()))
        try:
            ticket_value = int(ticket) if ticket else None
            if ticket_value is not None:
                # Dedup is scoped to (account_login): ticket numbers are only
                # unique within one account. A second account reusing the
                # ticket is a different trade and must be recorded (T19.2).
                existing = con.execute(
                    "SELECT 1 FROM trades WHERE ticket = ? AND account_login = ?",
                    (ticket_value, int(account_login or 0)),
                ).fetchone()
                if existing:
                    return True
            # `trades.open_time` is broker epoch seconds everywhere else
            # (sync_mt5_deals, open_time_in_utc). Recording microseconds here
            # produced rows ~1.8e15, 1000 years in the future, and every
            # consumer that parses it read 1970 or raised.
            now_s = int(datetime.now(timezone.utc).timestamp())
            con.execute(
                """INSERT INTO trades
                   (ticket, strategy, symbol, side, entry, sl, tp, confidence,
                    open_time, close_time, exit_price, pnl, outcome, comment,
                    hypothesis, setup_ctx, close_reason, hit_type, market_ctx,
                    tf_category, magic, quantity, source, account_login, broker_id)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    ticket_value,
                    str(strategy or "unknown").strip() or "unknown",
                    _base_symbol(symbol),
                    str(side or "buy").strip().lower() or "buy",
                    float(entry or 0.0),
                    sl,
                    tp,
                    float(confidence or 0.0),
                    now_s,
                    OUTCOME_OPEN,
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "intraday",
                    int(magic or 0),
                     None if quantity is None else float(quantity),
                    str(source or "live"),
                    int(account_login or 0),
                    "mt5",
                ),
            )
            con.commit()
            return True
        finally:
            con.close()
    except Exception as exc:  # pragma: no cover - journaling is best-effort
        logger.warning("record_open failed: %s", exc)
        return False


def record_close(
    ticket: int | None = None,
    symbol: str | None = None,
    strategy: str | None = None,
    exit_price: float | None = None,
    pnl: float | None = None,
    outcome: str | None = None,
    close_time: int | None = None,
    quantity: float | None = None,
    account_login: int = 0,
    close_reason: str | None = None,
    commission: float | None = None,
    swap: float | None = None,
    **kwargs: Any,
) -> bool:
    """Record a broker-confirmed close without raising into the live path."""
    quantity = kwargs.pop("quantity", quantity)
    try:
        _ensure_schema(_get_db())
        con = sqlite3.connect(str(_get_db()))
        try:
            if close_time is None:
                close_time = int(datetime.now(timezone.utc).timestamp())
            if outcome is None:
                outcome = _classify_outcome(pnl) if pnl is not None else OUTCOME_UNRESOLVED
            if ticket:
                # Close only the row this account owns: ticket numbers are
                # only unique within one account, and a global ticket update
                # let account B's close overwrite account A's open trade.
                if quantity is not None:
                    cur = con.execute(
                        """UPDATE trades
                           SET close_time = ?, exit_price = ?, pnl = ?, outcome = ?, quantity = ?,
                               close_reason = COALESCE(?, close_reason),
                               commission = COALESCE(?, commission),
                               swap = COALESCE(?, swap)
                           WHERE ticket = ? AND account_login = ?""",
                        (close_time, exit_price, pnl, outcome, quantity,
                         close_reason, commission, swap,
                         int(ticket), int(account_login or 0)),
                    )
                else:
                    cur = con.execute(
                        """UPDATE trades
                           SET close_time = ?, exit_price = ?, pnl = ?, outcome = ?,
                               close_reason = COALESCE(?, close_reason),
                               commission = COALESCE(?, commission),
                               swap = COALESCE(?, swap)
                           WHERE ticket = ? AND account_login = ?""",
                        (close_time, exit_price, pnl, outcome,
                         close_reason, commission, swap,
                         int(ticket),
                         int(account_login or 0)),
                    )
            else:
                where = ["outcome IN (?, ?)", "outcome = ?"]  # placeholder, replaced below
                del where
                # Close the newest unresolved/open row for this symbol/strategy.
                row = con.execute(
                    """SELECT id FROM trades
                       WHERE (? IS NULL OR symbol = ?)
                         AND (? IS NULL OR strategy = ?)
                         AND (outcome IS NULL OR outcome IN (?, ?))
                       ORDER BY id DESC LIMIT 1""",
                    (symbol, _base_symbol(symbol) if symbol else None,
                     strategy, strategy,
                     OUTCOME_OPEN, OUTCOME_UNRESOLVED),
                ).fetchone()
                if not row:
                    return False
                if quantity is not None:
                    cur = con.execute(
                        """UPDATE trades SET close_time = ?, exit_price = ?, pnl = ?, outcome = ?, quantity = ?,
                           close_reason = COALESCE(?, close_reason),
                           commission = COALESCE(?, commission),
                           swap = COALESCE(?, swap)
                           WHERE id = ?""",
                        (close_time, exit_price, pnl, outcome, quantity,
                         close_reason, commission, swap, int(row[0])),
                    )
                else:
                    cur = con.execute(
                        """UPDATE trades SET close_time = ?, exit_price = ?, pnl = ?, outcome = ?,
                           close_reason = COALESCE(?, close_reason),
                           commission = COALESCE(?, commission),
                           swap = COALESCE(?, swap)
                           WHERE id = ?""",
                        (close_time, exit_price, pnl, outcome,
                         close_reason, commission, swap, int(row[0])),
                    )
            # Tag the row with the account that produced it, but never
            # overwrite a login an earlier, better-informed writer recorded.
            if account_login > 0 and cur.rowcount > 0:
                if ticket:
                    con.execute(
                        "UPDATE trades SET account_login = ? WHERE ticket = ? AND COALESCE(account_login, 0) = 0",
                        (int(account_login), int(ticket)),
                    )
                else:
                    con.execute(
                        "UPDATE trades SET account_login = ? WHERE id = ? AND COALESCE(account_login, 0) = 0",
                        (int(account_login), int(row[0])),
                    )
            con.commit()
            return cur.rowcount > 0
        finally:
            con.close()
    except Exception as exc:  # pragma: no cover - journaling is best-effort
        logger.warning("record_close failed: %s", exc)
        return False


def self_eval(db_path: Path | str | None = None, risk_manager: Any = None) -> Dict[str, Any]:
    """Recompute per-strategy expectancy/win-rate from the journal.

    The returned cache is also stored on ``risk_manager.kelly_cache`` when that
    attribute exists, so callers can feed it into sizing without a second query.
    """
    path = Path(db_path) if db_path is not None else _read_db()
    if not path.exists():
        result = {"strategies": {}, "total_trades": 0, "kelly_cache": {}}
        if risk_manager is not None and hasattr(risk_manager, "kelly_cache"):
            risk_manager.kelly_cache = result["kelly_cache"]
        return result

    _ensure_schema(path)
    con = sqlite3.connect(str(path))
    try:
        rows = con.execute(
            """SELECT strategy, pnl, exit_price
               FROM trades"""
        ).fetchall()
    finally:
        con.close()

    stats: Dict[str, Dict[str, Any]] = {}
    for strategy, pnl, exit_price in rows:
        name = str(strategy or "unknown").strip() or "unknown"
        bucket = stats.setdefault(name, {
            "trades": 0, "measured": 0, "wins": 0, "losses": 0,
            "pnl_sum": 0.0, "win_rate": None, "expectancy": None,
            "profit_factor": None,
        })
        bucket["trades"] += 1
        if pnl is not None and exit_price:
            bucket["measured"] += 1
            p = float(pnl)
            bucket["pnl_sum"] += p
            if p > 0:
                bucket["wins"] += 1
            elif p < 0:
                bucket["losses"] += 1

    cache: Dict[str, Any] = {}
    for name, bucket in stats.items():
        measured = int(bucket["measured"])
        wins = int(bucket["wins"])
        losses = int(bucket["losses"])
        gross_win = sum(
            float(r[1]) for r in rows
            if (str(r[0] or "unknown").strip() or "unknown") == name
            and r[1] is not None and float(r[1]) > 0
        )
        gross_loss = sum(
            abs(float(r[1])) for r in rows
            if (str(r[0] or "unknown").strip() or "unknown") == name
            and r[1] is not None and float(r[1]) < 0
        )
        bucket["win_rate"] = round(wins / measured, 4) if measured else None
        bucket["expectancy"] = round(bucket["pnl_sum"] / measured, 4) if measured else None
        bucket["profit_factor"] = round(gross_win / gross_loss, 4) if gross_loss > 0 else None
        cache[name] = {
            "trades": bucket["trades"],
            "measured": measured,
            "wins": wins,
            "losses": losses,
            "win_rate": bucket["win_rate"],
            "expectancy": bucket["expectancy"],
            "profit_factor": bucket["profit_factor"],
        }

    result = {
        "strategies": stats,
        "total_trades": len(rows),
        "kelly_cache": cache,
    }
    if risk_manager is not None and hasattr(risk_manager, "kelly_cache"):
        risk_manager.kelly_cache = cache
    return result


def get_journal_stats() -> Dict[str, Any]:
    """Quick journal health check for dashboard /health endpoint."""
    db_path = _read_db()
    if not db_path.exists():
        return {"exists": False}
    con = sqlite3.connect(str(db_path))
    try:
        total = con.execute("SELECT COUNT(*) FROM trades").fetchone()[0]
        # SUM ignores NULL by definition; COALESCE keeps the all-NULL journal
        # from raising on round(None).
        net_pnl = con.execute(
            "SELECT ROUND(COALESCE(SUM(pnl), 0.0), 2) FROM trades").fetchone()[0]
        wins = con.execute("SELECT COUNT(*) FROM trades WHERE pnl > 0").fetchone()[0]
        losses = con.execute("SELECT COUNT(*) FROM trades WHERE pnl < 0").fetchone()[0]
        # A breakeven requires EVIDENCE of a flat close: a zero PnL that also
        # carries a real exit price. Without the evidence test this swept in
        # every exit the broker never reported -- measured 364 on the canonical
        # journal, where the genuine count is 0. Those rows are unobserved
        # exits, not flat outcomes, and are counted as `unmeasured_exits`
        # below so they stop being invisible.
        breakeven = con.execute(
            "SELECT COUNT(*) FROM trades"
            " WHERE pnl = 0.0 AND exit_price IS NOT NULL AND exit_price > 0"
        ).fetchone()[0]
        # Exits the broker never reported. They are neither wins nor losses
        # and must not enter the win-rate denominator.
        unresolved = con.execute(
            "SELECT COUNT(*) FROM trades WHERE outcome = ?",
            (OUTCOME_UNRESOLVED,)).fetchone()[0]
        # The `outcome` label is a MIGRATION, not an invariant. It is applied by
        # `migrate_unresolved_exits`, which runs inside `_ensure_schema`, which
        # runs only inside `sync_mt5_deals`. A journal that has not been synced
        # since that code shipped still carries the old labels -- and it did:
        # the canonical journal reads `breakeven 224 / loss 140` where the
        # migration would reclassify 364 rows.
        #
        # Counting `outcome = 'unresolved'` therefore under-counts on any
        # un-migrated journal, and `measured = total - unresolved` then absorbs
        # every unmeasured exit into the win-rate denominator. Measured on the
        # real journal: reported win_rate 0.1867 against a true 0.3771.
        #
        # Derive the denominator from the EVIDENCE instead of the label. These
        # are the same predicate `migrate_unresolved_exits` matches on, so the
        # two can never disagree about which rows are unmeasured.
        unmeasured = con.execute(
            f"SELECT COUNT(*) FROM trades WHERE {_UNMEASURED_EXIT_SQL}"
        ).fetchone()[0]
        measured = total - unmeasured
        # Drift = rows the evidence says are unmeasured but whose `outcome`
        # label does not yet say so. Open positions are legitimately
        # unmeasured and are NOT drift, so exclude them. Positive means the
        # migration has not run over these rows. Reported so an operator can
        # see that the labels and the evidence disagree. On the canonical
        # journal this is 0 after migrate_unresolved_exits runs.
        unmigrated = con.execute(
            f"SELECT COUNT(*) FROM trades WHERE {_UNMEASURED_EXIT_SQL}"
            " AND COALESCE(outcome, '') NOT IN (?, ?)",
            (OUTCOME_UNRESOLVED, OUTCOME_OPEN),
        ).fetchone()[0]
        # 'ensemble' here is the COLLAPSED BUCKET, not a strategy.
        #
        # This comment previously asserted the opposite — "'ensemble' is a
        # real, profitable strategy - NOT an attribution failure" — which
        # contradicted strategy_scorecard.py, where the same table produces
        # "341 of 358 measured rows carry the historical default magic 888888;
        # the per-strategy split cannot be trusted". Both read the same 723
        # rows, so they could not both be right.
        #
        # Measured, and the scorecard is correct: 523 of 523 rows in this
        # bucket carry magic 888888. 100%. Not "almost entirely" — entirely.
        # That magic was the fallback of `_magic_map.get(name, 888888)` for
        # every strategy with no explicit entry, which was 81 of 85 registered
        # strategies. There is no subset of this bucket that is distinguishable
        # as a genuine 'ensemble' trade.
        #
        # Reporting it as a real strategy is the defect this repo rule names:
        # presenting an unmeasured value as measured. The row is not an
        # ensemble result; it is the absence of a result.
        #
        # Both counts are still returned separately, so nothing is hidden —
        # but neither is presented as a strategy finding.
        # Rows the sync could not attribute at all. Distinct from the collapsed
        # bucket: these carry no name whatsoever, where the collapsed rows
        # carry a name that means "many strategies shared one magic".
        unknown_attr = con.execute(
            "SELECT COUNT(*) FROM trades WHERE strategy = 'unknown'").fetchone()[0]
        collapsed_attr = con.execute(
            "SELECT COUNT(*) FROM trades WHERE strategy = 'ensemble'").fetchone()[0]
        last_sync = _read_last_sync(con)
        cols = {r[1] for r in con.execute("PRAGMA table_info(trades)")}
        by_source = {}
        if "source" in cols:
            for src, cnt, src_pnl in con.execute(
                    "SELECT COALESCE(source, 'unknown'), COUNT(*), COALESCE(SUM(pnl), 0.0) FROM trades GROUP BY source"):
                by_source[str(src)] = {"trades": int(cnt), "net_pnl": round(float(src_pnl or 0.0), 2)}
        else:
            by_source["unknown"] = {"trades": total, "net_pnl": round(net_pnl, 2)}
        return {
            "exists": True, "total_trades": total, "net_pnl": round(net_pnl, 2),
            "wins": wins, "losses": losses, "breakeven": breakeven,
            # Measured exits only. A denominator that silently absorbed the
            # unresolved rows reported a win rate of 18.66% for a book whose
            # measured win rate is 37.71%.
            "measured_exits": measured,
            # `unresolved_exits` is the EVIDENCE-derived count, not the label
            # count. A journal whose `outcome` labels predate the migration
            # under-reports that count, and the old denominator then absorbed
            # every unmeasured exit. `outcome_labels_unmigrated` exposes the
            # drift so both are visible rather than one quietly winning.
            "unresolved_exits": unmeasured,
            "outcome_labels_unmigrated": unmigrated,
            "win_rate": round(wins / measured, 4) if measured else None,
            "unknown_attribution": unknown_attr,
            "unknown_pct": round(unknown_attr / max(total, 1), 4),
            # NAMED, not "ensemble_trades". The key name is load-bearing: a
            # consumer reading `ensemble_trades` takes it for a strategy
            # finding. The value is the collapsed bucket.
            "collapsed_attribution": collapsed_attr,
            "collapsed_pct": round(collapsed_attr / max(total, 1), 4),
            "by_source": by_source,
            # Rows whose strategy is individually established — i.e. neither
            # the collapsed bucket nor the unknown bucket. The previous
            # `attributed_trades = total - unknown_attribution` counted all
            # 523 collapsed rows as attributed, so this reported 556/723
            # (76.9%) attributable for a book where only 33 rows (4.6%) carry
            # a genuine strategy name.
            "attributed_trades": total - unknown_attr - collapsed_attr,
            # Attributability is about whether the BOOK can be split by
            # strategy, not whether one row somewhere has a name. Deriving it
            # from `attributed_trades > 0` reported True for a book where
            # 72.3% of the rows are the collapsed bucket — a flag reading
            # "trustworthy" on the very data the scorecard refuses to trust.
            # The bar is a majority, matching the scorecard's own rule that a
            # portfolio cannot be more attributable than its least
            # attributable part.
            "attributable": (
                total - unknown_attr - collapsed_attr
            ) > total / 2,
            "last_sync_ts": last_sync,
        }
    finally:
        con.close()


async def async_sync_mt5_deals(backfill_days: int = 0) -> Dict[str, Any]:
    """Async wrapper: fetch deals via broker's MT5 handle (thread-safe),
    then pass to sync_mt5_deals for DB persistence.

    v8.0.11: Runs inside CandleScheduler's asyncio event loop where MT5
    is already initialized on the scheduler thread.
    """
    try:
        from datetime import datetime as _dt
        from datetime import timedelta as _td
        from datetime import timezone as _tz

        import MetaTrader5 as _mt5
        now = _dt.now(_tz.utc)
        from_dt = (now - _td(days=backfill_days)) if backfill_days > 0 else (now - _td(days=365))
        deals = _mt5.history_deals_get(from_dt, now)
        if deals is None:
            deals = []
    except Exception as exc:
        logger.error("async_sync: MT5 fetch failed: %s", exc)
        return {"synced": 0, "inserted": 0, "updated": 0, "total_pnl": 0.0,
                "errors": [str(exc)]}

    return sync_mt5_deals(backfill_days=backfill_days, deals=deals)
