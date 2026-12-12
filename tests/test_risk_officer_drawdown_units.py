"""RiskOfficer's drawdown check must compare like with like.

The producer (`autonomous.py:1051`) emits `max_drawdown` in DOLLARS --
`peak_equity - current_equity`. The consumer compared it directly against
`weekly_limit`, a FRACTION (`constants.py`, 0.03).

So on any account above about $33 of equity, every drawdown of $0.03 or more
vetoed all trading permanently. A $0.04 drawdown "breached" a 3% limit.

This is the same failure shape as the FinalDecider sign bug: the number in the
check is not the number the limit was written in. A gate that fires on a
condition that cannot exist is no protection at all.

The sibling daily check one line above normalises correctly, so this was the
odd one out rather than an intentional convention.
"""
import pandas as pd

from quant_nanggroe.engine.agentic.committee.agents import RiskOfficer


def _vote(equity, max_drawdown):
    officer = RiskOfficer()
    return officer.analyze(
        "AAPL", pd.DataFrame(),
        portfolio_state={
            "equity": equity,
            "daily_pnl": 0.0,          # isolate the drawdown leg
            "open_positions": 0,
            "max_drawdown": max_drawdown,
        },
    )


def _vetoed(v):
    # AgentVote has five fields; the sixth positional ("status") is discarded,
    # so the observable veto signal is a bearish bias with zero confidence.
    return v.bias == "bearish" and v.confidence == 0.0


def test_a_three_percent_drawdown_vetoes():
    """3% of $10,000 = $300 -- a genuine breach of the weekly limit."""
    v = _vote(10_000.0, 300.0)
    assert _vetoed(v), "a 3% drawdown was not vetoed"
    assert any("drawdown" in e.lower() for e in v.evidence)


def test_a_sub_limit_drawdown_does_not_veto():
    """THE DEFECT. $20 on a $10,000 account is 0.2% -- far inside 3%.

    Compared as raw dollars, `20 >= 0.03` is True, so this vetoed.
    """
    v = _vote(10_000.0, 20.0)
    assert not _vetoed(v), (
        f"a 0.2% drawdown was vetoed as if it were 3% -- the dollar amount was "
        f"compared against a fractional limit. evidence={v.evidence}"
    )


def test_a_hair_of_noise_does_not_halt_a_small_account():
    """The sharpest version: $1 on a $100 account is 1%, well inside 3%."""
    v = _vote(100.0, 1.0)
    assert not _vetoed(v), (
        "a $1 drawdown on a $100 account (1%) vetoed all trading -- the check "
        f"cannot be comparing dollars against a fraction. evidence={v.evidence}"
    )


def test_a_real_breach_on_a_small_account_still_vetoes():
    """Positive control: the leg must still fire on a genuine breach."""
    assert _vetoed(_vote(100.0, 10.0)), (
        "a 10% drawdown was not vetoed -- the fix must not have disabled the leg"
    )


def test_zero_drawdown_does_not_veto():
    assert not _vetoed(_vote(10_000.0, 0.0))


def test_unknown_equity_still_fails_closed():
    """The pre-existing fail-closed guard must survive."""
    v = _vote(0.0, 0.0)
    assert _vetoed(v), (
        "an unknown equity must fail closed -- limits cannot be verified"
    )


def test_the_boundary_is_a_percentage_not_a_dollar_amount():
    """The limit was not loosened; only its UNITS were corrected.

    Observed through the vote rather than a module constant, because
    `reload_risk_limits` rewrites `MAX_DAILY_LOSS` from config (0.02
    constitutional default, 0.05 once loaded) and a global assertion would be
    order-dependent. What must hold is that the boundary scales with equity:
    2.9% passes and 3.1% vetoes, at either account size.
    """
    for equity in (100.0, 10_000.0, 1_000_000.0):
        assert not _vetoed(_vote(equity, equity * 0.029)), (
            f"a 2.9% drawdown vetoed on a ${equity:,.0f} account -- the limit "
            "moved, or the comparison is not a fraction of equity"
        )
        assert _vetoed(_vote(equity, equity * 0.031)), (
            f"a 3.1% drawdown did not veto on a ${equity:,.0f} account -- the "
            "leg is disabled at this account size"
        )