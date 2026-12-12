"""Risk API — kill-switch, trading permission, exposure.

Mounted at /api/risk. Aggregates three independent facts:

1. Kill-switch status (engine/risk/kill_switch.py)
2. Trading permission (engine/risk/trading_permission.py)
3. Exposure/risk data (engine/risk/manager.py RiskManager)

Each fact is reported independently: a missing kill-switch read is UNKNOWN,
not "not halted". A missing permission read is DENY, not "permitted".
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Request

from quant_nanggroe.engine.risk.kill_switch import KillSwitch
from quant_nanggroe.engine.risk.trading_permission import TradingPermissionDenied

logger = logging.getLogger(__name__)
router = APIRouter()


def _resolve_kill_switch() -> Any:
    """Resolve the shared file-backed kill switch."""
    from quant_nanggroe.engine.risk.kill_switch import configure_kill_switch_file
    configure_kill_switch_file()
    return KillSwitch()


@router.get("")
async def get_risk(http_request: Request) -> dict[str, Any]:
    """Aggregate risk state: kill switch, permission, exposure.

    Returns:
      kill_switch: { active: bool|null, level: str|null, reason: str|null }
      permission:  { may_trade: bool|null, reason: str|null }
      exposure:    { var_95: float|null, max_drawdown: float|null,
                     current_drawdown: float|null, daily_pnl_pct: float|null }
    """
    result: dict[str, Any] = {
        "kill_switch": {"active": None, "level": None, "reason": None},
        "permission": {"may_trade": None, "reason": None},
        "exposure": {
            "var_95": None,
            "max_drawdown": None,
            "current_drawdown": None,
            "daily_pnl_pct": None,
        },
    }

    # ── Kill switch ──
    try:
        ks = _resolve_kill_switch()
        active = bool(ks.can_trade())
        result["kill_switch"]["active"] = active
        try:
            level = ks.level()
            if level is not None:
                result["kill_switch"]["level"] = str(level)
        except Exception:
            pass
        try:
            reason = ks.reason()
            if reason:
                result["kill_switch"]["reason"] = str(reason)
        except Exception:
            pass
    except Exception as exc:
        logger.warning("kill_switch_unreadable: %s", exc)
        # active stays None = UNKNOWN

    # ── Trading permission ──
    # Read from the risk manager if one is registered for the current account.
    # No account identity in the request → permission is UNKNOWN.
    try:
        from quant_nanggroe.services import get_risk_manager
        rm = get_risk_manager(http_request.app)
        if rm is not None:
            # Use a synthetic check to see if trading is permitted at all.
            # We check with a zero-size trade on a neutral symbol.
            verdict = rm.check_trade(
                symbol="__PERMISSION_PROBE__",
                direction="BUY",
                lot_size=0.0,
                entry=1.0,
                stop_loss=0.0,
                account_balance=10000.0,
                strategy=None,
                risk_reducing=False,
            )
            may_trade = verdict.get("verdict") == "APPROVED"
            result["permission"]["may_trade"] = may_trade
            result["permission"]["reason"] = verdict.get("reason", "")
    except TradingPermissionDenied as exc:
        result["permission"]["may_trade"] = False
        result["permission"]["reason"] = str(exc)
    except Exception as exc:
        logger.warning("permission_unreadable: %s", exc)
        # may_trade stays None = UNKNOWN (deny by default at the gateway)

    # ── Exposure ──
    try:
        from quant_nanggroe.services import get_risk_manager
        rm = get_risk_manager(http_request.app)
        if rm is not None:
            # Read current exposure state from the risk manager
            state = rm.get_state() if hasattr(rm, "get_state") else {}
            result["exposure"]["var_95"] = state.get("var_95")
            result["exposure"]["max_drawdown"] = state.get("max_drawdown")
            result["exposure"]["current_drawdown"] = state.get("current_drawdown")
            result["exposure"]["daily_pnl_pct"] = state.get("daily_pnl_pct")
    except Exception as exc:
        logger.warning("exposure_unreadable: %s", exc)
        # exposure fields stay None = UNKNOWN

    return result
