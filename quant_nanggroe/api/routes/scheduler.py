"""Scheduler Control API — start/stop/status of autonomous trading pipeline."""

from __future__ import annotations

import logging
import os
from typing import Any

from fastapi import APIRouter, HTTPException, Request

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/scheduler", tags=["Scheduler"])


@router.get("/status")
async def scheduler_status() -> dict[str, Any]:
    """Get current scheduler status."""
    try:
        from quant_nanggroe.engine.scheduler import _default_scheduler
        if _default_scheduler is None:
            return {"running": False, "reason": "not started"}
        return {
            "running": _default_scheduler.is_running,
            "interval_minutes": _default_scheduler.interval_minutes,
            "symbols": _default_scheduler.symbols,
        }
    except Exception as exc:
        return {"running": False, "error": str(exc)}


@router.post("/start")
async def start_scheduler(request: Request, body: dict[str, Any] | None = None) -> dict[str, Any]:
    """Start the autonomous trading scheduler."""
    from quant_nanggroe.security.auth import UserRole
    role = getattr(request.state, "user_role", None)
    if role not in (UserRole.ADMIN, UserRole.TRADER):
        raise HTTPException(status_code=403, detail="Trader+ role required for scheduler control")
    from quant_nanggroe.engine.scheduler import start_default_scheduler
    body = body or {}
    interval = body.get("interval_minutes", int(os.environ.get("QNA_SCHEDULER_INTERVAL", "15")))
    symbols = body.get("symbols")
    try:
        scheduler = start_default_scheduler(interval_minutes=interval, symbols=symbols)
        return {
            "status": "started",
            "interval_minutes": scheduler.interval_minutes,
            "symbols": scheduler.symbols,
        }
    except Exception as exc:
        return {"status": "error", "error": str(exc)}


@router.post("/stop")
async def stop_scheduler(request: Request) -> dict[str, Any]:
    """Stop the autonomous trading scheduler."""
    from quant_nanggroe.security.auth import UserRole
    role = getattr(request.state, "user_role", None)
    if role not in (UserRole.ADMIN, UserRole.TRADER):
        raise HTTPException(status_code=403, detail="Trader+ role required for scheduler control")
    from quant_nanggroe.engine.scheduler import stop_default_scheduler
    try:
        stop_default_scheduler(timeout=3.0)
        return {"status": "stopped"}
    except Exception as exc:
        return {"status": "error", "error": str(exc)}



@router.post("/retry-flatten")
async def retry_flatten(request: Request) -> dict[str, Any]:
    """Re-attempt a flatten that could not establish a flat book.

    TRADER+ only, same guard as /cycle: this submits real reduce-only market
    closes. It re-attempts ONLY when the last flatten left the book in an
    unestablished state (broker unreachable, or a close refused). If the last
    attempt measured a flat book this reports `skipped` and closes nothing —
    re-running a completed flatten would burn broker calls and imply a close
    had failed when none had.
    """
    from quant_nanggroe.security.auth import UserRole

    role = getattr(request.state, "user_role", None)
    if role not in (UserRole.ADMIN, UserRole.TRADER):
        raise HTTPException(status_code=403, detail="Trader+ role required to retry flatten")
    ks = request.app.state._services.get("kill_switch")
    if ks is None:
        raise HTTPException(
            status_code=503,
            detail="kill switch not initialised — no flatten to retry",
        )
    # The flatten is SYNC (it bridges to execute_order via asyncio.run) and
    # refuses to run under a live event loop, which this handler is. Running
    # it on the loop would dead-lock the broker call it depends on.
    import asyncio

    result = await asyncio.to_thread(ks.retry_flatten_if_needed)
    return {
        "status": result.get("status"),
        "reason": result.get("reason"),
        # positions_open is None (UNKNOWN) whenever the broker could not be
        # reached. It is reported as-is: coercing it to 0 would show an
        # unreachable broker as a clean account.
        "flatten": result.get("flatten", ks.flatten_state()),
    }


@router.get("/session-flatten")
async def session_flatten_status(request: Request) -> dict[str, Any]:
    """State of the scheduled end-of-session flatten.

    `boundary` is None (UNKNOWN) until the broker has answered; it is never
    0 and never a local-clock substitute. `flatten_attempted_for_boundary:
    false` means this trade day's close has NOT been done — it does not mean
    there was nothing to do.
    """
    ks = request.app.state._services.get("kill_switch")
    if ks is None:
        raise HTTPException(
            status_code=503,
            detail="kill switch not initialised — no session-flatten state",
        )
    return ks.session_flatten_state()


@router.post("/cycle")
async def trigger_cycle(request: Request, body: dict[str, Any] | None = None) -> dict[str, Any]:
    """Manually trigger one pipeline cycle. TRADER+ only (can execute trades)."""
    from fastapi import HTTPException

    from quant_nanggroe.security.auth import UserRole
    role = getattr(request.state, "user_role", None)
    if role not in (UserRole.ADMIN, UserRole.TRADER):
        raise HTTPException(status_code=403, detail="Trader+ role required to trigger cycle")
    from quant_nanggroe.engine.agentic import get_autonomous_pipeline
    body = body or {}
    pipeline = get_autonomous_pipeline()
    if not pipeline.list_available_strategies():
        pipeline.load_strategies()
    symbols = body.get("symbols", ["EURUSD.vx", "GBPUSD.vx", "XAUUSD.vx"])
    results = await pipeline.run_batch(symbols=symbols)
    return {
        "total": len(results),
        "success_count": sum(1 for r in results if r.success),
        "results": [
            {"symbol": r.symbol, "success": r.success, "signal": r.signal,
             "confidence": r.confidence, "reason": r.reason}
            for r in results
        ],
    }
