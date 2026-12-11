"""Tools API routes — list real agent tool modules + safe execute dispatch.

Lists the actual tool packages in quant_nanggroe.agents.tools (no fake
seed data). `/tools/{tool_id}/execute` dispatches to a real registered
callable or reports why it did not execute; it never reports success for a
call it did not make.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, Request
from pydantic import ValidationError

from quant_nanggroe.security.auth import UserRole, require_role

logger = logging.getLogger(__name__)
router = APIRouter(tags=["tools"])

# Real tool modules registered in quant_nanggroe/agents/tools/__init__.py
_KNOWN_TOOLS: dict[str, str] = {
    "backtest": "Backtest engine runner",
    "competition_tool": "Competition/tournament analysis",
    "emotional_tool": "Emotional state lockout tool",
    "execution": "Order execution tool",
    "flow_tool": "Order-flow analysis",
    "forecast_tool": "Price forecast tool",
    "geopolitical_tool": "Geopolitical risk tool",
    "intermarket_tool": "Intermarket correlation tool",
    "market_data": "Market data fetch tool",
    "screener_tool": "Asset screener tool",
    "sentiment": "Sentiment analysis tool",
    "skill_tool": "Skill/strategy loader tool",
    "technical": "Technical indicator tool",
}

# The callable each module id really dispatches to, and the minimum role
# required to run it. Ids absent from this map are modules with no single
# entry point; they are listed but not executable over HTTP, and the route
# says so rather than pretending.
#
# "execution" is deliberately NOT in this map. Placing an order is a
# trading action: it belongs to the guarded agents and to the dedicated
# /api/trading routes, not to a generic tool-dispatch endpoint reachable by
# any authenticated session. Its entry point (`place_order`) is real and is
# reachable through the agent tool loop, which the constitutional
# permission gate judges.
_EXECUTABLE_TOOLS: dict[str, str] = {
    "backtest": "run_backtest",
    "competition_tool": "get_leaderboard",
    "emotional_tool": "check_emotional_state",
    "flow_tool": "analyze_flow",
    "forecast_tool": "forecast_symbol",
    "geopolitical_tool": "analyze_geopolitical",
    "intermarket_tool": "analyze_intermarket",
    "market_data": "get_ohlcv",
    "screener_tool": "screen_symbol",
    "sentiment": "analyze_sentiment",
    "skill_tool": "run_dcf_valuation",
    "technical": "analyze_technical",
}

# Every callable in this map is an analysis function. They hit public data
# sources, write only in-memory caches, and place no orders, so ANALYST is
# the correct floor. Anything that could move money must be added here with
# a TRADER floor deliberately, not by default.
_ANALYSIS_MINIMUM_ROLE = UserRole.ANALYST


def _resolve_callable(tool_id: str) -> Any:
    """Import the tool module and return its real entry point.

    The import is deliberately inside the handler: importing a tool package
    is not side-effect-free in this codebase, and a module-scope registry
    would make merely loading this route a thing that happens.
    """
    import importlib

    entry = _EXECUTABLE_TOOLS.get(tool_id)
    if entry is None:
        raise KeyError(tool_id)
    module = importlib.import_module(f"quant_nanggroe.agents.tools.{tool_id}")
    return getattr(module, entry)


async def _invoke(fn: Any, params: dict[str, Any]) -> Any:
    """Run a LangChain tool with a real dict of arguments.

    These entry points are `StructuredTool` instances, not plain functions:
    they are not callable (`t(symbol=...)` raises TypeError), and invoking
    one requires its documented entry point. `ainvoke` is preferred so an
    async tool is awaited rather than yielding a coroutine object that
    would be handed to the client as though it were a result.
    """
    if hasattr(fn, "ainvoke"):
        return await fn.ainvoke(params)
    if hasattr(fn, "invoke"):
        return fn.invoke(params)
    return fn(**params)


@router.get("/tools/list")
async def tools_list() -> dict[str, Any]:
    """Return the real registered agent tool set (no mock fallback)."""
    tools = [
        {
            "id": tid,
            "name": tid.replace("_", " ").title(),
            "description": desc,
            "status": "active",
            "category": "agent",
            "executable": tid in _EXECUTABLE_TOOLS,
            # No execution counter is kept for these tools, so report the
            # truth rather than a plausible-looking zero.
            "executions": None,
            "lastUsed": None,
        }
        for tid, desc in sorted(_KNOWN_TOOLS.items())
    ]
    return {"tools": tools, "total": len(tools), "source": "agent_toolkit"}


@router.post("/tools/{tool_id}/execute")
async def tools_execute(
    tool_id: str,
    request: Request,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Dispatch an execution request to a real tool callable.

    `success` is true only when a registered callable actually ran and
    returned a result. A tool that is recognised but has no HTTP entry
    point, a caller without the required role, a missing parameter, and a
    callable that raised all report `success: False` with the reason. This
    endpoint previously answered `{"success": True, "executed": False}` for
    every recognised id — a success verdict for work that never happened.

    Args:
        tool_id: Registered tool module id.
        payload: `{"params": {...}}` forwarded to the callable.
        request: Injected by FastAPI; carries the authenticated role.

    Returns:
        An honest result envelope.
    """
    if tool_id not in _KNOWN_TOOLS:
        return {"success": False, "tool_id": tool_id, "error": "unknown_tool"}

    if tool_id not in _EXECUTABLE_TOOLS:
        # Listed but not dispatchable. Saying "not executable over HTTP" is
        # a fact the operator can act on; `success: True` was not.
        return {
            "success": False,
            "tool_id": tool_id,
            "executed": False,
            "error": "not_http_executable",
            "message": (
                f"Tool '{tool_id}' has no HTTP entry point. It is reachable "
                f"through the agent tool loop, not through this endpoint."
            ),
            "source": "agent_toolkit",
        }

    try:
        require_role(request, minimum=_ANALYSIS_MINIMUM_ROLE)
    except Exception as exc:
        # require_role raises HTTPException(403); let it propagate so the
        # client gets the real status rather than a 200 with a false body.
        logger.info("tools_execute denied for %s: %s", tool_id, exc)
        raise

    params = (payload or {}).get("params") or {}
    if not isinstance(params, dict):
        return {
            "success": False,
            "tool_id": tool_id,
            "executed": False,
            "error": "invalid_params",
            "message": "`params` must be an object.",
        }

    try:
        fn = _resolve_callable(tool_id)
    except Exception as exc:
        logger.exception("Cannot resolve tool %s", tool_id)
        return {
            "success": False,
            "tool_id": tool_id,
            "executed": False,
            "error": "tool_unavailable",
            "message": f"{type(exc).__name__}: {exc}",
        }

    try:
        result = await _invoke(fn, params)
    except ValidationError as exc:
        # The tool's own argument schema rejected the payload. Nothing ran,
        # so this is the caller's error, not the tool's.
        return {
            "success": False,
            "tool_id": tool_id,
            "executed": False,
            "error": "invalid_params",
            "message": str(exc),
        }
    except TypeError as exc:
        # Unknown or missing parameter — the caller supplied something the
        # callable cannot accept. Report it; do not retry with fewer args.
        return {
            "success": False,
            "tool_id": tool_id,
            "executed": False,
            "error": "invalid_params",
            "message": f"{type(exc).__name__}: {exc}",
        }
    except Exception as exc:
        logger.exception("Tool %s failed", tool_id)
        return {
            "success": False,
            "tool_id": tool_id,
            "executed": True,
            "error": "tool_failed",
            "message": f"{type(exc).__name__}: {exc}",
            "source": "agent_toolkit",
        }

    return {
        "success": True,
        "tool_id": tool_id,
        "executed": True,
        "result": result,
        "source": "agent_toolkit",
    }