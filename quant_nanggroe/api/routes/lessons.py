"""Lessons API — the read/resolve surface for the self-correction store.

Lessons are advisory memory. They can shape a prompt and inform an operator;
they can never change permissions, risk limits, or strategy admission.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Request

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/lessons", tags=["Lessons"])


def _store():
    from quant_nanggroe.engine.agentic.self_correction import SelfCorrection

    return SelfCorrection()


def _require_trader(request: Request) -> None:
    """Fail-closed role gate for the only mutating lesson operation."""
    from quant_nanggroe.security.auth import UserRole

    role = getattr(request.state, "user_role", None)
    if role not in (UserRole.ADMIN, UserRole.TRADER):
        raise HTTPException(status_code=403, detail="Trader+ role required")


@router.get("")
async def list_lessons(
    category: str | None = None,
    unresolved_only: bool = False,
    limit: int = 20,
) -> dict[str, Any]:
    """Return recorded lessons plus store statistics."""
    try:
        store = _store()
        return {
            "available": True,
            "lessons": store.list_lessons(
                category=category,
                unresolved_only=unresolved_only,
                limit=max(1, min(limit, 200)),
            ),
            "stats": store.get_stats(),
        }
    except Exception as exc:
        logger.warning("lessons_read_failed: %s", exc)
        return {"available": False, "reason": str(exc), "lessons": [], "stats": {}}


@router.post("/{lesson_id}/resolve")
async def resolve_lesson(lesson_id: str, request: Request, resolution: str = "") -> dict[str, Any]:
    """Mark a lesson resolved. Returns 404 when the id is unknown."""
    _require_trader(request)
    store = _store()
    if not store.resolve(lesson_id, resolution):
        raise HTTPException(status_code=404, detail="lesson not found")
    return {"resolved": True, "id": lesson_id}
