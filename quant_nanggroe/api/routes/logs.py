"""Log retrieval API — the authoritative read side of the §51 log tree.

The dashboard proxy and the Telegram bridge both read here, so there is one
definition of "recent logs" and one path-safety boundary. Writes still go
through ``configure_logging``/``get_logger``; this route is read-only.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from quant_nanggroe.observability.categorized_logging import (
    LogCategoryError,
    read_recent_logs,
)

router = APIRouter()


@router.get("/api/logs")
async def get_logs(
    limit: int = Query(200, ge=1, le=1000),
    category: str | None = Query(None),
    status: str | None = Query(None),
) -> dict[str, Any]:
    try:
        return read_recent_logs(limit=limit, category=category, status=status)
    except LogCategoryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
