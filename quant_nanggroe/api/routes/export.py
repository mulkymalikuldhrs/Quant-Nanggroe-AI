"""Export Center API — trades/summary in custom date ranges to multiple formats.

GATE-4 (user mandate): "export trades with custom time range ... to *excel,
*pdf, *md, etc."

Endpoints (mounted under /api/export):
    GET /trades   ?from=YYYY-MM-DD &to=YYYY-MM-DD &strategy= &symbol= &format=csv|xlsx|md|json|pdf
    GET /summary  ?from &to                      -> per-strategy stats JSON

Honest capability matrix:
    csv/json/md/xlsx always available (stdlib/openpyxl/pandas)
    pdf requires `reportlab` -> 501 with install hint when missing
    docx requires `python-docx` -> 501 with install hint when missing
    date_from/date_to accept date ("2026-08-01") OR full datetime
    ("2026-08-01T14:30:00") — compared on the raw ISO close_time string.
"""
from __future__ import annotations

import csv
import io
import json
import math
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

router = APIRouter(prefix="/export", tags=["export"])

from quant_nanggroe.engine.journal_sync import JOURNAL_DB

TRADE_COLUMNS = [
    "ticket", "strategy", "symbol", "side", "entry", "sl", "tp",
    "confidence", "open_time", "close_time", "exit_price", "pnl",
    "outcome", "comment", "hypothesis", "setup_ctx", "close_reason",
    "hit_type", "market_ctx", "tf_category",
]


def _db_path() -> Path:
    # Single canonical journal. The previous candidate list silently fell back
    # to the stale 0-row repo-root copy, so an export could report "no trades"
    # while the account had hundreds on record.
    if not JOURNAL_DB.exists():
        raise HTTPException(404, "trade journal database not found")
    return JOURNAL_DB


def _query_trades(date_from: Optional[str], date_to: Optional[str],
                  strategy: Optional[str], symbol: Optional[str],
                  limit: Optional[int] = None) -> List[dict]:
    con = sqlite3.connect(str(_db_path()))
    con.row_factory = sqlite3.Row
    try:
        # Compare the raw (ISO-8601) close_time text so both date-only
        # ("2026-08-01") and full datetime ("2026-08-01T14:30:00") filters work
        # lexicographically — `date(close_time)` would strip the time component.
        sql = "SELECT * FROM trades WHERE 1=1"
        params: list = []
        if date_from:
            sql += " AND close_time >= ?"
            params.append(date_from)
        if date_to:
            sql += " AND close_time <= ?"
            params.append(date_to)
        if strategy:
            sql += " AND strategy = ?"
            params.append(strategy)
        if symbol:
            sql += " AND symbol LIKE ?"
            params.append(f"%{symbol}%")
        sql += " ORDER BY close_time DESC"
        if limit:
            sql += " LIMIT ?"
            params.append(int(limit))
        return [dict(r) for r in con.execute(sql, params)]
    finally:
        con.close()


def _to_csv(rows: List[dict]) -> bytes:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=TRADE_COLUMNS, extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue().encode("utf-8-sig")


def _to_md(rows: List[dict]) -> bytes:
    cols = TRADE_COLUMNS
    lines = ["# QNA Trade History", "",
             "| " + " | ".join(cols) + " |",
             "|" + "---|" * len(cols)]
    for r in rows:
        lines.append("| " + " | ".join(str(r.get(c, "")) for c in cols) + " |")
    return "\n".join(lines).encode("utf-8")


def _to_docx(rows: List[dict]) -> bytes:
    try:
        from docx import Document
        from docx.shared import Pt
    except ImportError as e:
        raise HTTPException(
            501, "docx needs python-docx: pip install python-docx") from e
    doc = Document()
    doc.add_heading("QNA Trade History", level=1)
    table = doc.add_table(rows=1, cols=len(TRADE_COLUMNS))
    table.style = "Light Grid Accent 1"
    hdr = table.rows[0].cells
    for i, c in enumerate(TRADE_COLUMNS):
        hdr[i].text = str(c)
        for p in hdr[i].paragraphs:
            for run in p.runs:
                run.font.size = Pt(7)
                run.bold = True
    for r in rows:
        cells = table.add_row().cells
        for i, c in enumerate(TRADE_COLUMNS):
            cells[i].text = str(r.get(c, ""))[:60]
            for p in cells[i].paragraphs:
                for run in p.runs:
                    run.font.size = Pt(7)
    bio = io.BytesIO()
    doc.save(bio)
    return bio.getvalue()


