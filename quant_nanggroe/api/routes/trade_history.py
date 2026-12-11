"""Trade history API routes — closed trades with filtering.

Reads from MT5 history (``mt5.history_deals_get()``) with the canonical
journal database (``engine/journal_sync.read_trades``) as fallback. That
journal is the single P&L source of truth; it previously had two rival copies
and a third JSON store, so this screen could disagree with the risk engine.
Supports symbol, date range, strategy, and limit filters.
"""

from __future__ import annotations

import logging
import math
from datetime import date, datetime, timedelta, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)
router = APIRouter()


# ── Schemas ──────────────────────────────────────────────────────────


class DealSide(str, Enum):
    BUY = "buy"
    SELL = "sell"


class TradeDetail(BaseModel):
    id: str
    ticket: int | None = None
    symbol: str
    side: DealSide
    # The canonical journal does not record lot size, so this is genuinely
    # unknown for journal-sourced rows and renders as an em dash. 0.0 would
    # read as a real zero-size trade.
    volume: float | None = None
    entry_price: float
    # NULL when the exit was never observed -- distinct from a measured 0.0.
    exit_price: float | None = None
    entry_time: datetime
    exit_time: datetime
    # None means the exit was never observed by the broker. It is NOT the
    # same as 0.0 (a genuinely flat measured exit), and the two must render
    # differently, so this is nullable rather than defaulted.
    pnl: float | None = None
    pnl_pct: float | None = None
    commission: float = 0.0
    swap: float = 0.0
    strategy: str | None = None
    broker: str | None = None
    comment: str | None = None
    # 'unresolved' tells the UI the broker never reported this exit, so it
    # can render "unknown" instead of a flat-looking row.
    outcome: str | None = None


class TradeHistoryResponse(BaseModel):
    trades: list[TradeDetail] = Field(default_factory=list)
    total_count: int = 0
    limit: int = 50
    filters: dict[str, Any] = Field(default_factory=dict)


# ── MT5 / file-based reader ─────────────────────────────────────────


def _try_mt5_history(
    symbol: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 50,
) -> list[TradeDetail] | None:
    """Read closed trades from MetaTrader 5 history.

    Returns ``None`` if MT5 is not initialised or unavailable.
    """
    try:
        import MetaTrader5 as mt5
    except ImportError:
        return None

    if not mt5.initialize():
        logger.warning("mt5_not_initialized_for_history")
        return None

    dt_from = datetime.combine(date_from or date.today() - timedelta(days=30), datetime.min.time(), tzinfo=timezone.utc)
    dt_to = datetime.combine(date_to or date.today(), datetime.max.time(), tzinfo=timezone.utc)

    try:
        deals = mt5.history_deals_get(dt_from, dt_to) or []
    except Exception as exc:
        logger.warning("mt5_history_deals_error", extra={"error": str(exc)})
        return None

    result: list[TradeDetail] = []
    for d in deals:
        d_sym = getattr(d, "symbol", "")
        if symbol and d_sym.upper() != symbol.upper().replace("/", ""):
            continue
        d_side = DealSide.BUY if getattr(d, "type", 0) == 0 else DealSide.SELL
        entry_price = getattr(d, "price", 0.0)
        profit = getattr(d, "profit", 0.0)
        volume = getattr(d, "volume", 0.0)
        commission = getattr(d, "commission", 0.0) or 0.0
        swap = getattr(d, "swap", 0.0) or 0.0
        d_time = datetime.fromtimestamp(getattr(d, "time", 0), tz=timezone.utc) if getattr(d, "time", 0) else datetime.now(timezone.utc)
        ticket = getattr(d, "ticket", 0)

        result.append(TradeDetail(
            id=str(ticket) if ticket else str(uuid4())[:8],
            ticket=ticket or None,
            symbol=d_sym,
            side=d_side,
            volume=volume,
            entry_price=entry_price,
            exit_price=entry_price,
            entry_time=d_time,
            exit_time=d_time,
            pnl=profit,
            pnl_pct=None,
            commission=commission,
            swap=swap,
            strategy=None,
            broker="mt5",
            comment=getattr(d, "comment", None) or None,
        ))

    result.sort(key=lambda t: t.exit_time, reverse=True)
    return result[:limit]


