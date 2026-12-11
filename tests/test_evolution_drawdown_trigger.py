"""The evolution drawdown gate must measure account equity, not P&L.

`drawdown_trigger` is a percentage of EQUITY. The scheduler used to compare it
to a peak-to-trough ratio of cumulated P&L, so a profitable account giving back
earnings could report a 90% "drawdown". The scheduler now takes a provider that
returns RiskManager's equity drawdown (fraction) and refuses to fire when that
measurement is unavailable.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from quant_nanggroe.engine.evolution.evolution_scheduler import EvolutionScheduler

_DRAWDOWN_TEST_NEGATIVE_CONTROL = (
    "test_positive_pnl_with_deep_equity_drawdown_still_triggers"
)


class _Journal:
    """Just enough EvolutionJournal for the three gates before drawdown."""

    def __init__(self, pnls=None):
        self._rows = [
            {"pnl": pnl, "outcome": "win" if pnl > 0 else "loss"}
            for pnl in (pnls or [10.0] * 20)
        ]
        self._last_run = {
            "timestamp": (
                datetime.now(timezone.utc) - timedelta(days=3)
            ).isoformat()
        }

    def get_last_run(self):
        return self._last_run

    def closed_trades(self, limit=None):
        return self._rows if limit is None else self._rows[:limit]


def _scheduler(drawdown):
    return EvolutionScheduler(
        threshold_trades=20,
        schedule_days=7,
        drawdown_trigger=5.0,
        drawdown_provider=drawdown,
    )


def test_equity_drawdown_above_trigger_fires():
    sched = _scheduler(lambda: 0.08)
    assert sched.should_run(_Journal()) is True
    assert "Equity drawdown 8.00%" in sched.get_reason()
    assert "5.0%" in sched.get_reason()


def test_equity_drawdown_below_trigger_does_not_fire():
    sched = _scheduler(lambda: 0.02)
    assert sched.should_run(_Journal()) is False
    assert "No trigger conditions met" in sched.get_reason()


def test_unavailable_drawdown_is_not_zero_and_does_not_fire():
    sched = _scheduler(lambda: None)
    assert sched.should_run(_Journal()) is False
    assert "unavailable" in sched.get_reason()


def test_raising_provider_is_treated_as_unmeasured():
    def _broken():
        raise RuntimeError("risk manager not attached")

    sched = _scheduler(_broken)
    assert sched.should_run(_Journal()) is False
    assert "unavailable" in sched.get_reason()


def test_positive_pnl_with_deep_equity_drawdown_still_triggers():
    """Negative control: profit does not mask a real loss of account equity.

    Every closed trade is a winner (+200 total), so any P&L-based metric would
    report no drawdown. Equity is 8% below its peak, which must still fire.
    """
    sched = _scheduler(lambda: 0.08)
    journal = _Journal(pnls=[10.0] * 20)
    assert sum(row["pnl"] for row in journal.closed_trades()) > 0
    assert sched.should_run(journal) is True
    assert "Equity drawdown" in sched.get_reason()


@pytest.mark.parametrize("bad", [-0.01, float("nan"), "not-a-number"])
def test_malformed_drawdown_values_do_not_fire(bad):
    sched = _scheduler(lambda: bad)
    assert sched.should_run(_Journal()) is False
    assert "unavailable" in sched.get_reason()