def _measured_pnl(row: dict) -> float | None:
    """Realised P&L for a row, or None when the exit was not usable.

    Replaces `float(row.get("pnl") or 0)`, which mapped an unobserved exit
    onto 0.0 -- indistinguishable from a genuinely flat measured trade, and
    it also collapsed a real 0.0 and a NaN into that same branch.

    None is returned for three distinct cases, all of which mean "this row
    cannot be scored": no value stored, unparseable, or NaN. A NaN is not a
    measurement either -- `nan > 0` is False and `nan < 0` is False, so a
    NaN would silently escape both the win and the loss test, count as
    neither, and then poison every sum it enters.
    """
    raw = row.get("pnl")
    if raw is None:
        return None
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(val) else val


def _aggregate(rows: List[dict]) -> dict:
    """Per-strategy P&L over MEASURED exits only, with the excluded count.

    Unresolved rows (never-observed exits) are counted separately rather than
    folded in as 0.0, so `n_trades` is the number of trades actually scored
    and `unresolved` names what was left out.
    """
    agg: dict[str, dict] = {}
    for r in rows:
        s = r["strategy"]
        a = agg.setdefault(s, {"n": 0, "pnl": 0.0, "wins": 0,
                               "pnls": [], "unresolved": 0})
        p = _measured_pnl(r)
        if p is None:
            a["unresolved"] += 1
            continue
        a["n"] += 1
        a["pnl"] += p
        a["pnls"].append(p)
        # Derived from the sign of the measurement itself rather than the
        # stored `outcome` string, so a mislabelled row cannot inflate wins.
        if p > 0:
            a["wins"] += 1
    return agg


def _to_xlsx(rows: List[dict]) -> bytes:
    try:
        from openpyxl import Workbook
    except ImportError as e:
        raise HTTPException(501, "xlsx needs openpyxl: pip install openpyxl") from e
    wb = Workbook()
    ws = wb.active
    ws.title = "trades"
    ws.append(TRADE_COLUMNS)
    for r in rows:
        ws.append([r.get(c) for c in TRADE_COLUMNS])
    # summary sheet
    ws2 = wb.create_sheet("summary")
    ws2.append(["strategy", "n_trades", "total_pnl", "win_rate",
                "unresolved_exits"])
    # Was `float(r.get("pnl") or 0)` with no filter: unobserved exits entered
    # the sheet as measured 0.0 trades. Now excluded and reported.
    agg = _aggregate(rows)
    for s, a in sorted(agg.items()):
        ws2.append([s, a["n"], round(a["pnl"], 2),
                    round(a["wins"] / a["n"], 4) if a["n"] else None,
                    a["unresolved"]])
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()


def _to_pdf(rows: List[dict]) -> bytes:
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle
    except ImportError as e:
        raise HTTPException(
            501, "pdf needs reportlab: pip install reportlab") from e
    cols = ["ticket", "strategy", "symbol", "side", "entry", "exit_price", "pnl"]
    data = [cols] + [[str(r.get(c, ""))[:24] for c in cols] for r in rows[:400]]
    table = Table(data)
    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.3, (0.6, 0.6, 0.6)),
        ("BACKGROUND", (0, 0), (-1, 0), (0.85, 0.85, 0.85)),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
    ]))
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, title="QNA Trade History")
    doc.build([table])
    return buf.getvalue()


@router.get("/trades")
async def export_trades(
    format: str = "csv",
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    strategy: Optional[str] = None,
    symbol: Optional[str] = None,
    limit: Optional[int] = None,
) -> Response:
    rows = _query_trades(date_from, date_to, strategy, symbol, limit)
    fmt = format.lower()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    if fmt == "json":
        return Response(content=json.dumps(rows, default=str).encode(),
                        media_type="application/json")
    if fmt == "csv":
        return Response(_to_csv(rows), media_type="text/csv",
                        headers={"Content-Disposition":
                                 f'attachment; filename="qna_trades_{stamp}.csv"'})
    if fmt == "md":
        return Response(_to_md(rows), media_type="text/markdown",
                        headers={"Content-Disposition":
                                 f'attachment; filename="qna_trades_{stamp}.md"'})
    if fmt == "xlsx":
        return Response(_to_xlsx(rows),
                        media_type=("application/vnd.openxmlformats-officedocument"
                                    ".spreadsheetml.sheet"),
                        headers={"Content-Disposition":
                                 f'attachment; filename="qna_trades_{stamp}.xlsx"'})
    if fmt == "pdf":
        content = _to_pdf(rows)  # raises 501 when reportlab missing
        return Response(content=content, media_type="application/pdf",
                        headers={"Content-Disposition":
                                 f'attachment; filename="qna_trades_{stamp}.pdf"'})
    if fmt == "docx":
        content = _to_docx(rows)  # raises 501 when python-docx missing
        return Response(content=content,
                        media_type=("application/vnd.openxmlformats-officedocument"
                                    ".wordprocessingml.document"),
                        headers={"Content-Disposition":
                                 f'attachment; filename="qna_trades_{stamp}.docx"'})
    raise HTTPException(400, f"unknown format '{format}' "
                             "(csv|xlsx|md|json|pdf|docx)")


