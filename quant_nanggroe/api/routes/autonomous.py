"""
Autonomous Self-Loop API Routes
Exposes self-loop control and monitoring endpoints
"""
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/autonomous", tags=["autonomous"])

# Global orchestrator instance
_orchestrator = None


def _require_trader(request: Request) -> None:
    """Fail-closed role gate: missing role → 403 (never allow by default)."""
    from quant_nanggroe.security.auth import UserRole

    role = getattr(request.state, "user_role", None)
    if role not in (UserRole.ADMIN, UserRole.TRADER):
        raise HTTPException(status_code=403, detail="Trader+ role required")


_ORCHESTRATOR_ARCHIVED = (
    "AutonomousSelfLoopOrchestrator was archived in 340b0d6a. "
    "Use the live agentic pipeline (engine.agentic.autonomous) instead."
)


def get_orchestrator():
    """Always refuse. The orchestrator was archived and cannot be loaded.

    AutonomousSelfLoopOrchestrator was archived in 340b0d6a ("17 dead
    archived") and engine/autonomous_self_loop.py no longer exists in this
    tree. The live autonomous path is quant_nanggroe.engine.agentic.autonomous
    (AutonomousPipeline / get_autonomous_pipeline), which exposes a different
    surface (no start/stop/_evaluate_performance/_evolve_strategies/
    _validate_strategies/_reallocate_capital/get_self_awareness).

    This used to attempt the import and let the ImportError escape. Every
    caller does `orchestrator = get_orchestrator()` BEFORE its `raise
    HTTPException(501, _ORCHESTRATOR_ARCHIVED)`, so the import error fired
    first and each of the 8 endpoints answered 500 -- the exact opposite of
    what the docstring promised. A caller distinguishing "deliberately
    archived" from "broken" was told "broken".

    Raising 501 here keeps that distinction intact and removes a dead import
    of a module that no longer exists.
    """
    raise HTTPException(status_code=501, detail=_ORCHESTRATOR_ARCHIVED)

def get_live_pipeline():
    """The live agentic pipeline, or `(None, reason)` if it cannot be built.

    This is the replacement for `get_orchestrator()`. The orchestrator was
    archived, but its INTENT survives in `AutonomousPipeline`, which carries a
    working `SelfAware` (`reflect_self()`, `engine/agentic/autonomous.py:435`)
    and a `StrategyEvolver` gate.

    The reason is returned rather than discarded. `get_autonomous_pipeline()`
    builds the pipeline on first call, and that construction can fail — an
    unbuilt pipeline and a broken one are different facts, and returning a bare
    `None` for both is the "failure rendered as a status" defect this repo has
    now produced four times.
    """
    try:
        from quant_nanggroe.engine.agentic.autonomous import (
            get_autonomous_pipeline,
        )
    except Exception as exc:  # noqa: BLE001
        return None, f"{type(exc).__name__}: {exc}"
    try:
        return get_autonomous_pipeline(), None
    except Exception as exc:  # noqa: BLE001
        return None, f"{type(exc).__name__}: {exc}"


class StartRequest(BaseModel):
    evaluation_interval_minutes: int = 30
    evolution_interval_hours: int = 6
    validation_interval_hours: int = 12
    min_trades_for_evaluation: int = 10
    max_strategies_to_evolve: int = 5
    capital_allocation_pct: float = 0.8


