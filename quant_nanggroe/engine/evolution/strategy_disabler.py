"""StrategyDisabler — evaluate performance results and disable underperformers.

Delegates to StrategyRegistry for lifecycle-aware disabling. Underperformers
are not instantiated for future trading cycles.
"""

from __future__ import annotations

import logging
from typing import Any

from quant_nanggroe.engine.strategy_lifecycle import StrategyLifecycleManager
from quant_nanggroe.types.engine import StrategyStatus

logger = logging.getLogger(__name__)


class StrategyDisabler:
    """Evaluate strategy performance and recommend disabling."""

    def __init__(
        self,
        min_sharpe: float = 0.5,
        min_win_rate: float = 0.40,
        min_trades: int = 10,
        max_drawdown: float = 15.0,
        lifecycle: StrategyLifecycleManager | None = None,
    ) -> None:
        self.min_sharpe = min_sharpe
        self.min_win_rate = min_win_rate
        self.min_trades = min_trades
        self.max_drawdown = max_drawdown
        self._lifecycle = lifecycle or StrategyLifecycleManager()

    def evaluate(
        self, performance_results: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Return list of strategies to disable with reasons.

        Each entry: {strategy_name, reason, metrics_snapshot}
        Only strategies below thresholds with sufficient trade count qualify.
        """
        to_disable: list[dict[str, Any]] = []

        for result in performance_results:
            name: str = result.get("strategy_name", "")
            trade_count: int = result.get("trade_count", 0)

            if trade_count < self.min_trades:
                continue  # insufficient data

            reasons: list[str] = []

            sharpe = result.get("sharpe", 0.0)
            if sharpe < self.min_sharpe:
                reasons.append(f"sharpe {sharpe:.3f} < {self.min_sharpe}")

            win_rate = result.get("win_rate", 0.0)
            if win_rate < self.min_win_rate:
                reasons.append(f"win_rate {win_rate:.2%} < {self.min_win_rate:.0%}")

            max_dd = result.get("max_drawdown", 0.0)
            if self.max_drawdown > 0 and max_dd > self.max_drawdown:
                reasons.append(f"max_drawdown {max_dd:.1%} > {self.max_drawdown:.0%}")

            if reasons:
                to_disable.append({
                    "strategy_name": name,
                    "reason": "; ".join(reasons),
                    "metrics": result,
                })

        return to_disable

    def disable(self, strategy_name: str, reason: str = "") -> bool:
        """Kill a strategy through the canonical lifecycle manager.

        The old implementation wrote a disable key into the evolved defaults,
        creating a second lifecycle store that could disagree with
        ``StrategyLifecycleManager``: the registry honoured the sentinel while
        the lifecycle file still reported ACTIVE. A strategy with no lifecycle
        record is refused rather than silently registered, because a disable
        without a state history is not auditable.

        Returns True only when the strategy is KILLED after the transition.
        """
        if strategy_name not in self._lifecycle.strategies:
            logger.warning(
                "REFUSING disable of unknown strategy '%s': no lifecycle record",
                strategy_name,
            )
            return False
        state = self._lifecycle.mark_killed(
            strategy_name,
            reason or "StrategyDisabler: performance below threshold",
            attributable=True,
        )
        disabled = state.state != StrategyStatus.ACTIVE
        if disabled:
            logger.warning("Strategy '%s' marked disabled via lifecycle", strategy_name)
        return disabled

    def enable(self, strategy_name: str) -> bool:
        """Return a KILLED/HIBERNATING strategy to ACTIVE via the lifecycle.

        ARCHIVED remains absorbing: the manager refuses the transition and
        this method reports the strategy as not re-enabled.
        """
        if strategy_name not in self._lifecycle.strategies:
            logger.warning(
                "REFUSING enable of unknown strategy '%s': no lifecycle record",
                strategy_name,
            )
            return False
        state = self._lifecycle.mark_active(
            strategy_name, "StrategyDisabler: explicit re-enable"
        )
        enabled = state.state == StrategyStatus.ACTIVE
        if enabled:
            logger.info("Strategy '%s' re-enabled via lifecycle", strategy_name)
        return enabled

    def is_disabled(self, strategy_name: str) -> bool:
        """True when the lifecycle says the strategy is not ACTIVE."""
        state = self._lifecycle.strategies.get(strategy_name)
        return state is not None and state.state != StrategyStatus.ACTIVE
