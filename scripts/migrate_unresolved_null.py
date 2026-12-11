#!/usr/bin/env python
"""T3.3 — re-file fabricated zero-PnL exits as unresolved (NULL), never as 0.0.

The invariant: a realized P&L of ``0.0`` is a *measured* breakeven. A row that
was never priced must carry ``pnl IS NULL`` and ``outcome='unresolved'`` so the
win-rate denominator and every performance consumer can exclude it. The
canonical journal contains a cohort of synthetic/paper rows whose
``close_time`` is in microseconds (``> 1e12``), ``ticket`` is NULL, and
``pnl`` was written as ``0.0`` with a constant ``exit_price`` — structurally
impossible as an MT5 deal. Those are fabricated zeros.

Only rows that fail the structural test are touched:

    pnl = 0.0 AND ticket IS NULL AND close_time > 1e12

A zero-PnL row with a real ticket and a second-scale ``close_time`` is a
genuine breakeven and is deliberately left alone.

Usage:
    python scripts/migrate_unresolved_null.py --check   # exit 1 if fabricated zeros remain
    python scripts/migrate_unresolved_null.py --apply   # back up, then re-file
"""
from __future__ import annotations

import argparse
import os
import shutil
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_JOURNAL = ROOT / "quant_nanggroe" / "data" / "qna_trade_journal.db"
MICROSECOND_CLOSE = 1_000_000_000_000  # unix seconds are ~1.8e9; 1e12 is microseconds

# Structural marker: no broker ticket, and a close_time in microseconds (unix
# seconds are ~1.8e9). Both the zero PnL and the constant exit price on these
# rows are fabricated, so all three are cleared; the originals go to `comment`.
FABRICATED_SQL = (
    "ticket IS NULL AND close_time IS NOT NULL AND close_time > ? "
    "AND (pnl IS NULL OR pnl = 0.0)"
)
NOTE = (
    " [T3.3 2026-11-30: fabricated close (no ticket, microsecond close_time); "
    "orig close_time={ct} exit_price={ep} pnl={pn}; cleared to unresolved]"
)


def _journal_path(cli_path: str | None) -> Path:
    if cli_path:
        return Path(cli_path)
    return Path(os.environ.get("QNA_JOURNAL_DB") or DEFAULT_JOURNAL)


def audit(conn: sqlite3.Connection) -> dict[str, int]:
    q = conn.execute
    return {
        "total": q("SELECT COUNT(*) FROM trades").fetchone()[0],
        "zero": q("SELECT COUNT(*) FROM trades WHERE pnl = 0.0").fetchone()[0],
        "fabricated_zero": q(
            "SELECT COUNT(*) FROM trades WHERE pnl = 0.0 AND ticket IS NULL"
        ).fetchone()[0],
        "measured_breakeven": q(
            "SELECT COUNT(*) FROM trades WHERE pnl = 0.0 AND NOT "
            "(ticket IS NULL AND close_time IS NOT NULL AND close_time > ?)",
            (MICROSECOND_CLOSE,),
        ).fetchone()[0],
        "unresolved_label": q(
            "SELECT COUNT(*) FROM trades WHERE outcome = 'unresolved'"
        ).fetchone()[0],
    }


def check(path: Path) -> int:
    if not path.exists():
        print(f"REFUSING: journal not found: {path}")
        return 2
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        stats = audit(conn)
    finally:
        conn.close()
    for key, value in stats.items():
        print(f"{key:20s} {value}")
    if stats["fabricated_zero"]:
        print(
            f"FAIL: {stats['fabricated_zero']} closed row(s) carry a fabricated 0.0 "
            "PnL (no ticket, microsecond close_time); run --apply"
        )
        return 1
    print("OK: 0 fabricated zero-PnL rows; unresolved exits are NULL, not 0.0")
    return 0


def apply(path: Path) -> int:
    if not path.exists():
        print(f"REFUSING: journal not found: {path}")
        return 2
    conn = sqlite3.connect(str(path))
    try:
        before = audit(conn)
        pending = conn.execute(
            f"SELECT COUNT(*) FROM trades WHERE {FABRICATED_SQL}",
            (MICROSECOND_CLOSE,),
        ).fetchone()[0]
        if not pending:
            print("Nothing to do: 0 fabricated close rows")
            return 0
        backup = path.with_name(f"{path.name}.backup_{time.strftime('%Y%m%d_%H%M%S')}")
        shutil.copy2(path, backup)
        print(f"backup: {backup}")
        rows = conn.execute(
            "SELECT id, close_time, exit_price, pnl FROM trades "
            f"WHERE {FABRICATED_SQL}",
            (MICROSECOND_CLOSE,),
        ).fetchall()
        with conn:
            for row_id, close_time, exit_price, pnl in rows:
                conn.execute(
                    "UPDATE trades SET pnl = NULL, exit_price = NULL, "
                    "close_time = NULL, outcome = 'unresolved', "
                    "comment = TRIM(COALESCE(comment, '') || ?) WHERE id = ?",
                    (NOTE.format(ct=close_time, ep=exit_price, pn=pnl), row_id),
                )
            cur = conn.execute("SELECT changes()")
        after = audit(conn)
        print(f"rows re-filed: {len(rows)}")
        print(f"zero-PnL rows before {before['zero']} -> after {after['zero']}")
        print(
            f"measured breakeven retained: {after['measured_breakeven']} "
            f"(untouched: real ticket + second-scale close_time)"
        )
        if after["fabricated_zero"]:
            print("FAIL: fabricated zeros remain after apply")
            return 1
    finally:
        conn.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true", help="audit only; exit 1 if fabricated zeros remain")
    group.add_argument("--apply", action="store_true", help="back up and re-file fabricated zeros")
    parser.add_argument("--db", default=None, help="journal path (default: canonical QNA journal)")
    args = parser.parse_args(argv)
    path = _journal_path(args.db)
    return check(path) if args.check else apply(path)


if __name__ == "__main__":
    sys.exit(main())
