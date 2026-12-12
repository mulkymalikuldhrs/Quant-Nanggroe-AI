"""The FinalDecider's vetoes must be able to fire.

FinalDecider is documented as the "one final veto" and its output OVERWRITES
the ensemble signal. Two of its legs read as armed and could not fire:

`daily_loss_pct` is produced as a MAGNITUDE —
`abs(min(0, daily_pnl)) / peak_equity` — so it is non-negative by
construction. The check compared it against a NEGATIVE threshold:

    daily_loss_pct <= -max_daily_loss_pct

`0.50 <= -0.05` is False. So is `999.0 <= -0.05`. The daily-loss veto could
not fire for ANY account state, including a total wipeout.

`current_drawdown` was never populated at the call site, so it kept its 0.0
default and `0.0 >= 0.15` was always False.

A veto layer that reads as armed and cannot fire is worse than no veto: it
supplies false assurance that a constitutional backstop exists.

These tests assert the OBSERVABLE outcome — whether the decision is a HOLD and
which leg recorded it. Thresholds are pinned separately so nobody can "fix"
this by loosening a limit.
"""
import pytest

from quant_nanggroe.engine.agentic.final_decider import (
    Action,
    FinalDecider,
    PortfolioState,
    RegimeState,
    RiskState,
    StrategySignal,
)


def _signals(confidence=0.8):
    return [
        StrategySignal(
            action=Action.BUY, confidence=confidence, strategy_name="probe",
            symbol="AAPL", regime_compatibility=1.0,
        ),
    ]


def _regime():
    #  maps to 1.0 in _REGIME_VETO_MAP; an unmapped name falls
    # back to 0.3 and trips the regime leg, which is a different veto and has
    # its own coverage.
    return RegimeState(
        regime="trending_up", volatility="normal", confidence=0.8
    )


def _portfolio(total=0.0, positions=0):
    return PortfolioState(
        total_exposure=total, max_exposure=3.0,
        available_balance=10_000.0, position_count=positions,
        max_positions=20, concentration_pct=0.0, max_concentration_pct=0.3,
    )


def _decide(**risk_kwargs):
    decider = FinalDecider()
    risk = RiskState(**risk_kwargs)
    return decider.decide(
        signals=_signals(), regime=_regime(),
        portfolio=_portfolio(), risk=risk,
    )


def test_a_large_daily_loss_is_vetoed():
    """The defect: a 50% daily loss produced magnitude 0.50, compared `<= -0.05`."""
    d = _decide(daily_loss_pct=0.50)
    assert d.action == Action.HOLD, (
        "a 50% daily loss was NOT vetoed -- the comparison tested a "
        "non-negative magnitude against a negative threshold"
    )
    assert "daily_loss" in (d.vetoed_by or []), (
        f"expected the daily_loss leg, got vetoed_by={d.vetoed_by}"
    )


def test_a_catastrophic_daily_loss_is_vetoed():
    """Even a wipeout must trip it. 999.0 <= -0.05 was False before."""
    d = _decide(daily_loss_pct=999.0)
    assert d.action == Action.HOLD, "a total wipeout was not vetoed"
    assert "daily_loss" in (d.vetoed_by or [])


def test_a_large_weekly_loss_is_vetoed():
    """`weekly_loss_pct` had a producer but NO consumer at all."""
    d = _decide(weekly_loss_pct=0.25)
    assert d.action == Action.HOLD, (
        "a 25% weekly loss was NOT vetoed -- weekly_loss_pct was produced and "
        "then never read"
    )
    assert "weekly_loss" in (d.vetoed_by or [])


def test_current_drawdown_at_the_limit_is_vetoed():
    """`current_drawdown` was left at 0.0 by its producer."""
    d = _decide(current_drawdown=0.20)
    assert d.action == Action.HOLD, (
        "a 20% drawdown was NOT vetoed -- current_drawdown was never "
        "populated, so the check always saw 0.0"
    )
    assert "drawdown" in (d.vetoed_by or [])


def test_a_healthy_account_is_not_vetoed_by_these_legs():
    """Positive control: the vetoes must not fire on a normal account.

    Without this, a test asserting only that a HOLD happened would pass even if
    the veto fired unconditionally.
    """
    d = _decide(
        daily_loss_pct=0.004, weekly_loss_pct=0.02,
        current_drawdown=0.01,
    )
    assert d.action != Action.HOLD, (
        "a healthy account was vetoed -- the corrected comparisons are "
        f"firing outside their limits: {d.vetoed_by}"
    )


def test_the_thresholds_were_not_loosened():
    """Pin the limits. The fix was the COMPARISON, not the number."""
    r = RiskState()
    assert r.max_daily_loss_pct == 0.05, (
        f"the daily loss limit was changed to {r.max_daily_loss_pct}; it must "
        "stay 0.05. The defect was the sign convention, not the threshold."
    )
    assert r.max_weekly_loss_pct == 0.10
    assert r.max_drawdown == 0.15


@pytest.mark.parametrize("loss_pct", [0.05, 0.06, 0.10, 0.5])
def test_the_daily_limit_is_inclusive_at_its_boundary(loss_pct):
    """At exactly the limit the veto must fire — that is what a limit means."""
    d = _decide(daily_loss_pct=loss_pct)
    assert d.action == Action.HOLD, (
        f"a {loss_pct:.0%} daily loss met the 5% limit but was not vetoed"
    )