class SummaryRow(BaseModel):
    strategy: str
    # Trades with a MEASURED exit. Unresolved rows are excluded from every
    # statistic here and counted in `unresolved_exits`.
    n_trades: int
    unresolved_exits: int = 0
    total_pnl: float
    # None when there is nothing measured to divide by; never a 0.0 that
    # would read as a measured all-losses win rate.
    win_rate: float | None = None
    avg_pnl: float | None = None
    best_trade: float | None = None
    worst_trade: float | None = None


@router.get("/summary")
async def export_summary(date_from: Optional[str] = None,
                         date_to: Optional[str] = None) -> dict:
    rows = _query_trades(date_from, date_to, None, None)
    # Was a hand-rolled loop folding `float(r.get("pnl") or 0)`, so every
    # never-observed exit entered total_pnl, avg_pnl, best/worst and n.
    agg = _aggregate(rows)
    out = []
    for s, a in sorted(agg.items(), key=lambda kv: kv[1]["pnl"], reverse=True):
        pnls = a["pnls"]
        out.append(SummaryRow(
            strategy=s, n_trades=a["n"],
            unresolved_exits=a["unresolved"],
            total_pnl=round(a["pnl"], 2),
            win_rate=round(a["wins"] / a["n"], 4) if a["n"] else None,
            avg_pnl=round(a["pnl"] / a["n"], 4) if a["n"] else None,
            best_trade=round(max(pnls), 2) if pnls else None,
            worst_trade=round(min(pnls), 2) if pnls else None,
        ).model_dump())
    return {
        "rows": out,
        "total_trades": sum(a["n"] for a in agg.values()),
        "unresolved_exits": sum(a["unresolved"] for a in agg.values()),
        "strategies": len(out),
    }


@router.get("/awareness")
async def export_awareness(date_from: Optional[str] = None,
                           date_to: Optional[str] = None,
                           strategy: Optional[str] = None,
                           limit: int = 500) -> dict:
    """GATE-3: deterministic what/why/how/lesson per closed trade."""
    from quant_nanggroe.engine.analytics.trade_awareness import explain_journal
    result = explain_journal(date_from=date_from, date_to=date_to,
                             strategy=strategy, limit=limit)
    # `total` and `truncated` are the difference between "the journal holds
    # 25 closed trades" and "you asked for 25 of 498". Reporting only `count`
    # makes both look identical, and an agent reading a truncated list
    # concludes it has seen the whole book.
    return {
        "items": result.items,
        "count": result.count,
        "total": result.total,
        "truncated": result.truncated,
    }


@router.get("/allocation")
async def strategy_allocation_view(symbol: Optional[str] = None) -> dict:
    """CANONICAL 15.6: per-symbol CPCV specialists view.

    No ``symbol`` -> full allocation map (asset class -> admitted strategies).
    With ``symbol`` -> admitted list for that symbol (None evidence => null).
    """
    from quant_nanggroe.engine import strategy_allocation as sa
    if symbol:
        admitted = sa.admitted_for_symbol(symbol)
        return {"symbol": symbol, "admitted": admitted,
                "threshold": sa.MIN_COMBO_PROFIT_SHARE}
    return {
        "allocation_map": sa.allocation_map(),
        "threshold": sa.MIN_COMBO_PROFIT_SHARE,
        "asset_map": {k: v for k, v in sorted(sa.SYMBOL_ASSET_MAP.items())},
    }


@router.get("/scorecard")
async def strategy_scorecard() -> dict:
    """Real per-strategy scorecard from synced journal (FAZE 2).

    Returns expectancy / PF / Sharpe / WR / max_dd / t-statistic per
    strategy with KEEP/TUNE/KILL verdict. This is the bridge between
    raw MT5 deals and the self-evolve loop.
    """
    from quant_nanggroe.engine.analytics.strategy_scorecard import (
        compute_all_strategies,
    )
    return compute_all_strategies()
