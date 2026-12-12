"""
Darwinian Strategy Lifecycle
=============================
From HermesQuantOS — Strategy states: ACTIVE → HIBERNATING → KILLED.

Auto-kill strategies with negative expectancy after 20+ trades.
Survival of the fittest.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel, Field

from quant_nanggroe.types.engine import StrategyStatus

_STATE_DIR = Path(__file__).resolve().parent.parent.parent / "paper_state"
_STATE_FILE = _STATE_DIR / "strategy_lifecycle.json"


logger = logging.getLogger(__name__)

class StrategyState(BaseModel):
    """State of a single strategy."""

    model_config = {"arbitrary_types_allowed": True}

    name: str
    description: str = ""
    state: StrategyStatus = StrategyStatus.ACTIVE
    trades_count: int = 0
    wins: int = 0
    losses: int = 0
    total_pnl: float = 0.0
    max_drawdown: float = 0.0
    expectancy: float = 0.0
    win_rate: float = 0.0
    registered_at: datetime = Field(default_factory=datetime.now)
    last_evaluated: datetime | None = None
    state_history: list[dict[str, Any]] = Field(default_factory=list)

    # Cumulative win/loss amounts for proper average calculation
    _cum_wins: float = 0.0
    _cum_losses: float = 0.0


class StrategyLifecycleManager:
    """
    Darwinian strategy evolution: survival of the fittest.

    Strategy states:
    - ACTIVE: Strategy is live and generating trades
    - HIBERNATING: Strategy paused due to excessive drawdown
    - KILLED: Strategy permanently disabled due to negative expectancy

    Auto-evaluation triggers:
    - After MIN_TRADES_FOR_EVALUATION trades
    - Negative expectancy → KILLED
    - Excessive drawdown → HIBERNATING
    - Recovery from hibernation → ACTIVE
    """

    MIN_TRADES_FOR_EVALUATION = 20
    HIBERNATE_MAX_DRAWDOWN = 0.15  # 15% max drawdown
    KILL_NEGATIVE_EXPECTANCY = True

    def __init__(self) -> None:
        self.strategies: dict[str, StrategyState] = {}
        self._load()  # fail-closed: fresh manager sees persisted KILLED/HIBERNATING

    # ── Persistence ──────────────────────────────────────────────────────

    def _load(self) -> None:
        """Load state from paper_state/strategy_lifecycle.json if it exists."""
        if not _STATE_FILE.exists():
            return
        try:
            data = json.loads(_STATE_FILE.read_text(encoding="utf-8"))
            for name, raw in data.get("strategies", {}).items():
                self.strategies[name] = StrategyState.model_validate(raw)
        except Exception:
            pass

    def _persist(self) -> None:
        """Atomic write of current state to paper_state/strategy_lifecycle.json."""
        _STATE_DIR.mkdir(parents=True, exist_ok=True)
        payload = {
            "strategies": {
                name: s.model_dump(mode="json")
                for name, s in self.strategies.items()
            }
        }
        fd, tmp = tempfile.mkstemp(dir=str(_STATE_DIR), suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
            os.replace(tmp, str(_STATE_FILE))
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass

    def register_strategy(self, name: str, description: str = "") -> StrategyState:
        """Register a new strategy for lifecycle tracking.

        Args:
            name: Strategy name.
            description: Strategy description.

        Returns:
            The newly created StrategyState.
        """
        strategy = StrategyState(
            name=name,
            description=description,
            state_history=[{"state": StrategyStatus.ACTIVE, "timestamp": datetime.now().isoformat()}],
        )
        self.strategies[name] = strategy
        return strategy

    def update_strategy(
        self,
        name: str,
        pnl: float,
        is_win: bool,
        current_drawdown: float = 0.0,
    ) -> StrategyState:
        """
        Update strategy performance after a trade.

        Args:
            name: Strategy name
            pnl: Trade PnL
            is_win: Whether the trade was a win
            current_drawdown: Current drawdown percentage

        Returns:
            Updated strategy state
        """
        if name not in self.strategies:
            self.register_strategy(name)

        strategy = self.strategies[name]
        strategy.trades_count += 1
        strategy.total_pnl += pnl
        strategy.max_drawdown = max(strategy.max_drawdown, current_drawdown)

        # Track cumulative win/loss amounts for proper average calculation
        if is_win:
            strategy.wins += 1
            strategy._cum_wins += pnl
        else:
            strategy.losses += 1
            strategy._cum_losses += abs(pnl)

        # Calculate expectancy using proper average win/loss
        if strategy.trades_count > 0:
            strategy.win_rate = strategy.wins / strategy.trades_count
            avg_win = strategy._cum_wins / max(strategy.wins, 1)
            avg_loss = strategy._cum_losses / max(strategy.losses, 1) if strategy.losses > 0 else 0.0
            strategy.expectancy = strategy.win_rate * avg_win - (1 - strategy.win_rate) * avg_loss

        strategy.last_evaluated = datetime.now()

        # Guard: reject updates to KILLED strategies
        if strategy.state == StrategyStatus.KILLED:
            return strategy

        # Evaluate lifecycle
        self._evaluate_lifecycle(name)

        self._persist()
        return strategy

    def _evaluate_lifecycle(self, name: str) -> None:
        """Evaluate strategy lifecycle state."""
        strategy = self.strategies[name]

        if strategy.trades_count < self.MIN_TRADES_FOR_EVALUATION:
            return

        # Kill condition: negative expectancy
        if self.KILL_NEGATIVE_EXPECTANCY and strategy.expectancy < 0:
            self._transition(name, StrategyStatus.KILLED, f"Negative expectancy after {strategy.trades_count} trades")
            return

        # Hibernate condition: max drawdown exceeded
        if strategy.max_drawdown > self.HIBERNATE_MAX_DRAWDOWN:
            self._transition(
                name,
                StrategyStatus.HIBERNATING,
                f"Max drawdown {strategy.max_drawdown:.2%} > {self.HIBERNATE_MAX_DRAWDOWN:.2%}",
            )
            return

        # If hibernating but recovered, reactivate
        if strategy.state == StrategyStatus.HIBERNATING and strategy.expectancy > 0:
            self._transition(name, StrategyStatus.ACTIVE, "Recovered — positive expectancy")

    def _transition(self, name: str, new_state: StrategyStatus, reason: str) -> None:
        """Transition strategy to new state.

        ARCHIVED is absorbing. Retirement is the end of the road: a strategy
        that was tried, failed under its own parameters, and failed again after
        tuning must not be revived by a later scorecard reading positive. That
        would silently un-retire it on evidence gathered about a different
        (older) configuration, and the tuning history would be lost with it.

        Args:
            name: Strategy name.
            new_state: Target StrategyStatus.
            reason: Reason for the transition.
        """
        strategy = self.strategies[name]
        old_state = strategy.state

        if old_state == new_state:
            return

        if old_state == StrategyStatus.ARCHIVED:
            logger.warning(
                "ARCHIVE IS ABSORBING: refusing %s -> %s for %s (%s). "
                "Retirement is terminal; nothing promotes out of ARCHIVED.",
                old_state.value, new_state.value, name, reason,
            )
            return

        strategy.state = new_state
        strategy.state_history.append(
            {
                "state": new_state.value,
                "timestamp": datetime.now().isoformat(),
                "reason": reason,
            }
        )
        self._persist()

    def archive(self, name: str, reason: str) -> StrategyState:
        """Retire a strategy permanently, recording why.

        The terminal step after a KILL: the strategy is removed from the live
        population while its history survives, so the retirement is auditable
        instead of being an invisible deletion.

        Args:
            name: Strategy name.
            reason: Why the strategy is being retired.

        Returns:
            The archived StrategyState.
        """
        if name not in self.strategies:
            self.register_strategy(name)
        if self.strategies[name].state != StrategyStatus.ARCHIVED:
            self._transition(name, StrategyStatus.ARCHIVED, reason)
        return self.strategies[name]

    def mark_active(self, name: str, reason: str) -> StrategyState:
        """Return a disabled strategy to service after a validated re-fit.

        The self-improvement loop KILLs a strategy whose re-fit did not beat
        its baseline and keeps reviewing it; when a later mutation DOES beat
        the baseline, the strategy must actually come back. Updating the
        parameters without this transition left it KILLED while the review
        reported a promotion — a status that lies about live exposure.

        ARCHIVED stays absorbing: ``_transition`` refuses the move and logs it.
        """
        if name not in self.strategies:
            self.register_strategy(name)
        if self.strategies[name].state != StrategyStatus.ACTIVE:
            self._transition(name, StrategyStatus.ACTIVE, reason)
        return self.strategies[name]

    def get_archived(self) -> list[str]:
        """Names of retired strategies — the permanent graveyard."""
        return [
            n for n, s in self.strategies.items()
            if s.state == StrategyStatus.ARCHIVED
        ]

    def get_active_strategies(self) -> list[str]:
        """Get list of active strategy names."""
        return [name for name, s in self.strategies.items() if s.state == StrategyStatus.ACTIVE]

    def mark_killed(
        self,
        name: str,
        reason: str,
        attributable: Optional[bool] = None,
    ) -> StrategyState:
        """Public kill switch for external evaluators (e.g. StrategyEvaluator.review_all).

        Args:
            name: Strategy name.
            reason: Why the strategy is being disabled.
            attributable: Whether the evidence can be attributed to THIS
                strategy. ``None`` means the caller did not say — and an
                unstated basis is not an established one, so the kill is
                refused.

        The guard lives here because it is the chokepoint every caller passes
        through, including ``StrategyEvaluator.review_all``, which passes no
        attribution information at all. The default is therefore REFUSAL, not
        permission: an earlier ``attributable: bool = True`` default let that
        caller's kill straight through, which is how 14 strategies were disabled
        on rows the scorecard marks untrustworthy. Fail-open defaults are how a
        guard looks present and does nothing.

        Registers unknown names as ACTIVE first so the transition is recorded.
        Already-KILLED is a no-op. Persists via _transition.
        """
        if name not in self.strategies:
            self.register_strategy(name)
        if not attributable:
            logger.warning(
                "REFUSING KILL for %s: evidence is not attributable to this "
                "strategy (%s). A kill issued on unattributable rows disables a "
                "strategy over trades that may belong to others.",
                name, reason,
            )
            return self.strategies[name]
        if self.strategies[name].state != StrategyStatus.KILLED:
            self._transition(name, StrategyStatus.KILLED, reason)
        return self.strategies[name]

    def get_strategy_report(self) -> dict[str, Any]:
        """Get comprehensive strategy lifecycle report."""
        return {
            "total_strategies": len(self.strategies),
            "active": len([s for s in self.strategies.values() if s.state == StrategyStatus.ACTIVE]),
            "hibernating": len([s for s in self.strategies.values() if s.state == StrategyStatus.HIBERNATING]),
            "killed": len([s for s in self.strategies.values() if s.state == StrategyStatus.KILLED]),
            "strategies": {
                name: {
                    "state": s.state.value,
                    "trades": s.trades_count,
                    "win_rate": f"{s.win_rate:.1%}",
                    "expectancy": round(s.expectancy, 4),
                    "max_dd": f"{s.max_drawdown:.2%}",
                    "total_pnl": round(s.total_pnl, 2),
                }
                for name, s in self.strategies.items()
            },
        }
