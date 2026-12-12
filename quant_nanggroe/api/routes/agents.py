"""Agent API routes."""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request

from quant_nanggroe.api.audit_sink import record as record_audit
from quant_nanggroe.api.schemas import (
    AgentRunRequest,
    AgentRunResponse,
    AgentStatusResponse,
    KillSwitchActivateRequest,
    KillSwitchResetRequest,
    KillSwitchStatusResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter()


def _get_trading_graph(http_request: Request):
    """Retrieve or lazily create a TradingGraph instance from app state."""
    from quant_nanggroe.agents.graph import TradingGraph
    from quant_nanggroe.config.settings import get_settings

    if not hasattr(http_request.app.state, "_services"):
        http_request.app.state._services = {}

    if "trading_graph" not in http_request.app.state._services:
        settings = get_settings()
        graph = TradingGraph(
            llm_provider=settings.default_llm_provider,
            deep_think_model=settings.default_llm_model,
            quick_think_model="gpt-4o-mini",
            api_key=settings.openai_api_key,
        )
        http_request.app.state._services["trading_graph"] = graph
    return http_request.app.state._services["trading_graph"]


@router.post("/run", response_model=AgentRunResponse)
async def run_agent(request: AgentRunRequest, http_request: Request) -> AgentRunResponse:
    """Run an agent pipeline for a symbol.

    Executes the full agent graph (market analysis → decision → risk check)
    for the given symbol using the TradingGraph.

    Args:
        request: AgentRunRequest with symbol and query.
        http_request: HTTP request for accessing app state.

    Returns:
        AgentRunResponse with agent trace and decision.
    """
    from quant_nanggroe.security.auth import UserRole, require_role

    require_role(http_request, UserRole.TRADER)
    try:
        graph = _get_trading_graph(http_request)

        # Run the full trading pipeline
        result = graph.run(
            symbols=[request.symbol],
            market_data={"query": request.query, "timeframe": request.timeframe},
        )

        # Extract the trace from agent_outputs
        agent_trace = []
        agent_outputs = result.get("agent_outputs", {})
        for agent_name, output in agent_outputs.items():
            if isinstance(output, dict):
                agent_trace.append({
                    "agent": agent_name,
                    "content": output.get("content", ""),
                    "confidence": output.get("confidence", 0.0),
                    "success": output.get("success", True),
                })

        # Extract decision action from the decisions list
        decisions = result.get("decisions", [])
        decision_action = ""
        if decisions:
            first_decision = decisions[0] if isinstance(decisions[0], dict) else {}
            decision_action = first_decision.get("action", "")

        # Extract risk verdict
        risk_verdict = result.get("risk_verdict", "")

        # Extract strategy signal
        signals = result.get("signals", [])
        strategy_signal = ""
        if signals:
            first_signal = signals[0] if isinstance(signals[0], dict) else {}
            strategy_signal = first_signal.get("direction", "")

        error = result.get("error")

        return AgentRunResponse(
            status="completed" if not error else "failed",
            symbol=request.symbol,
            query=request.query,
            agent_trace=agent_trace,
            decision_action=decision_action,
            risk_verdict=risk_verdict,
            strategy_signal=strategy_signal,
            error=error,
        )
    except Exception as exc:
        logger.error("run_agent_failed symbol=%s error=%s", request.symbol, exc)
        return AgentRunResponse(
            status="error",
            symbol=request.symbol,
            query=request.query,
            error=str(exc),
        )


@router.get("/status", response_model=AgentStatusResponse)
async def get_agent_status(http_request: Request) -> AgentStatusResponse:
    """Get agent system status.

    Queries the AgentRegistry for registered agent types and checks
    the kill switch state for system health reporting.

    Args:
        http_request: HTTP request for accessing app state.

    Returns:
        AgentStatusResponse with system status.
    """
    try:
        from quant_nanggroe.agents.registry import AgentRegistry
    except Exception as exc:
        # Fail-CLOSED: an import failure must not report "no kill switch".
        # Reporting active=False here would let a caller believe trading is
        # unguarded when we simply could not load the registry.
        logger.warning("get_agent_status_import_error: %s", exc)
        return AgentStatusResponse(agents=[], active=False, kill_switch_active=True)

    kill_switch_active = False
    try:
        from quant_nanggroe.services import get_kill_switch
        ks = get_kill_switch(http_request.app)
        kill_switch_active = ks.is_active
    except Exception:
        logger.exception("kill_switch_check_failed: could not retrieve kill switch status")

    # Build agent list from the AgentRegistry
    agents = []
    try:
        registered_names = AgentRegistry.list_agents()
        role_mapping = AgentRegistry.list_roles()

        for name in registered_names:
            # Find the role for this agent
            role_value = ""
            for agent_role, agent_name in role_mapping.items():
                if agent_name == name:
                    role_value = agent_role.value
                    break

            agents.append({
                "name": name,
                "role": role_value,
                "registered": True,
            })
    except Exception as exc:
        logger.warning("get_agent_status_registry_error: %s", exc)

    try:
        return AgentStatusResponse(
            agents=agents,
            active=True,
            kill_switch_active=kill_switch_active,
        )
    except Exception as exc:
        logger.warning("get_agent_status_response_error: %s", exc)
        return AgentStatusResponse(agents=[], active=True, kill_switch_active=False)


@router.post("/kill-switch/activate", response_model=KillSwitchStatusResponse)
async def activate_kill_switch(
    request: KillSwitchActivateRequest,
    http_request: Request,
) -> KillSwitchStatusResponse:
    """Activate the kill switch — HALT all trading immediately.

    This is an emergency action. All trading stops until manually reset.

    Args:
        request: KillSwitchActivateRequest with reason.
        http_request: HTTP request for accessing app state.

    Returns:
        KillSwitchStatusResponse with updated status.
    """
    # Fail closed: `hasattr(state, "user_role") and ...` passed whenever the
    # attribute was ABSENT, so a request that never went through
    # AuthMiddleware skipped the check entirely. require_role refuses a
    # missing or non-UserRole value instead.
    from fastapi.responses import JSONResponse

    from quant_nanggroe.security.auth import UserRole, require_role

    try:
        require_role(http_request, UserRole.ADMIN)
    except Exception:
        return JSONResponse(
            status_code=403,
            content={"error": "Admin role required to activate kill switch", "status": "forbidden"},
        )

    try:
        from quant_nanggroe.services import get_kill_switch
        ks = get_kill_switch(http_request.app)
        # `request.reason` was passed positionally, so it was read as the LEVEL
        # and every operator halt was coerced to LEVEL_1 by the bare-string
        # branch. Classify it explicitly: a human override stays LEVEL_1 (a
        # deliberate halt that only a human can clear), while a reason naming
        # a real breach gets that breach's severity.
        from quant_nanggroe.engine.risk.kill_switch import level_for_reason

        ks.activate(level=level_for_reason(request.reason), reason=request.reason)
        status = ks.status()
        record_audit(
            http_request.app,
            "RISK",
            "CRITICAL",
            "kill switch activated",
            {
                "reason": request.reason,
                "level": status.get("current_level"),
                "auto_triggers": status.get("auto_triggers", 0),
                "manual_triggers": status.get("manual_triggers", 0),
            },
        )
        return KillSwitchStatusResponse(
            is_active=True,
            activated_at=status.get("activated_at"),
            activation_reason=status.get("activation_reason"),
            # The escalation level travels with the boolean. Without it a
            # caller sees "halted" and cannot tell level_1 (no new positions)
            # from level_3 (flatten and halt) — two very different events.
            current_level=status.get("current_level"),
            auto_triggers=status.get("auto_triggers", 0),
            manual_triggers=status.get("manual_triggers", 0),
            total_resets=status.get("total_resets", 0),
            message="Kill switch activated. All trading halted.",
        )
    except Exception as exc:
        # A failed activation must NOT read as success. The old code
        # returned a 200 response_model here, so a caller that only checked
        # the status code saw an acknowledged halt that never happened.
        logger.error("kill_switch_activate_failed", extra={"error": str(exc)})
        raise HTTPException(
            status_code=500,
            detail=f"Kill switch activation FAILED — trading may still be live: {exc}",
        )


@router.post("/kill-switch/reset", response_model=KillSwitchStatusResponse)
async def reset_kill_switch(
    request: KillSwitchResetRequest,
    http_request: Request,
) -> KillSwitchStatusResponse:
    """Reset the kill switch — resume trading.

    Requires confirmation string "CONFIRM" to prevent accidental resets.

    Args:
        request: KillSwitchResetRequest with confirmation.
        http_request: HTTP request for accessing app state.

    Returns:
        KillSwitchStatusResponse with updated status.
    """
    # Fail closed — see activate_kill_switch. The old `hasattr(...) and ...`
    # form PASSED when the attribute was absent.
    from fastapi.responses import JSONResponse

    from quant_nanggroe.security.auth import UserRole, require_role

    try:
        require_role(http_request, UserRole.ADMIN)
    except Exception:
        return JSONResponse(
            status_code=403,
            content={"error": "Admin role required to reset kill switch", "status": "forbidden"},
        )

    # ponytail: align to engine constant so reset is actually possible
    from quant_nanggroe.engine.risk.kill_switch import RESET_CONFIRMATION
    if request.confirmation != RESET_CONFIRMATION:
        # 400, not 200: a rejected state change must not look successful.
        # Do not echo the phrase — an intent check is not a hint mechanism.
        raise HTTPException(
            status_code=400,
            detail="Kill switch reset refused: confirmation value is wrong or missing.",
        )

    try:
        from quant_nanggroe.services import get_kill_switch
        ks = get_kill_switch(http_request.app)
        reset_result = ks.reset(confirmation=RESET_CONFIRMATION)
        if reset_result.get("status") == "STILL_ACTIVE":
            return KillSwitchStatusResponse(
                is_active=True,
                message=f"Reset rejected: confirmation mismatch ({reset_result})",
            )
        if reset_result.get("status") == "APPROVAL_REQUIRED":
            # The halt is still up. Reporting "resumed" here would be the one
            # outcome that is both false and dangerous.
            return JSONResponse(
                status_code=409,
                content={
                    "error": "level_3 deactivation requires explicit approval",
                    "reason": reset_result.get("reason", ""),
                    "is_active": True,
                    "status": "approval_required",
                },
            )
        record_audit(
            http_request.app,
            "RISK",
            "WARNING",
            "kill switch reset",
            {"result": reset_result.get("status")},
        )
        return KillSwitchStatusResponse(
            is_active=False,
            message="Kill switch reset. Trading resumed.",
        )
    except Exception as exc:
        # A failed reset is NOT a refusal and NOT a success. Returning 200
        # with a prose message made an error indistinguishable from a
        # confirmation-mismatch refusal, and the caller had no status code
        # to act on.
        logger.error("kill_switch_reset_failed", extra={"error": str(exc)})
        raise HTTPException(
            status_code=500,
            detail=f"Kill switch reset FAILED — the halt state is UNKNOWN: {exc}",
        )


@router.get("/kill-switch/status", response_model=KillSwitchStatusResponse)
async def get_kill_switch_status(http_request: Request) -> KillSwitchStatusResponse:
    """Get kill switch status.

    Args:
        http_request: HTTP request for accessing app state.

    Returns:
        KillSwitchStatusResponse with current status.
    """
    try:
        from quant_nanggroe.services import get_kill_switch
        ks = get_kill_switch(http_request.app)
        status = ks.status()
        return KillSwitchStatusResponse(
            is_active=status.get("is_active", False),
            activated_at=status.get("activated_at"),
            activation_reason=status.get("activation_reason"),
            # Read from kill_switch.py::status()["current_level"] (:407), the
            # same dict `is_active` comes from. Declared on the model but not
            # set here, it serialised as null on every read — a new UNKNOWN
            # where a measured level_3 belonged.
            current_level=status.get("current_level"),
            auto_triggers=status.get("auto_triggers", 0),
            manual_triggers=status.get("manual_triggers", 0),
            total_resets=status.get("total_resets", 0),
            message=status.get("message", ""),
        )
    except Exception:
        # A kill-switch status we could not read is UNKNOWN, not "not halted".
        # Returning is_active=False renders a live level_3 halt as a clear
        # account — the same false all-clear as the /qna-status endpoint, in a
        # second place, which is how the first one was missed.
        logger.exception("kill_switch_status_failed: could not retrieve kill switch status")
        return KillSwitchStatusResponse(
            is_active=None,
            message=(
                "Kill-switch status unavailable. This is UNKNOWN, not 'not "
                "halted' — do not treat this account as safe to trade."
            ),
        )
