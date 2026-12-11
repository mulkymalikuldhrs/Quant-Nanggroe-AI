#!/usr/bin/env python3
"""Read-only reconciliation of the trade journal against MT5 deal history.

The journal is not evidence until broker deals corroborate it. This audit
never writes a row: it reads closed positions from the terminal's deal history
and classifies every journal row as matched, contradicted, or unsupported.

A row that the broker history does not cover is reported as *unresolved*, not
closed at zero and not guessed from an entry price. The only authority for a
realized exit is the broker's closing deal.

Usage:
    python scripts/audit_journal_reconciliation.py --days 365 \
        --out plan/reports/journal_reconciliation_<date>.json
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "quant_nanggroe" / "data" / "qna_trade_journal.db"

_ENTRY_IN = 0
_ENTRY_OUT = (1, 2, 3)  # OUT, INOUT, OUT_BY


@dataclass
class Finding:
    ticket: int | None
    classification: str
    detail: str = ""


def _open_ro(path: Path) -> sqlite3.Connection:
    if not path.is_file():
        raise SystemExit(f"journal not found: {path}")
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def _broker_positions(days: int) -> tuple[dict[int, dict[str, Any]], dict[str, Any]]:
    try:
        import MetaTrader5 as mt5
    except ImportError as exc:  # pragma: no cover - environment dependent
        return {}, {"available": False, "reason": f"MetaTrader5 not installed: {exc}"}

    if not mt5.initialize():
        return {}, {"available": False, "reason": f"MT5 initialize failed: {mt5.last_error()}"}
    try:
        acct = mt5.account_info()
        account = {
            "login": int(getattr(acct, "login", 0) or 0) if acct else 0,
            "server": str(getattr(acct, "server", "") or "") if acct else "",
            "trade_mode": int(getattr(acct, "trade_mode", -1)) if acct else -1,
        }
        to_dt = datetime.now(timezone.utc)
        from_dt = to_dt - timedelta(days=days)
        deals = mt5.history_deals_get(from_dt, to_dt) or ()
    finally:
        mt5.shutdown()

    grouped: dict[int, list[Any]] = defaultdict(list)
    for deal in deals:
        pid = int(getattr(deal, "position_id", 0) or 0)
        if pid:
            grouped[pid].append(deal)

    positions: dict[int, dict[str, Any]] = {}
    for pid, group in grouped.items():
        opens = [d for d in group if int(getattr(d, "entry", -1)) == _ENTRY_IN]
        closes = [d for d in group if int(getattr(d, "entry", -1)) in _ENTRY_OUT]
        if not opens:
            continue
        open_deal = sorted(opens, key=lambda d: int(d.time))[0]
        close_deal = sorted(closes, key=lambda d: int(d.time))[-1] if closes else None
        positions[int(open_deal.ticket)] = {
            "position_id": pid,
            "symbol": str(open_deal.symbol),
            "open_time": int(open_deal.time),
            "entry_price": float(open_deal.price),
            "closed": close_deal is not None,
            "close_time": int(close_deal.time) if close_deal else None,
            "exit_price": float(close_deal.price) if close_deal else None,
            "pnl": (
                float(close_deal.profit)
                + float(getattr(close_deal, "commission", 0.0) or 0.0)
                + float(getattr(close_deal, "swap", 0.0) or 0.0)
                if close_deal
                else None
            ),
        }
    return positions, {"available": True, "account": account, "deals": len(deals)}


def audit(db_path: Path, days: int) -> dict[str, Any]:
    con = _open_ro(db_path)
    try:
        rows = [dict(r) for r in con.execute("SELECT * FROM trades")]
    finally:
        con.close()

    positions, broker_meta = _broker_positions(days)
    by_ticket: dict[int, list[dict[str, Any]]] = defaultdict(list)
    null_ticket_rows = 0
    for row in rows:
        ticket = row.get("ticket")
        if ticket in (None, 0, ""):
            null_ticket_rows += 1
            continue
        by_ticket[int(ticket)].append(row)

    findings: list[Finding] = []
    classifications: Counter[str] = Counter()

    if null_ticket_rows:
        # A row with no broker ticket has no position identity to reconcile
        # against. It stays unresolved; it is never paired by price or time.
        findings.append(
            Finding(None, "journal_null_ticket", f"{null_ticket_rows} rows")
        )
        classifications["journal_null_ticket"] = null_ticket_rows

    for ticket, grouped_rows in by_ticket.items():
        broker = positions.get(ticket)
        if broker is None:
            for row in grouped_rows:
                classification = (
                    "journal_open_no_broker_evidence"
                    if row.get("close_time") is None
                    else "journal_closed_no_broker_evidence"
                )
                findings.append(Finding(ticket, classification))
                classifications[classification] += 1
            continue

        if not broker["closed"]:
            for row in grouped_rows:
                classification = (
                    "broker_still_open" if row.get("close_time") is None
                    else "journal_closed_but_broker_open"
                )
                findings.append(Finding(ticket, classification))
                classifications[classification] += 1
            continue

        if len(grouped_rows) > 1:
            findings.append(Finding(ticket, "duplicate_journal_rows", f"{len(grouped_rows)} rows"))
            classifications["duplicate_journal_rows"] += 1

        for row in grouped_rows:
            if row.get("close_time") is None:
                findings.append(Finding(ticket, "journal_open_despite_broker_close"))
                classifications["journal_open_despite_broker_close"] += 1
                continue

            if row.get("exit_price") is None:
                findings.append(Finding(ticket, "journal_missing_exit_price"))
                classifications["journal_missing_exit_price"] += 1
                continue

            price_diff = abs(float(row["exit_price"]) - float(broker["exit_price"]))
            pnl_diff = (
                abs(float(row["pnl"]) - float(broker["pnl"]))
                if row.get("pnl") is not None
                else None
            )
            if price_diff > 1e-6 or (pnl_diff is not None and pnl_diff > 0.01):
                findings.append(
                    Finding(
                        ticket,
                        "journal_contradicts_broker",
                        f"exit_diff={price_diff:.6f} pnl_diff={pnl_diff}",
                    )
                )
                classifications["journal_contradicts_broker"] += 1
            else:
                classifications["matched_broker_close"] += 1

    matched_tickets = {f.ticket for f in findings if f.classification == "matched_broker_close"}
    broker_closed = {t for t, p in positions.items() if p["closed"]}
    for ticket in sorted(broker_closed - set(by_ticket)):
        findings.append(Finding(ticket, "broker_close_not_in_journal"))
        classifications["broker_close_not_in_journal"] += 1

    integrity = {
        "rows": len(rows),
        "open_rows": sum(1 for r in rows if r.get("close_time") is None),
        "null_pnl_rows": sum(1 for r in rows if r.get("pnl") is None),
        "missing_exit_price": sum(1 for r in rows if r.get("exit_price") is None),
        "missing_close_reason": sum(
            1 for r in rows if not (r.get("close_reason") or "").strip()
        ),
        "missing_account_login": sum(
            1 for r in rows if not int(r.get("account_login") or 0)
        ),
        "duplicate_tickets": sum(1 for t, g in by_ticket.items() if len(g) > 1),
        "non_epoch_seconds_open_time": sum(
            1
            for r in rows
            if r.get("open_time") is not None
            and not (1_000_000_000 <= int(r["open_time"]) < 100_000_000_000)
        ),
        "null_ticket_rows": null_ticket_rows,
    }
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "db": str(db_path),
        "days": days,
        "broker": broker_meta,
        "integrity": integrity,
        "classifications": dict(classifications),
        "findings": [asdict(f) for f in findings[:500]],
        "findings_truncated": max(0, len(findings) - 500),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--days", type=int, default=365)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)

    result = audit(args.db, args.days)
    text = json.dumps(result, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