@router.post("/start")
async def start_autonomous_loop(request: StartRequest, http_request: Request) -> Dict[str, Any]:
    """Start the autonomous self-loop"""
    _require_trader(http_request)
    try:
        orchestrator = get_orchestrator()
        
        # Update configuration
        orchestrator.evaluation_interval = __import__("datetime").timedelta(
            minutes=request.evaluation_interval_minutes
        )
        orchestrator.evolution_interval = __import__("datetime").timedelta(
            hours=request.evolution_interval_hours
        )
        orchestrator.validation_interval = __import__("datetime").timedelta(
            hours=request.validation_interval_hours
        )
        orchestrator.min_trades = request.min_trades_for_evaluation
        orchestrator.max_evolve = request.max_strategies_to_evolve
        orchestrator.capital_pct = request.capital_allocation_pct
        
        # Start the loop
        await orchestrator.start()
        
        return {
            "status": "started",
            "message": "Autonomous self-loop started successfully",
            "config": {
                "evaluation_interval_minutes": request.evaluation_interval_minutes,
                "evolution_interval_hours": request.evolution_interval_hours,
                "validation_interval_hours": request.validation_interval_hours,
                "min_trades_for_evaluation": request.min_trades_for_evaluation,
                "max_strategies_to_evolve": request.max_strategies_to_evolve,
                "capital_allocation_pct": request.capital_allocation_pct,
            }
        }
    except (ImportError, ModuleNotFoundError):
        raise HTTPException(status_code=501, detail=_ORCHESTRATOR_ARCHIVED)
    except HTTPException:
        # `get_orchestrator()` raises 501 deliberately. Without this clause the
        # broad handler below swallowed it and answered 500 — telling a caller
        # that a deliberately archived capability was broken. The docstring on
        # `get_orchestrator` names that exact confusion as the thing to avoid.
        raise
    except Exception as e:
        logger.error(f"Failed to start autonomous loop: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/stop")
async def stop_autonomous_loop(request: Request) -> Dict[str, Any]:
    """Stop the autonomous self-loop"""
    _require_trader(request)
    try:
        orchestrator = get_orchestrator()
        await orchestrator.stop()
        return {
            "status": "stopped",
            "message": "Autonomous self-loop stopped successfully"
        }
    except (ImportError, ModuleNotFoundError):
        raise HTTPException(status_code=501, detail=_ORCHESTRATOR_ARCHIVED)
    except HTTPException:
        # `get_orchestrator()` raises 501 deliberately. Without this clause the
        # broad handler below swallowed it and answered 500 — telling a caller
        # that a deliberately archived capability was broken. The docstring on
        # `get_orchestrator` names that exact confusion as the thing to avoid.
        raise
    except Exception as e:
        logger.error(f"Failed to stop autonomous loop: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/status")