def _try_journal(
    symbol: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    strategy: str | None = None,
    limit: int = 50,
) -> list[TradeDetail]:
    """Read closed trades from the canonical journal database.

    This used to read ``paper_state/trades.json``, a third P&L store that
    disagreed with the journal database by hundreds of rows, so the dashboard
    and the risk engine could show different trade histories at the same time.
    Every P&L surface must read the same rows; this is that surface.
    """
    from quant_nanggroe.engine.journal_sync import read_trades

    try:
        rows = read_trades(
            limit=limit, symbol=symbol, strategy=strategy, closed_only=True
        )
    except Exception:
        # An unreadable journal is an error, not an empty history. Returning []
        # here is what let a broken journal render as "0 trades".
        logger.exception("canonical trade journal unreadable")
        raise HTTPException(status_code=503, detail="trade journal unavailable")

    result: list[TradeDetail] = []
    for row in rows:
        close_ts = row.get("close_time")
        if date_from or date_to:
            et = datetime.fromtimestamp(close_ts, tz=timezone.utc) if close_ts else None
            if et is None:
                continue
            if date_from and et.date() < date_from:
                continue
            if date_to and et.date() > date_to:
                continue

        entry_price = float(row.get("entry") or 0.0)
        # The journal records no lot size, so a percentage return is genuinely
        # unknown. None renders as an em dash; 0.0 would read as "flat".
        strat = row.get("strategy") or None
        result.append(TradeDetail(
            id=str(row.get("id") or uuid4()),
            ticket=row.get("ticket"),
            symbol=row.get("symbol") or "",
            side=DealSide.SELL if str(row.get("side", "buy")).lower().startswith("s") else DealSide.BUY,
            volume=None,
            entry_price=entry_price,
            exit_price=_float_or_none(row.get("exit_price")),
            entry_time=_parse_dt(row.get("open_time")),
            exit_time=_parse_dt(close_ts),
            # Was `float(row.get("pnl") or 0.0)`, which rendered an exit the
            # broker never reported as a measured break-even. `pnl` is None
            # for those rows and is propagated as None here; a measured 0.0
            # stays 0.0.
            pnl=_float_or_none(row.get("pnl")),
            pnl_pct=None,
            commission=0.0,
            swap=0.0,
            strategy=strat,
            broker="journal",
            comment=row.get("comment") or None,
            outcome=row.get("outcome") or None,
        ))

    result.sort(key=lambda t: t.exit_time, reverse=True)
    return result[:limit]


def _float_or_none(value: Any) -> float | None:
    """Coerce to float, preserving the None / measured-0.0 distinction.

    `float(x or 0)` collapses None, 0.0 and NaN into the same 0.0, which is
    the exact defect this replaces: an unobserved exit rendered as a flat
    measured result.

    NaN maps to None as well. A NaN is not a measurement, and serialising it
    into the API emits bare `NaN`, which is not valid JSON and which a client
    renders as a number.
    """
    if value is None:
        return None
    val = float(value)
    return None if math.isnan(val) else val


def _parse_dt(val: Any) -> datetime:
    if isinstance(val, datetime):
        return val
    if isinstance(val, (int, float)):
        return datetime.fromtimestamp(val, tz=timezone.utc)
    if isinstance(val, str):
        try:
            return datetime.fromisoformat(val)
        except Exception:
            pass
    return datetime.now(timezone.utc)


# ── Endpoints ────────────────────────────────────────────────────────


@router.get("/history", response_model=TradeHistoryResponse)
async def get_trade_history(
    symbol: str | None = Query(None, description="Filter by symbol (e.g. BTC/USD)"),
    date_from: date | None = Query(None, description="Start date (YYYY-MM-DD)"),
    date_to: date | None = Query(None, description="End date (YYYY-MM-DD)"),
    strategy: str | None = Query(None, description="Filter by strategy name"),
    limit: int = Query(50, ge=1, le=500, description="Max trades to return"),
) -> TradeHistoryResponse:
    """Return closed trades with optional filters.

    Reads from MT5 history first; falls back to file-based journal.
    """
    trades = _try_mt5_history(symbol=symbol, date_from=date_from, date_to=date_to, limit=limit)
    if trades is None:
        trades = _try_journal(symbol=symbol, date_from=date_from, date_to=date_to, strategy=strategy, limit=limit)

    return TradeHistoryResponse(
        trades=trades,
        total_count=len(trades),
        limit=limit,
        filters={
            "symbol": symbol,
            "date_from": date_from.isoformat() if date_from else None,
            "date_to": date_to.isoformat() if date_to else None,
            "strategy": strategy,
        },
    )


@router.get("/history/{trade_id}", response_model=TradeDetail)
async def get_trade_detail(trade_id: str) -> TradeDetail:
    """Return a single trade by ID.

    Searches MT5 history and journal fallback.
    """
    trades = _try_mt5_history(limit=500) or []
    for t in trades:
        if t.id == trade_id:
            return t

    journal = _try_journal(limit=500)
    for t in journal:
        if t.id == trade_id:
            return t

    # Try searching without limit (ticket-based)
    try:
        import MetaTrader5 as mt5
        if mt5.initialize():
            ticket = int(trade_id) if trade_id.isdigit() else 0
            if ticket:
                deal = mt5.history_deals_get(ticket=ticket)
                if deal:
                    deal = deal[0]
                    d_time = datetime.fromtimestamp(getattr(deal, "time", 0), tz=timezone.utc) if getattr(deal, "time", 0) else datetime.now(timezone.utc)
                    return TradeDetail(
                        id=str(ticket),
                        ticket=ticket,
                        symbol=getattr(deal, "symbol", ""),
                        side=DealSide.BUY if getattr(deal, "type", 0) == 0 else DealSide.SELL,
                        volume=getattr(deal, "volume", 0.0),
                        entry_price=getattr(deal, "price", 0.0),
                        exit_price=getattr(deal, "price", 0.0),
                        entry_time=d_time,
                        exit_time=d_time,
                        pnl=getattr(deal, "profit", 0.0),
                        commission=getattr(deal, "commission", 0.0) or 0.0,
                        swap=getattr(deal, "swap", 0.0) or 0.0,
                        broker="mt5",
                    )
    except Exception:
        pass

    raise HTTPException(status_code=404, detail=f"Trade {trade_id} not found")
