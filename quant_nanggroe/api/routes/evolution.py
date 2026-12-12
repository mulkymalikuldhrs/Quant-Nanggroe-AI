"""Evolution API endpoint — serve evolution loop data to dashboard."""
from fastapi import APIRouter, HTTPException, Query, Request

from quant_nanggroe.engine.evolution.evolution_config import (
    _DEFAULTS,
    EvolutionConfig,
)
from quant_nanggroe.engine.evolution.evolution_journal import EvolutionJournal

router = APIRouter(prefix="/api/evolution", tags=["evolution"])

# Only operational cadence/flags may be changed from the dashboard. Risk-gate
# thresholds stay human-governed: a remote key/value write must never widen
# max_drawdown_allowed, lower min_sharpe, or move drawdown_trigger.
_WRITABLE_KEYS = {
    "threshold_trades",
    "schedule_days",
    "consecutive_loss",
    "evolve_on_schedule",
    "evolve_on_drawdown",
    "evolve_on_loss_streak",
    "auto_disable",
    "update_weights",
}


def _require_admin(request: Request) -> None:
    """Fail-closed ADMIN gate: an absent role is not a permission."""
    from quant_nanggroe.security.auth import UserRole

    role = getattr(getattr(request, "state", None), "user_role", None)
    if role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")


def _coerce(key: str, value: str) -> object:
    """Convert the endpoint's string payload to the default's type."""
    default = _DEFAULTS[key]
    if isinstance(default, bool):
        lowered = value.strip().lower()
        if lowered in {"true", "1", "yes", "on"}:
            return True
        if lowered in {"false", "0", "no", "off"}:
            return False
        raise HTTPException(status_code=400, detail=f"{key} must be true or false")
    if isinstance(default, int):
        try:
            return int(value)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"{key} must be an integer") from exc
    if isinstance(default, float):
        try:
            return float(value)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"{key} must be a number") from exc
    return value


@router.get("/status")
def get_evolution_status():
    journal = EvolutionJournal()
    stats = journal.get_summary_stats()
    return {"success": True, "data": stats}


@router.get("/strategies")
def get_strategy_performance(limit: int = Query(50, ge=1, le=500)):
    journal = EvolutionJournal()
    snapshots = journal.get_latest_snapshots(limit)
    return {"success": True, "data": snapshots}


@router.get("/trades")
def get_recent_trades(limit: int = Query(20, ge=1, le=500)):
    journal = EvolutionJournal()
    trades = journal.all_trades(limit)
    return {"success": True, "data": trades}


@router.get("/config")
def get_config():
    config = EvolutionConfig()
    return {"success": True, "data": config.data}


@router.post("/config")
def update_config(key: str, value: str, request: Request):
    _require_admin(request)
    if key not in _WRITABLE_KEYS:
        raise HTTPException(
            status_code=400,
            detail=f"{key} is not writable through the API; risk thresholds are human-governed",
        )
    config = EvolutionConfig()
    config.set(key, _coerce(key, value))
    return {"success": True}