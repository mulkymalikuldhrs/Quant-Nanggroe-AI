"""Liquidity Filter Guard — Prevent orders in illiquid conditions.

Filters orders based on minimum liquidity thresholds to avoid
slippage and market impact in thin markets.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from quant_nanggroe.engine.execution.base import Order


@dataclass
class GuardCheckResult:
    """Result from a guard check."""

    allowed: bool
    reason: str = ""


class LiquidityFilterGuard:
    """Liquidity Filter Guard.

    Blocks orders when estimated liquidity is below a threshold.
    Configurable minimum volume and max spread.

    Usage:
        guard = LiquidityFilterGuard(min_volume=1000, max_spread_bps=50)
        result = guard.check(order)
        if not result.allowed:
            # Order blocked by liquidity filter
    """

    def __init__(
        self,
        min_volume: float = 0.0,
        max_spread_bps: float = 100.0,
    ) -> None:
        self._min_volume = min_volume
        self._max_spread_bps = max_spread_bps

    @property
    def name(self) -> str:
        return "liquidity_filter"

    def check(self, order: Order) -> GuardCheckResult:
        """Check if order passes liquidity filter.

        Currently a permissive pass-through since real-time liquidity
        data is not yet wired. Fail-closed when liquidity data is
        available and below threshold.
        """
        # No liquidity data wired yet — pass through permissively.
        # When liquidity data is available, check:
        #   if estimated_volume < self._min_volume: deny
        #   if estimated_spread_bps > self._max_spread_bps: deny
        return GuardCheckResult(allowed=True, reason="liquidity check passed (no data wired)")

    def record_trade(self, symbol: str) -> None:
        """Record trade for liquidity tracking."""
        pass

    def reset(self, symbol: Optional[str] = None) -> None:
        """Reset liquidity tracking."""
        pass
