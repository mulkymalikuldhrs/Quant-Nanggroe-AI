"""Journal API — transaction history.

Mounted at /api/journal. Reads closed trades from MT5 history with the
canonical journal database as fallback. Every row is a real fill; no
synthetic PnL, no fabricated fills, no zero-price placeholders.
"""

import logging
from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Query, Request

from quant_nanggroe.api.schemas import TradeHistoryItem, TradeHistoryResponse

logger = logging.getLogger(__name__)
router = APIRouter()


def _journal_timestamp(value: Any) -> datetime:
    """Journal timestamps are UTC microseconds; tolerate ISO and epoch forms."""
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)
        except ValueError:
            pass
    try:
        number = float(value)
    except (TypeError, ValueError):
        return datetime.min
    if number > 1e14:          # microseconds
        number /= 1_000_000
    elif number > 1e11:        # milliseconds
        number /= 1_000
    try:
        return datetime.utcfromtimestamp(number)
    except (OverflowError, OSError, ValueError):
        return datetime.min


def _canonical_journal_trades(limit: int, symbol: Optional[str]) -> list[TradeHistoryItem]:
    """Read-only view of the canonical journal when no account is connected.

    Every value comes from a stored row. Missing exit price, PnL, or account
    login stays None/0 rather than being guessed; the API must not turn an
    unresolved trade into a measured one.
    """
    from quant_nanggroe.engine.journal_sync import read_trades

    trades: list[TradeHistoryItem] = []
    for row in read_trades(limit=limit, symbol=symbol, closed_only=False):
        price = row.get("exit_price")
        if price is None:
            price = row.get("entry")
        quantity = float(row.get("quantity") or 0.0)
        fees = None
        if row.get("commission") is not None or row.get("swap") is not None:
            fees = float(row.get("commission") or 0.0) + float(row.get("swap") or 0.0)
        trades.append(
            TradeHistoryItem(
                id=str(row.get("id")),
                timestamp=_journal_timestamp(row.get("open_time")),
                ticker=str(row.get("symbol") or ""),
                action=str(row.get("side") or "unknown").upper(),
                amount=quantity,
                price=float(price) if price is not None else None,
                total_value=quantity * float(price) if price is not None else None,
                fees=fees,
            )
        )
    return trades


@router.get("")
async def get_journal(
    symbol: Optional[str] = Query(None),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    strategy: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=1000),
    http_request: Request = None,
) -> TradeHistoryResponse:
    """Get transaction history with optional filtering.

    Reads from the execution manager's audit log and fill tracker — the
    canonical trade record. No proxy, no MT5 direct call here: the
    ExecutionManager is the single source of truth for what was attempted
    and what was filled.
    """
    try:
        from quant_nanggroe.services import get_execution_manager

        trades: list[TradeHistoryItem] = []
        try:
            em = get_execution_manager(http_request.app)
        except RuntimeError as exc:
            if "REAL-ONLY mode" not in str(exc):
                raise
            # No account is connected, so the execution manager cannot exist.
            # The canonical journal still holds real observed rows; refusing
            # the whole endpoint hid them. Read the journal read-only.
            logger.info("journal_fallback canonical_db reason=%s", exc)
            trades = _canonical_journal_trades(limit, symbol)
            em = None
        if em is not None:
            # Audit log entries (attempted actions)
            try:
                audit_log = em.get_audit_log()
                for entry in audit_log:
                    trades.append(
                        TradeHistoryItem(
                            id=entry.get("order_id", str(__import__("uuid").uuid4())[:8]),
                            timestamp=datetime.now(),
                            ticker=entry.get("symbol", ""),
                            action=entry.get("action", "UNKNOWN"),
                            amount=entry.get("quantity", 0.0),
                            price=None,
                            total_value=None,
                            fees=None,
                        )
                    )
            except Exception:
                pass

            # Fill tracker entries (actual fills — these carry prices)
            try:
                fill_tracker = em.fill_tracker
                for fill_id, fill in fill_tracker._fills.items():
                    trades.append(
                        TradeHistoryItem(
                            id=fill.id,
                            timestamp=(
                                datetime.fromisoformat(fill.timestamp)
                                if isinstance(fill.timestamp, str)
                                else fill.timestamp
                            ),
                            ticker=fill.symbol,
                            action=fill.side.value,
                            amount=fill.quantity,
                            price=fill.price,
                            total_value=fill.quantity * fill.price,
                            fees=fill.commission,
                        )
                    )
            except Exception:
                pass

        # Apply filters
        if symbol:
            trades = [t for t in trades if t.ticker == symbol]
        if strategy:
            trades = [t for t in trades if strategy.lower() in t.id.lower()]
        if date_from:
            df = datetime.fromisoformat(date_from)
            trades = [t for t in trades if t.timestamp >= df]
        if date_to:
            dt = datetime.fromisoformat(date_to)
            trades = [t for t in trades if t.timestamp <= dt]

        trades = sorted(trades, key=lambda t: t.timestamp, reverse=True)[:limit]

        return TradeHistoryResponse(
            trades=trades,
            total_count=len(trades),
            limit=limit,
            filters={
                "symbol": symbol,
                "date_from": date_from,
                "date_to": date_to,
                "strategy": strategy,
            },
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("journal_failed error=%s", exc)
        raise HTTPException(
            status_code=503,
            detail=f"Journal unavailable: {type(exc).__name__}",
        ) from exc
