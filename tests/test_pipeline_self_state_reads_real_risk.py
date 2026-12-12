"""The pipeline's self-audit must see the real risk state.

`_pipeline_self_state` read `self._risk_manager`, an attribute the pipeline
never assigns -- it keeps its risk manager on the ExecutionManager
(`self._em`, built at :475). So the lookup always failed, every field fell to
its literal default, and `SelfAware` reasoned over a permanently zero account.

The consequence was an inverted failure: `self_aware.py` guards its drawdown
check on `if s.peak_equity > 0`, so a peak of 0 disabled the branch and the
organism reported "HEALTHY: equity 0, daily P&L 0, 0 open positions" on every
cycle while actively trading. A monitor that cannot see, reporting healthy, is
the same defect class as a gate that cannot fire.

These tests assert the numbers the self-model actually reports.
"""
import pytest

from quant_nanggroe.engine.risk.manager import RiskManager


class _EM:
    def __init__(self, rm):
        self._risk_manager = rm


class _SelfAware:
    def __init__(self):
        self._history = []


def _pipeline(em):
    from quant_nanggroe.engine.agentic.autonomous import AutonomousPipeline

    p = AutonomousPipeline.__new__(AutonomousPipeline)
    p._em = em
    p._self_aware = _SelfAware()
    p._last_result = None
    return p


@pytest.fixture(autouse=True)
def _neutral_awareness(monkeypatch):
    """The journal feed is covered elsewhere; this file is about the state."""
    monkeypatch.setattr(
        "quant_nanggroe.engine.analytics.trade_awareness.explain_journal",
        lambda limit=25: [],
    )


def _rm(equity=10_000.0, peak=10_000.0, daily=0.0, positions=()):
    rm = RiskManager(initial_equity=peak)
    rm.state.current_equity = equity
    rm.state.peak_equity = peak
    rm.state.daily_pnl = daily
    rm.state.active_positions = list(positions)
    return rm


def test_self_state_reports_the_real_equity():
    """THE defect: every field defaulted to 0.0."""
    s = _pipeline(_EM(_rm(equity=10_000.0)))._pipeline_self_state()

    assert s.equity == 10_000.0, (
        f"self-model reported equity {s.equity} instead of the risk manager's "
        f"10,000.0 -- it is reading an attribute the pipeline never assigns"
    )
    assert s.peak_equity == 10_000.0


def test_self_state_reports_a_real_loss():
    """A losing account must not read as flat."""
    s = _pipeline(_EM(_rm(daily=-1_250.0)))._pipeline_self_state()
    assert s.daily_pnl == -1_250.0, (
        f"self-model reported daily P&L {s.daily_pnl} instead of -1,250.0; a "
        "loss renders as a clean day"
    )


def test_self_state_reports_open_positions():
    s = _pipeline(_EM(_rm(positions=["XAUUSD", "EURUSD"])))._pipeline_self_state()
    assert s.open_positions == 2, (
        f"self-model counted {s.open_positions} open positions; the risk "
        "manager holds 2"
    )


def test_self_state_reports_veto_counts():
    rm = _rm()
    rm._veto_count = 7
    rm._approval_count = 3
    s = _pipeline(_EM(rm))._pipeline_self_state()
    assert s.veto_count == 7, f"veto_count reported as {s.veto_count}, expected 7"
    assert s.approval_count == 3


def test_a_nonzero_peak_makes_the_drawdown_branch_reachable():
    """`self_aware.py` guards drawdown on `if s.peak_equity > 0`.

    With a permanently-zero peak that branch never ran, so no drawdown could
    ever be reported as an anomaly.
    """
    s = _pipeline(_EM(_rm(equity=7_000.0, peak=10_000.0)))._pipeline_self_state()

    assert s.peak_equity > 0, (
        "peak_equity is 0, so self_aware's drawdown check is dead code and a "
        "30%-under-water account reads as healthy"
    )
    assert s.equity < s.peak_equity, "equity should be below peak for this case"


def test_a_pipeline_without_an_execution_manager_does_not_crash():
    """No ExecutionManager is a legitimate state (construction order).

    It must report unmeasured, not crash and not invent a healthy account.
    """
    s = _pipeline(None)._pipeline_self_state()

    assert s.equity == 0.0
    assert s.peak_equity == 0.0, (
        "with no risk manager there is no measured peak; it must not borrow a "
        "number from somewhere else"
    )