async def get_status() -> Dict[str, Any]:
    """What the live pipeline can actually report, right now.

    The dashboard polled this endpoint every 10s for its status cards, and it
    had never existed — every call 404'd, `fetchStatus` set the page to an
    error, and `/autonomous` rendered a bare spinner forever. The cards asked
    for `cycle_count` / `total_trades_evaluated` / `sharpe_ratio` /
    `drawdown` / `error_count`, which belong to the archived orchestrator;
    `AutonomousPipeline` carries none of them.

    So this reports only what is genuinely measured, and `null` for the rest.
    A field the caller cannot measure is absent from the answer, not zero: the
    UI renders `—` for null and "0 cycles" for a fabricated zero, which is the
    difference between "not measured" and "measured, and it was nothing".
    """
    pipeline, reason = get_live_pipeline()
    if pipeline is None:
        return {
            "available": False,
            "reason": reason,
            "detail": (
                "No live pipeline, so there is no autonomous state to report. "
                "This is not a reporting failure — see /doctor for whether the "
                "trading loop itself is affected."
            ),
            "measured_at": datetime.now(timezone.utc).isoformat(),
        }

    lifecycle = getattr(pipeline, "_lifecycle", None)
    counts = {"active": 0, "hibernating": 0, "killed": 0, "archived": 0, "total": 0}
    if lifecycle is not None and hasattr(lifecycle, "strategies"):
        from quant_nanggroe.types.engine import StrategyStatus

        by_state: Dict[str, int] = {s.value: 0 for s in StrategyStatus}
        for state in getattr(lifecycle, "strategies", {}).values():
            by_state[state.state.value] = by_state.get(state.state.value, 0) + 1
        counts = {**counts, **by_state}
        counts["total"] = sum(by_state.values())

    # Real closed-trade accounting comes from the scorecard, which is the one
    # component that reads the journal. `total_trades_evaluated` is NOT
    # derivable: it was an orchestrator counter, and reporting the journal's
    # measured row count under that name would be a different measurement
    # wearing the label.
    portfolio: Dict[str, Any] = {}
    attribution_reason = None
    try:
        from quant_nanggroe.engine.analytics.strategy_scorecard import (
            compute_all_strategies,
        )

        scores = compute_all_strategies()
        portfolio = scores.get("portfolio", {}) or {}
        attribution = scores.get("attribution", {}) or {}
        attribution_reason = attribution.get("reason")
    except Exception as exc:  # noqa: BLE001
        logger.warning("status_scorecard_failed: %s", exc)

    return {
        "available": True,
        "measured_at": datetime.now(timezone.utc).isoformat(),
        "lifecycle": counts,
        "measured_closed_trades": portfolio.get("measured_closed_trades"),
        "total_pnl": portfolio.get("total_pnl"),
        "n_proven": portfolio.get("n_proven"),
        "n_negative": portfolio.get("n_negative"),
        "n_unattributable_verdicts": portfolio.get("n_unattributable_verdicts"),
        "attribution_reason": attribution_reason,
        "last_self_improvement_epoch": (
            float(getattr(pipeline, "_last_self_improvement", 0.0) or 0.0) or None
        ),
        # Explicit nulls, not omissions: the dashboard renders an em dash for
        # these, and a missing key is indistinguishable from a schema change.
        "cycle_count": None,
        "total_trades_evaluated": None,
        "strategies_evolved": None,
        "strategies_validated": None,
        "capital_deployed": None,
        "current_equity": None,
        "sharpe_ratio": None,
        "drawdown": None,
        "is_running": None,
        "error_count": None,
        "last_error": None,
        "unmeasured_note": (
            "cycle_count, sharpe_ratio, drawdown, capital_deployed and error_count "
            "belonged to the archived orchestrator. AutonomousPipeline does not "
            "measure them; they are null here rather than reported as zero."
        ),
    }


