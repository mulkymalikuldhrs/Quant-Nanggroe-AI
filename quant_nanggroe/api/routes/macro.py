"""Macro API routes — FedWatch (CME Fed Funds futures probabilities) + FOMC schedule."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Query

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/api/macro/fedwatch")
async def get_fedwatch(
    symbol: str = Query(default="", description="Optional symbol for asset-class impact (e.g. EURUSD, XAUUSD)")
) -> dict[str, Any]:
    """CME FedWatch snapshot: FOMC meeting probabilities from Fed Funds futures.

    Fail-closed: 503 when no live price source returns data (never mock probabilities).
    With ?symbol=, includes symbol-specific impact interpretation.
    """
    try:
        from quant_nanggroe.engine.macro.fedwatch import get_snapshot, get_symbol_impact

        snap = get_snapshot()
        if snap is None:
            raise HTTPException(
                status_code=503,
                detail="FedWatch prices unavailable (fail-closed: no mock probabilities)",
            )
        result = snap.to_dict()
        if symbol:
            impact = get_symbol_impact(symbol)
            if impact:
                result["symbol_impact"] = impact
        return result
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("fedwatch_failed: %s", exc)
        raise HTTPException(
            status_code=503,
            detail=f"FedWatch unavailable: {exc}",
        ) from exc


@router.get("/api/macro/fomc/events")
async def get_fomc_events() -> dict[str, Any]:
    """FOMC decision schedule (2026 + 2027 tentative). Source: federalreserve.gov."""
    try:
        from quant_nanggroe.engine.macro.fedwatch import get_fomc_events as _events

        return {"events": _events(), "source": "federalreserve.gov"}
    except Exception as exc:
        logger.warning("fomc_events_failed: %s", exc)
        raise HTTPException(
            status_code=503,
            detail=f"FOMC schedule unavailable: {exc}",
        ) from exc
