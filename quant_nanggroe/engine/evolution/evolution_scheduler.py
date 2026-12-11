"""EvolutionScheduler — decides when to trigger evolution runs.

Checks thresholds: minimum trade count, calendar days since last run,
drawdown trigger, consecutive loss streak.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Callable

from quant_nanggroe.engine.evolution.evolution_journal import EvolutionJournal


class EvolutionScheduler:
    """Check if it's time to run evolution."""

    def __init__(
        self,
        threshold_trades: int = 20,
        schedule_days: int = 7,
        drawdown_trigger: float = 5.0,
        consecutive_loss: int = 3,
        drawdown_provider: Callable[[], float | None] | None = None,
    ) -> None:
        self.threshold_trades = threshold_trades
        self.schedule_days = schedule_days
        self.drawdown_trigger = drawdown_trigger
        self.consecutive_loss = consecutive_loss
        self._drawdown_provider = drawdown_provider
        self._reason: str = ""

    def should_run(self, journal: EvolutionJournal) -> bool:
        """Return True if evolution should run."""
        # ── Check time since last run ────────────────────────────────
        last_run = journal.get_last_run()
        now = datetime.now(timezone.utc)
        # `last_ts` must exist even on a first run: with no prior run the
        # scheduled branch below fires (`should_run_scheduled` returns True
        # for a never-run journal) and computes days since `last_ts`.
        # Leaving it as None made the first-ever eligible run crash with
        # UnboundLocalError instead of running. The epoch sentinel skips the
        # cooldown (correct: nothing ran recently) and yields a huge
        # `days_since` (correct: the schedule is overdue).
        last_ts = datetime.min.replace(tzinfo=timezone.utc)
        never_ran = True
        if last_run is not None:
            try:
                last_ts = datetime.fromisoformat(last_run["timestamp"])
                never_ran = False
            except (ValueError, TypeError):
                last_ts = datetime.min.replace(tzinfo=timezone.utc)

            # Ensure timezone-aware comparison
            if last_ts.tzinfo is None:
                last_ts = last_ts.replace(tzinfo=timezone.utc)
            if (now - last_ts) < timedelta(hours=1):
                # Minimum 1-hour cooldown
                self._reason = "Cooldown active — last run < 1 hour ago"
                return False

        # ── Check trade count ────────────────────────────────────────
        # `closed_trades` falls back to the canonical journal, which is where
        # the real fills actually are. The >=20 floor below is a statistical
        # minimum for drawing any conclusion at all; it is not the bug and it
        # is not lowered.
        all_trades = journal.closed_trades(limit=self.threshold_trades)
        if len(all_trades) < self.threshold_trades:
            self._reason = (
                f"Trade count {len(all_trades)} < threshold {self.threshold_trades}"
            )
            return False

        # ── Check consecutive losses across all strategies ───────────
        recent = all_trades[: self.consecutive_loss * 2]
        if len(recent) >= self.consecutive_loss:
            streak = 0
            for t in recent:
                if (t.get("pnl") or 0) <= 0:
                    streak += 1
                    if streak >= self.consecutive_loss:
                        self._reason = f"Consecutive loss streak >= {self.consecutive_loss}"
                        return True
                else:
                    streak = 0

        # ── Check schedule interval ──────────────────────────────────
        # One definition of "is it schedule time": `should_run_scheduled`.
        # The inline duplicate it replaced was the same arithmetic written
        # twice, so the function below had no callers while appearing to be
        # the gate.
        if self.should_run_scheduled(journal):
            if never_ran:
                # Reporting "N days since last run" when nothing ever ran
                # invents a history the journal does not have.
                self._reason = (
                    f"Scheduled — no previous run recorded; "
                    f"interval {self.schedule_days} days"
                )
            else:
                days_since = (now - last_ts).days
                self._reason = f"Scheduled — {days_since} days since last run"
            return True

        # ── Check equity drawdown ────────────────────────────────────
        # `drawdown_trigger` is configured in PERCENT of account equity
        # (`EvolutionConfig.drawdown_trigger`, default 5.0). The journal holds
        # only realised P&L, so a peak-to-trough ratio of the P&L curve is not
        # that quantity; comparing it to this threshold produced a "90%
        # drawdown" from a give-back of earnings. The provider must measure
        # account equity (RiskManager.drawdown_monitor) or return None.
        current_dd = self._equity_drawdown()
        if current_dd is None:
            self._reason = (
                "No trigger conditions met; equity drawdown unavailable, "
                "drawdown gate not evaluated"
            )
            return False
        if current_dd >= self.drawdown_trigger / 100.0:
            self._reason = (
                f"Equity drawdown {current_dd * 100:.2f}% >= trigger "
                f"{self.drawdown_trigger}%"
            )
            return True

        self._reason = "No trigger conditions met"
        return False

    def _equity_drawdown(self) -> float | None:
        """Current account drawdown as a fraction, or None when unmeasured.

        None is not zero: an unavailable measurement must not silently read as
        a clean account. The trigger simply does not fire on unmeasured equity.
        """
        if self._drawdown_provider is None:
            return None
        try:
            value = self._drawdown_provider()
            if value is None:
                return None
            value = float(value)
        except (TypeError, ValueError, RuntimeError):
            return None
        if value != value or value < 0:  # NaN or malformed
            return None
        return min(value, 1.0)

    def get_reason(self) -> str:
        """Return explanation string from last should_run() call."""
        return self._reason

    def should_run_scheduled(self, journal: EvolutionJournal) -> bool:
        """Quick check: has schedule_days elapsed since last run?"""
        last_run = journal.get_last_run()
        if last_run is None:
            return True
        try:
            last_ts = datetime.fromisoformat(last_run["timestamp"])
        except (ValueError, TypeError):
            return True
        if last_ts.tzinfo is None:
            last_ts = last_ts.replace(tzinfo=timezone.utc)
        days_since = (datetime.now(timezone.utc) - last_ts).days
        return days_since >= self.schedule_days