@router.get("/self-awareness")
async def get_self_awareness() -> Dict[str, Any]:
    """The pipeline's own structured self-assessment.

    Reads `AutonomousPipeline.reflect_self()`, which is the LIVE self-awareness
    path — not the archived orchestrator. This endpoint previously answered 500
    on every call while a working implementation sat unreachable behind it.

    A pipeline that cannot be reached is reported as such, with the reason.
    That is a different fact from "reflection failed", and the caller can tell
    them apart.
    """
    pipeline, reason = get_live_pipeline()
    if pipeline is None:
        return {
            "reflection": None,
            "available": False,
            "detail": (
                "The autonomous pipeline could not be reached in this process, "
                "so there is no state to reflect on."
            ),
            "reason": reason,
            "note": (
                "This is not a self-awareness failure. If the reason is a "
                "construction error rather than an unbuilt pipeline, the trading "
                "loop itself is affected and the doctor endpoint will say so."
            ),
        }

    reflection = pipeline.reflect_self()
    return {
        "available": True,
        "reflection": {
            "verdict": reflection.verdict,
            "statements": list(reflection.statements),
            "metrics": dict(reflection.metrics),
            "anomalies": list(reflection.anomalies),
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/self-improvement")
async def get_self_improvement() -> Dict[str, Any]:
    """The current standing of the weekly KEEP / TUNE / KILL / ARCHIVE gate.

    Read-only: reports when the next review is due and what the last one
    decided, without running anything. Use POST .../self-improvement/review
    to actually run it.
    """
    pipeline, reason = get_live_pipeline()
    if pipeline is None:
        return {
            "available": False,
            "reason": reason,
            "detail": "No live pipeline, so no lifecycle gate can report.",
        }

    import time as _time

    from quant_nanggroe.engine.agentic.self_improvement import (
        DEFAULT_DECISION_LOG_PATH,
        read_decisions,
    )
    interval = float(os.environ.get("QNA_SELF_IMPROVE_INTERVAL_S", 604800))
    last = float(getattr(pipeline, "_last_self_improvement", 0.0) or 0.0)
    now = _time.time()
    return {
        "available": True,
        "interval_seconds": interval,
        "last_review_epoch": last or None,
        "never_reviewed": not last,
        "next_review_epoch": (last + interval) if last else now,
        "seconds_until_due": max(0.0, (last + interval) - now) if last else 0.0,
        "recent_decisions": read_decisions(DEFAULT_DECISION_LOG_PATH, limit=7),
    }


@router.post("/self-improvement/review")
async def run_self_improvement_review(request: Request, force: bool = False) -> Dict[str, Any]:
    """Run the weekly review now.

    Args:
        force: Bypass the weekly cadence. The cadence is a floor on patience,
            not a ceiling — an operator can always ask for a review now.
    """
    _require_trader(request)
    pipeline, reason = get_live_pipeline()
    if pipeline is None:
        return {
            "ran": False,
            "reason": reason,
            "detail": "No live pipeline, so no review can run.",
        }
    try:
        return pipeline.run_self_improvement_review(force=force)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("self_improvement_review_failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/evaluate")
async def trigger_evaluation(request: Request) -> Dict[str, Any]:
    """Manually trigger self-evaluation (self-eval)."""
    _require_trader(request)
    pipeline, reason = get_live_pipeline()
    if pipeline is None:
        return {
            "ran": False,
            "reason": reason,
            "detail": "No live pipeline, so no self-eval can run.",
        }
    try:
        return pipeline.run_self_eval(force=True)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("self_eval_endpoint_failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/evolve")
async def trigger_evolution(request: Request) -> Dict[str, Any]:
    """Manually trigger strategy evolution (self-evolve)."""
    _require_trader(request)
    pipeline, reason = get_live_pipeline()
    if pipeline is None:
        return {
            "ran": False,
            "reason": reason,
            "detail": "No live pipeline, so no evolution can run.",
        }
    try:
        return pipeline._run_evolution_cycle()
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("evolution_endpoint_failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/validate")
async def trigger_validation(request: Request) -> Dict[str, Any]:
    """Manually trigger strategy validation"""
    _require_trader(request)
    try:
        orchestrator = get_orchestrator()
        await orchestrator._validate_strategies()
        return {
            "status": "validated",
            "message": "Strategy validation triggered successfully"
        }
    except (ImportError, ModuleNotFoundError):
        raise HTTPException(status_code=501, detail=_ORCHESTRATOR_ARCHIVED)
    except HTTPException:
        # `get_orchestrator()` raises 501 deliberately. Without this clause the
        # broad handler below swallowed it and answered 500 — telling a caller
        # that a deliberately archived capability was broken. The docstring on
        # `get_orchestrator` names that exact confusion as the thing to avoid.
        raise
    except Exception as e:
        logger.error(f"Failed to trigger validation: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/reallocate")
async def trigger_reallocation(request: Request) -> Dict[str, Any]:
    """Manually trigger capital reallocation"""
    _require_trader(request)
    try:
        orchestrator = get_orchestrator()
        await orchestrator._reallocate_capital()
        return {
            "status": "reallocated",
            "message": "Capital reallocation triggered successfully"
        }
    except (ImportError, ModuleNotFoundError):
        raise HTTPException(status_code=501, detail=_ORCHESTRATOR_ARCHIVED)
    except HTTPException:
        # `get_orchestrator()` raises 501 deliberately. Without this clause the
        # broad handler below swallowed it and answered 500 — telling a caller
        # that a deliberately archived capability was broken. The docstring on
        # `get_orchestrator` names that exact confusion as the thing to avoid.
        raise
    except Exception as e:
        logger.error(f"Failed to trigger reallocation: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))
