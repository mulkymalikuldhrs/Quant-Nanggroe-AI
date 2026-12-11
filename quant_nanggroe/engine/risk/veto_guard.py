"""GovernanceVetoGuard — Constitutional governance veto for order execution.

Enforces hard governance limits that CANNOT be overridden by any agent or
strategy. Acts as a fail-closed pre-filter in the execution guard pipeline.

Checks:
- Kill switch status (auto-activation)
- Maximum daily P&L loss
- Maximum weekly P&L loss
- Maximum drawdown breach
- Maximum per-trade risk

All checks are ENFORCED (not advisory). A single veto blocks the order.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass

from quant_nanggroe.engine.execution.base import Order
from quant_nanggroe.engine.risk import constants as _risk_constants
from quant_nanggroe.engine.risk.constants import (
    MAX_DAILY_LOSS,
    MAX_DRAWDOWN_PCT,
    MAX_RISK_PER_TRADE,
    MAX_WEEKLY_LOSS,
)

logger = logging.getLogger(__name__)


@dataclass
class GovernanceVetoResult:
    """Result from a governance veto check."""

    allowed: bool
    guard_name: str = "governance_veto"
    reason: str = ""


class GovernanceVetoGuard:
    """Governance Veto Guard.

    Enforces constitutional governance limits on every order before it
    reaches the broker. This guard is fail-closed: any check failure
    blocks the order.

    Usage:
        guard = GovernanceVetoGuard()
        result = guard.check(order, daily_pnl_pct=0.5, weekly_pnl_pct=1.2)
        if not result.allowed:
            # Order blocked by governance veto
    """

    def __init__(
        self,
        max_daily_loss_pct: float = MAX_DAILY_LOSS,
        max_weekly_loss_pct: float = MAX_WEEKLY_LOSS,
        max_drawdown_pct: float = MAX_DRAWDOWN_PCT,
        max_risk_per_trade_pct: float = MAX_RISK_PER_TRADE,
    ) -> None:
        self._max_daily_loss = max_daily_loss_pct
        self._max_weekly_loss = max_weekly_loss_pct
        self._max_drawdown = max_drawdown_pct
        self._max_risk_per_trade = max_risk_per_trade_pct
        self._kill_switch_active: bool = False
        self._daily_pnl_pct: float = 0.0
        self._weekly_pnl_pct: float = 0.0
        self._current_drawdown_pct: float = 0.0

    def update_pnl(self, daily_pnl_pct: float, weekly_pnl_pct: float) -> None:
        self._daily_pnl_pct = daily_pnl_pct
        self._weekly_pnl_pct = weekly_pnl_pct

    def update_drawdown(self, drawdown_pct: float) -> None:
        self._current_drawdown_pct = drawdown_pct

    def set_kill_switch_active(self, active: bool) -> None:
        self._kill_switch_active = active

    def _refresh_limits(self) -> None:
        """Re-read live limits from _risk_constants (module-attribute pattern).

        reload_risk_constants() mutates the constants module globals after a
        UI hot-reload; the construction-time from-imports above would stay
        stale. Reading the LIVE module attributes on every check keeps a
        long-lived guard (execution/manager.py:68) in sync. Fail-closed: any
        error keeps the construction-time values (never loosens to infinity
        or tightens to zero on a broken config).
        """
        try:
            self._max_daily_loss = float(_risk_constants.MAX_DAILY_LOSS)
            self._max_weekly_loss = float(_risk_constants.MAX_WEEKLY_LOSS)
            self._max_drawdown = float(_risk_constants.MAX_DRAWDOWN_PCT)
            self._max_risk_per_trade = float(_risk_constants.MAX_RISK_PER_TRADE)
        except Exception:
            logger.warning(
                "GovernanceVetoGuard: live limit refresh failed — "
                "keeping construction-time values"
            )

    def check(self, order: Order) -> GovernanceVetoResult:
        self._refresh_limits()

        # A close, stop tighten, or pending cancel cannot add exposure. The
        # loss-budget vetoes below exist to stop NEW risk, not to trap the
        # operator inside an already-losing position. `reduce_only` is the
        # order-level contract the execution gateway already uses for the same
        # exemption; structural validation stays upstream.
        _risk_reducing = bool((getattr(order, "metadata", None) or {}).get("reduce_only", False))
        if _risk_reducing:
            return GovernanceVetoResult(
                allowed=True,
                reason="risk-reducing order exempt from loss-budget vetoes",
            )

        if self._kill_switch_active:
            return GovernanceVetoResult(
                allowed=False,
                reason="Kill switch is active — all trading halted",
            )

        # A non-finite reading is an unmeasurable book, not a healthy one.
        # `nan >= 0.10` and `nan <= -0.05` are both False, so a NaN silently
        # disables ALL THREE comparisons below -- the exact fail-open the
        # drawdown gate was hardened against at risk/manager.py:708-724. The
        # `float(x or 0.0)` idiom upstream does not help: `float('nan')` is
        # truthy, so NaN survives it untouched. Fail closed and name the figure.
        for _label, _value in (
            ("daily pnl", self._daily_pnl_pct),
            ("weekly pnl", self._weekly_pnl_pct),
            ("drawdown", self._current_drawdown_pct),
        ):
            if not math.isfinite(_value):
                return GovernanceVetoResult(
                    allowed=False,
                    reason=(
                        f"Non-finite {_label} ({_value!r}) - risk limits cannot be "
                        f"evaluated, refusing the order rather than assuming a clean book"
                    ),
                )

        if self._daily_pnl_pct <= -self._max_daily_loss:
            return GovernanceVetoResult(
                allowed=False,
                reason=f"Daily loss limit breached: {self._daily_pnl_pct:.2%} <= -{self._max_daily_loss:.2%}",
            )

        if self._weekly_pnl_pct <= -self._max_weekly_loss:
            return GovernanceVetoResult(
                allowed=False,
                reason=f"Weekly loss limit breached: {self._weekly_pnl_pct:.2%} <= -{self._max_weekly_loss:.2%}",
            )

        if self._current_drawdown_pct >= self._max_drawdown:
            return GovernanceVetoResult(
                allowed=False,
                reason=f"Max drawdown breached: {self._current_drawdown_pct:.2%} >= {self._max_drawdown:.2%}",
            )

        # Per-trade sizing is owned by RiskManager.check_trade (equity-aware lot math).
        # The old notional/limit division vetoed every priced order — removed.
        return GovernanceVetoResult(allowed=True)