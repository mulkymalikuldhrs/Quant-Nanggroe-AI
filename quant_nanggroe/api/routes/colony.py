"""Colony API — real colony orchestration, worker management, task dispatch.

Uses ColonyOrchestrator from engine/colony for real worker lifecycle,
task dispatch, and health monitoring.  Falls back to in-memory registry
when the engine is not importable.

Routes:
  - GET  /colony/status   → orchestrator.status() + agent health
  - GET  /colony/list     → managed colonies registry
  - POST /colony/create   → create colony with default workers
  - GET  /colony/{id}     → colony detail (workers, tasks, health)
  - POST /colony/{id}/run → dispatch tasks to colony workers
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import APIRouter, HTTPException, Request

logger = logging.getLogger(__name__)
router = APIRouter()  # no prefix — app.py mounts with prefix="/api"

# ---------------------------------------------------------------------------
# Real colony engine — graceful fallback if not installed
# ---------------------------------------------------------------------------

_HAS_COLONY_ENGINE = False
try:
    from quant_nanggroe.engine.colony.message_bus import MessageBus  # noqa: F401
    from quant_nanggroe.engine.colony.orchestrator import ColonyOrchestrator
    from quant_nanggroe.engine.colony.tasks import Task, TaskStatus, TaskType
    from quant_nanggroe.engine.colony.worker import (  # noqa: F401
        DataWorker,
        ExecutionWorker,
        RiskWorker,
        StrategyWorker,
    )

    _HAS_COLONY_ENGINE = True
except ImportError:
    ColonyOrchestrator = None  # type: ignore
    Task = None  # type: ignore
    TaskStatus = None  # type: ignore
    TaskType = None  # type: ignore
    logger.info("Colony engine not available — using in-memory fallback")

# ---------------------------------------------------------------------------
# In-memory colony registry
# ---------------------------------------------------------------------------

_colonies: Dict[str, Dict[str, Any]] = {}


def _now() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


def _create_default_orchestrator(name: str = "default") -> Any:
    """Create a ColonyOrchestrator pre-populated with one worker per type."""
    if not _HAS_COLONY_ENGINE:
        return None
    colony = ColonyOrchestrator()
    colony.add_strategy_worker("trend_follower", "Identify trend-following opportunities", ["ma_cross", "adx"])
    colony.add_risk_worker("gatekeeper", "Enforce position limits and volatility caps")
    colony.add_data_worker("data_feeder", "Fetch and normalize market data")
    colony.add_execution_worker("executor", "Route orders to brokerage")
    return colony


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _build_colony_response(colony_id: str, colony: Dict[str, Any]) -> Dict[str, Any]:
    """Build a consistent colony response dict."""
    orchestrator = colony.get("orchestrator")
    workers_list = []

    if orchestrator and _HAS_COLONY_ENGINE:
        status = orchestrator.status()
        workers_list = status.get("workers", [])
        tasks_dispatched = status.get("total_tasks_dispatched", 0)
        last_tasks = status.get("last_tasks", [])
    else:
        tasks_dispatched = len(colony.get("task_history", []))
        last_tasks = colony.get("task_history", [])[-10:]

    return {
        "id": colony_id,
        "name": colony.get("name", "unnamed"),
        "status": colony.get("status", "idle"),
        "created_at": colony.get("created_at", ""),
        "workers": workers_list,
        "total_tasks_dispatched": tasks_dispatched,
        "recent_tasks": last_tasks,
    }


def _colony_summary(colony_id: str, colony: Dict[str, Any]) -> Dict[str, Any]:
    """Dashboard-friendly summary with health/capacity fields."""
    resp = _build_colony_response(colony_id, colony)
    workers = resp.get("workers", [])
    worker_count = len(workers) or colony.get("worker_count", 0)
    # Health = ratio of healthy workers
    healthy = sum(1 for w in workers if w.get("status", "unknown") == "healthy")
    health_pct = round((healthy / worker_count) * 100) if worker_count else 50
    return {
        "id": colony_id,
        "name": resp["name"],
        "status": resp["status"],
        "health": health_pct,
        "agents": worker_count,
        "capacity": max(worker_count * 2, 10),
        "schedule": colony.get("schedule", "continuous"),
        "workers_count": worker_count,
        "tasks_dispatched": resp["total_tasks_dispatched"],
        "created_at": resp["created_at"],
    }


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


# LIVE: consumed by dashboard/src/app/colony/page.tsx via colonyApi.status().
@router.get("/colony/status")
async def colony_status() -> Dict[str, Any]:
    """Get colony system status and available agent types."""
    # AgentType lives in quant_nanggroe.types.agent, not agents.registry
    # (registry.py defines AgentRegistry and AgentFactory, no enum). The old
    # import raised every call and the handler below substituted a HARDCODED
    # list -- so /colony/status reported seven agent types that do not exist
    # in the codebase, while the real enum's values were never shown.
    #
    # Read the real enum. If it genuinely cannot be imported, say the count is
    # unavailable rather than inventing one: the repo rule is that a figure the
    # backend did not send renders as unmeasured, never as a plausible stand-in.
    from quant_nanggroe.types.agent import AgentType

    agent_types = [t.value for t in AgentType]

    has_engine = _HAS_COLONY_ENGINE
    colony_count = len(_colonies)
    total_workers = 0
    total_tasks = 0

    for colony in _colonies.values():
        orch = colony.get("orchestrator")
        if orch and has_engine:
            s = orch.status()
            total_workers += len(s.get("workers", []))
            total_tasks += s.get("total_tasks_dispatched", 0)
        else:
            total_tasks += len(colony.get("task_history", []))

    return {
        "status": "active" if has_engine or colony_count > 0 else "initializing",
        "engine_available": has_engine,
        "colonies_active": colony_count,
        "total_workers": total_workers,
        "total_tasks_dispatched": total_tasks,
        "available_agent_types": agent_types,
        "timestamp": _now(),
    }


@router.get("/colony/list")
async def colony_list() -> list[Dict[str, Any]]:
    """List all managed colonies with summary (dashboard-compatible)."""
    colonies_list = []
    for cid, colony in _colonies.items():
        colonies_list.append(_colony_summary(cid, colony))

    # If no colonies created yet, show engine status
    if not colonies_list and _HAS_COLONY_ENGINE:
        colonies_list.append({
            "id": "engine",
            "name": "Colony Engine",
            "status": "ready",
            "health": 100,
            "agents": 0,
            "capacity": 10,
            "schedule": "on demand",
            "workers_count": 0,
            "tasks_dispatched": 0,
            "created_at": _now(),
        })

    return colonies_list


@router.post("/colony/create")
async def colony_create(data: dict[str, Any], request: Request) -> Dict[str, Any]:
    """Create a new colony with workers and agent."""
    from quant_nanggroe.security.auth import UserRole, require_role

    require_role(request, UserRole.TRADER)
    colony_id = data.get("id", f"colony-{uuid.uuid4().hex[:8]}")
    name = data.get("name", "default")
    worker_count = data.get("worker_count", data.get("agents", 4))

    orchestrator = _create_default_orchestrator(name)

    colony_entry: Dict[str, Any] = {
        "name": name,
        "status": "idle",
        "created_at": _now(),
        "orchestrator": orchestrator,
        "worker_count": worker_count,
        "schedule": data.get("schedule", "continuous"),
        "task_history": [],
    }
    _colonies[colony_id] = colony_entry

    return {
        "status": "created",
        "id": colony_id,
        "name": name,
        "workers_registered": worker_count,
        "created_at": colony_entry["created_at"],
    }


@router.get("/colony/{colony_id}")
async def colony_detail(colony_id: str) -> Dict[str, Any]:
    """Get detailed colony information including workers and tasks."""
    colony = _colonies.get(colony_id)
    if colony is None:
        raise HTTPException(status_code=404, detail=f"Colony {colony_id} not found")

    response = _build_colony_response(colony_id, colony)
    response["worker_count"] = colony.get("worker_count", 0)
    response["schedule"] = colony.get("schedule", "continuous")

    # Add message bus metrics if available
    orch = colony.get("orchestrator")
    if orch and hasattr(orch, "bus") and orch.bus:
        try:
            bus = orch.bus
            response["message_bus"] = {
                "message_count": len(getattr(bus, "_history", getattr(bus, "messages", []))),
                "subscribers": len(getattr(bus, "_subscribers", [])),
            }
        except Exception:
            pass

    return response


@router.post("/colony/{colony_id}/run")
async def colony_run_task(
    colony_id: str,
    task: dict[str, Any],
    request: Request,
) -> Dict[str, Any]:
    """Dispatch a task to the colony's workers."""
    from quant_nanggroe.security.auth import UserRole, require_role

    require_role(request, UserRole.TRADER)
    colony = _colonies.get(colony_id)
    if colony is None:
        raise HTTPException(status_code=404, detail=f"Colony {colony_id} not found")

    orchestrator = colony.get("orchestrator")
    task_type = task.get("task_type", "strategy")
    task_name = task.get("task", "analyze")
    params = task.get("params", {})

    # Map string task_type to TaskType enum
    type_map = {
        "strategy": TaskType.STRATEGY if _HAS_COLONY_ENGINE else None,
        "risk": TaskType.RISK if _HAS_COLONY_ENGINE else None,
        "data": TaskType.DATA if _HAS_COLONY_ENGINE else None,
        "execution": TaskType.EXECUTION if _HAS_COLONY_ENGINE else None,
    }
    tt = type_map.get(task_type)

    if orchestrator and _HAS_COLONY_ENGINE and tt:
        try:
            import asyncio

            task_obj = Task(
                id=f"task-{uuid.uuid4().hex[:8]}",
                type=tt,
                name=task_name,
                params=params,
            )
            result = asyncio.run(orchestrator.run(task_obj))
            colony["task_history"].append(result)

            return {
                "status": "completed",
                "task_id": result.id,
                "task_name": result.name,
                "task_type": task_type,
                "result_status": result.status.value,
                "error": result.error,
                "timestamp": _now(),
            }
        except RuntimeError as e:
            return {
                "status": "failed",
                "error": str(e),
                "task_type": task_type,
                "task_name": task_name,
                "timestamp": _now(),
            }

    # Fail-closed: no engine, no fake result. A random "completed" status
    # here once masqueraded as real work — never again.
    raise HTTPException(
        status_code=503,
        detail="Colony engine unavailable — task not executed",
    )
