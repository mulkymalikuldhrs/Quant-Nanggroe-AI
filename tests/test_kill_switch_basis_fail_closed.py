"""`RiskEnforcer.is_kill_switch_triggered` must fail CLOSED when the equity
basis cannot be measured.

`RiskEnforcer._lazy_init` swallows its own exception, so a failed
`DrawdownMonitor` construction leaves `self._drawdown is None` while the
kill switch beside it is fully wired and working. The unevaluable branch
used to fabricate the two numbers the limits depend on:

    equity = self._drawdown._peak if self._drawdown is not None else 10000.0
    dd = 0.0

Both defaults are the unmeasured-is-healthy direction. Equity is the
denominator of the daily and weekly P&L percentages, so a real 2% loss on a
$1,000 account was reported as 0.02% — an order of magnitude under the 1.6%
kill threshold. And a real 9% drawdown was reported as 0%, hiding it under
the 8% limit.

Every other unevaluable path in that function already returned True
(BLOCKED). These tests pin the remaining one to match.

Each probe gets its own kill-switch state file so no activation can leak
between cases, and so the LIVE halt state is never read or written.
Construction is by attribute assignment: no engine, no broker, no order.
"""

from __future__ import annotations

import json

import pytest

from quant_nanggroe.engine.risk.kill_switch import (
    KillSwitch,
    KillSwitchConfig,
)
from quant_nanggroe.engine_production_bridge import RiskEnforcer


class _StubDrawdown:
    """The read surface `is_kill_switch_triggered` actually uses."""

    def __init__(self, peak: float, dd: float = 0.0):
        self._peak = peak
        self._dd = dd

    def get_status(self) -> dict:
        return {"current_drawdown": self._dd}


@pytest.fixture
def isolated_switch_state(tmp_path, monkeypatch):
    """A fresh INACTIVE state file per probe.

    Isolation matters: `check_auto_activate` PERSISTS on activation, so a
    shared file leaks one case's halt into every later case and makes the
    whole set report blocked=True for the wrong reason.
    """
    state = tmp_path / "ks.json"
    state.write_text(json.dumps({"status": "inactive", "current_level": "none"}))
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(state))
    return state


def _enforcer(drawdown, daily_pnl=0.0, weekly_pnl=0.0) -> RiskEnforcer:
    en = RiskEnforcer.__new__(RiskEnforcer)   # no engine construction
    en._kill_switch = KillSwitch(KillSwitchConfig())
    en._drawdown = drawdown
    en._daily_pnl = daily_pnl
    en._weekly_pnl = weekly_pnl
    return en


# ── The defect: an absent monitor fabricated equity and drawdown ─────────────

# Each row is a REAL breach of the 1.6% daily kill threshold that the
# fabricated 10000.0 denominator reported as far below it.
_BREACHES = [
    (1_000.0, -50.0),     # 5.00% real -> reported as 0.50%
    (1_000.0, -20.0),     # 2.00% real -> reported as 0.20%
    (2_000.0, -40.0),     # 2.00% real -> reported as 0.40%
    (5_000.0, -100.0),    # 2.00% real -> reported as 1.00%
]


@pytest.mark.parametrize("peak,pnl", _BREACHES)
def test_a_real_daily_breach_is_never_lost_to_a_missing_monitor(
    isolated_switch_state, peak, pnl
):
    """With the monitor wired the halt fires; without it, it must ALSO fire."""
    present = _enforcer(_StubDrawdown(peak), daily_pnl=pnl)
    assert present.is_kill_switch_triggered() is True, (
        "precondition: the real breach must halt when the monitor is wired"
    )

    absent = _enforcer(None, daily_pnl=pnl)
    assert absent.is_kill_switch_triggered() is True, (
        f"a {abs(pnl)/peak:.2%} daily loss on a ${peak:,.0f} account was "
        "reported as a small one because equity was fabricated at $10,000"
    )


def test_a_real_drawdown_breach_is_never_lost_to_a_missing_monitor(
    isolated_switch_state,
):
    """A real 9% drawdown past the 8% kill limit must halt either way."""
    present = _enforcer(_StubDrawdown(10_000.0, dd=0.09))
    assert present.is_kill_switch_triggered() is True, (
        "precondition: a 9% drawdown must halt when the monitor is wired"
    )

    absent = _enforcer(None)
    assert absent.is_kill_switch_triggered() is True, (
        "a real 9% drawdown was reported as 0% because the missing monitor "
        "defaulted dd to 0.0, hiding a breach of the 8% limit"
    )


def test_an_absent_monitor_blocks_even_with_no_loss_at_all(isolated_switch_state):
    """The basis is unmeasurable, so the answer is BLOCKED regardless of P&L.

    This is the invariant that was inverted: a fabricated equity cannot be
    combined with "no loss recorded" to produce a clean bill of health.
    """
    assert _enforcer(None).is_kill_switch_triggered() is True


# ── The measured path must be unchanged ──────────────────────────────────────


def test_a_healthy_account_is_not_blocked(isolated_switch_state):
    """The fix refuses the UNMEASURED case only; a measured account trades."""
    en = _enforcer(_StubDrawdown(100_000.0, dd=0.01), daily_pnl=-10.0)
    assert en.is_kill_switch_triggered() is False, (
        "a measured, healthy account was blocked — the fail-closed fix "
        "over-blocked"
    )


def test_the_measured_peak_equity_is_the_denominator(isolated_switch_state):
    """The percentage sent to the switch must come from the real peak.

    Sent as a FRACTION (KILL_SWITCH_DAILY_PNL is a fraction too), so a
    different account size must produce a different, proportional value.
    """
    sent: list[dict] = []

    class _Recording(KillSwitch):
        def __init__(self):
            super().__init__(KillSwitchConfig())

        def check_auto_activate(self, **kw):
            sent.append(kw)

        def can_trade(self):
            return True

    results = {}
    for peak in (2_500.0, 250_000.0):
        en = RiskEnforcer.__new__(RiskEnforcer)
        en._kill_switch = _Recording()
        en._drawdown = _StubDrawdown(peak)
        en._daily_pnl = -500.0
        en._weekly_pnl = 0.0
        results[peak] = en.is_kill_switch_triggered()

    assert len(sent) == 2, f"the switch was consulted {len(sent)} time(s), not 2"
    for peak, kw in zip((2_500.0, 250_000.0), sent):
        assert kw["daily_pnl_pct"] == pytest.approx(-500.0 / peak), (
            f"peak {peak}: sent {kw['daily_pnl_pct']}, expected "
            f"{-500.0 / peak} — equity is not the measured peak"
        )
    # A constant denominator would make these identical.
    assert sent[0]["daily_pnl_pct"] != sent[1]["daily_pnl_pct"], (
        "both account sizes produced the same percentage — a constant "
        "denominator has crept back in"
    )


def test_a_missing_kill_switch_still_blocks(isolated_switch_state):
    """The sibling guard: no switch at all is also BLOCKED, not 'not triggered'."""
    en = RiskEnforcer.__new__(RiskEnforcer)
    en._kill_switch = None
    en._drawdown = _StubDrawdown(10_000.0)
    en._daily_pnl = 0.0
    en._weekly_pnl = 0.0
    assert en.is_kill_switch_triggered() is True


def test_a_non_finite_peak_still_blocks(isolated_switch_state):
    """An unusable (NaN/inf/<=0) equity basis is refused, not treated as zero."""
    for peak in (float("nan"), float("inf"), 0.0, -5.0):
        en = _enforcer(_StubDrawdown(peak))
        assert en.is_kill_switch_triggered() is True, (
            f"peak={peak} was accepted as a P&L denominator"
        )