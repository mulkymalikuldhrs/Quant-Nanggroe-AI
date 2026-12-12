"""Regression tests for three fail-open risk paths found in review.

Each test here corresponds to a defect that was reproduced by running the
code, not merely suspected:

1. A non-finite or negative limit in ``config/risk_config.json`` disabled the
   daily/weekly kill switch permanently. ``float("nan")`` is truthy, so it
   survived the old parsing, and every ordered comparison against NaN is
   False — the circuit breaker could never fire again while the operator
   believed it was armed.

2. Keys were applied one at a time, so a malformed later key left earlier
   keys committed: a torn limit set where a sane per-trade risk and a 999x
   leverage coexist.

3. ``RiskManager._auto_check_kill_switch`` passed the trigger *name* where
   ``KillSwitch.activate`` expects a level. A string is rewritten to LEVEL_1
   / MANUAL, so a weekly or drawdown breach — the two that must flatten — was
   recorded as a LEVEL_1 daily breach, which auto-expires at the day
   boundary. A book down 9% kept its positions and re-armed the next day.

4. ``TradeRequest.notional_value`` is ``abs(quantity * price)``. A MARKET
   order legitimately has no price, so notional is 0.0 and every size-based
   check divides by an exposure that was never measured. A 100,000-unit
   ticket passed leverage, concentration, sector and per-trade-risk at once.
"""

from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


# ── 1 & 2: risk_config.json limits ─────────────────────────────────────────


def _load_constants_with_config(config: dict, tmp_path: Path):
    """Import the constants module against a synthetic risk_config.json.

    The module reads ``config/risk_config.json`` relative to the package at
    import time and on every ``reload_risk_constants()``. We write the file
    into a scratch tree, chdir there, and force a fresh import so the test
    observes exactly what an operator's malformed config would produce.
    """
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    (cfg_dir / "risk_config.json").write_text(json.dumps(config), encoding="utf-8")

    import importlib


    for name in list(sys.modules):
        if name == "quant_nanggroe.engine.risk.constants":
            del sys.modules[name]

    cwd = os.getcwd()
    try:
        os.chdir(tmp_path)
        return importlib.import_module("quant_nanggroe.engine.risk.constants")
    finally:
        os.chdir(cwd)


def test_nan_daily_loss_limit_cannot_disable_the_kill_switch(tmp_path):
    """A NaN limit must be rejected, leaving the constitutional default.

    Before the fix KILL_SWITCH_DAILY_PNL became NaN and
    ``daily_loss_pct >= abs(nan)`` was False for every input, so the daily
    kill switch could never fire.
    """
    nan = float("nan")
    constants = _load_constants_with_config(
        {"maxDailyLoss": nan, "maxWeeklyLoss": nan}, tmp_path
    )

    assert math.isfinite(constants.MAX_DAILY_LOSS)
    assert math.isfinite(constants.KILL_SWITCH_DAILY_PNL)
    assert math.isfinite(constants.KILL_SWITCH_WEEKLY_PNL)

    # The decisive assertion: a real, large loss MUST trip the switch.
    # The guard works in ABSOLUTE loss fractions: manager.py computes
    # `daily_loss_pct = abs(min(0, pnl)) / peak_equity` and then tests
    # `daily_loss_pct >= abs(KILL_SWITCH_DAILY_PNL)`, so a 5% loss is +0.05.
    real_loss = 0.05
    assert real_loss >= abs(constants.KILL_SWITCH_DAILY_PNL), (
        "a 5% loss must breach the daily kill switch; an unmeasurable limit "
        "made this False forever"
    )


def test_negative_loss_limit_is_rejected(tmp_path):
    """A negative limit inverts the comparison and silently disarms the switch."""
    constants = _load_constants_with_config({"maxDailyLoss": -50}, tmp_path)

    assert constants.MAX_DAILY_LOSS >= 0
    # The constitutional default is a 2% daily loss, and the kill switch
    # fires at 80% of that (1.6%). A 1% loss is inside the early-warning
    # buffer by design, so assert against the threshold that must bind: a
    # loss beyond the default limit must still trip it.
    assert 0.05 >= abs(constants.KILL_SWITCH_DAILY_PNL), (
        "a 5% loss must still trip the switch after a negative config value"
    )


def test_non_numeric_limit_is_rejected(tmp_path):
    constants = _load_constants_with_config({"maxLeverage": "not-a-number"}, tmp_path)

    assert math.isfinite(constants.MAX_LEVERAGE)
    assert constants.MAX_LEVERAGE > 0


def test_malformed_later_key_does_not_torn_commit_earlier_keys(tmp_path):
    """Validation happens before any commit.

    Before the fix, a good ``maxDailyLoss`` was written to the module global
    and *then* a bad ``maxLeverage`` raised, leaving the good value applied
    and the bad one silently skipped — a limit set that never existed as a
    coherent whole.
    """
    constants = _load_constants_with_config(
        {"maxDailyLoss": 0.05, "maxLeverage": float("nan")}, tmp_path
    )

    # The invariant: within one load, every limit is either its config value
    # or the constitutional default — never a half-applied mix. Before the
    # fix, maxDailyLoss=0.05 was written to the module global and then
    # maxLeverage=NaN raised, leaving a limit set that never existed as a
    # coherent whole.
    assert constants.MAX_LEVERAGE == 3.0, "a NaN leverage must never be applied"
    assert constants.MAX_DAILY_LOSS == pytest.approx(0.02), (
        "a rejected key must abort the entire load, leaving the constitutional "
        "default rather than a torn half-applied limit set"
    )


def test_valid_config_is_still_applied(tmp_path):
    """The reload must not have been turned into a silent no-op.

    A guard that rejects everything looks identical to a correct guard from
    the outside. This proves valid operator input still takes effect.
    """
    constants = _load_constants_with_config(
        {"maxDailyLoss": 0.05, "maxDailyTrades": 3}, tmp_path
    )

    assert constants.MAX_DAILY_LOSS == pytest.approx(0.05)
    assert constants.MAX_DAILY_TRADES == 3
    # 80% early-warning buffer, re-derived from the live limit.
    assert constants.KILL_SWITCH_DAILY_PNL == pytest.approx(-0.04)


# ── 3: kill-switch level, not trigger name ─────────────────────────────────


def test_drawdown_breach_activates_level_3_not_level_1(tmp_path, monkeypatch):
    """A drawdown breach must not be recorded as an auto-expiring LEVEL_1.

    LEVEL_1 blocks new entries but keeps positions, and it auto-expires at
    the day boundary. Recording a systemic drawdown breach that way loses the
    violation the moment the clock rolls over.
    """
    from quant_nanggroe.engine.risk.kill_switch import KillSwitchLevel
    from quant_nanggroe.engine.risk.manager import RiskManager

    monkeypatch.setenv(
        "QNA_KILL_SWITCH_STATE_FILE", str(tmp_path / "ks_drawdown.json")
    )
    manager = RiskManager()

    # Drive the monitor through its public path. The FIRST update re-baselines
    # the peak to real equity (drawdown.py `_needs_rebaseline`), so a single
    # call cannot produce a drawdown; establish the peak, then drop below it.
    manager.drawdown_monitor.update(100_000.0)
    manager.drawdown_monitor.update(88_000.0)
    assert manager.drawdown_monitor.is_breached, "precondition: drawdown breached"

    manager._auto_check_kill_switch()

    events = manager.kill_switch._events
    assert events, "a breached drawdown must record an activation"
    assert events[-1].level == KillSwitchLevel.LEVEL_3
    assert events[-1].auto_activated is True


def test_weekly_breach_activates_level_2_not_level_1(tmp_path, monkeypatch):
    from quant_nanggroe.engine.risk.kill_switch import KillSwitchLevel
    from quant_nanggroe.engine.risk.manager import RiskManager

    monkeypatch.setenv(
        "QNA_KILL_SWITCH_STATE_FILE", str(tmp_path / "ks_weekly.json")
    )
    manager = RiskManager()
    manager.state.peak_equity = 100_000.0
    manager.state.weekly_pnl = -30_000.0  # 30%, far past the 2.4% threshold

    manager._auto_check_kill_switch()

    events = manager.kill_switch._events
    assert events, "a weekly breach must record an activation"
    assert events[-1].level == KillSwitchLevel.LEVEL_2
    assert events[-1].auto_activated is True


def test_daily_breach_records_its_own_trigger_not_manual(tmp_path, monkeypatch):
    from quant_nanggroe.engine.risk.kill_switch import (
        KillSwitchLevel,
        KillSwitchTrigger,
    )
    from quant_nanggroe.engine.risk.manager import RiskManager

    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(tmp_path / "ks_daily.json"))
    manager = RiskManager()
    manager.state.peak_equity = 100_000.0
    manager.state.daily_pnl = -5_000.0

    manager._auto_check_kill_switch()

    event = manager.kill_switch._events[-1]
    assert event.level == KillSwitchLevel.LEVEL_1
    assert event.trigger == KillSwitchTrigger.DAILY_LOSS_EXCEEDED
    assert event.trigger != KillSwitchTrigger.MANUAL, (
        "a string passed as `level` was rewritten to MANUAL, erasing the "
        "distinction between an automatic breach and a human override"
    )


# ── 4: unmeasurable notional must not read as zero risk ────────────────────


def test_unpriced_order_is_refused_not_approved_as_zero_risk():
    """An absent price is UNKNOWN exposure, not zero exposure.

    The live paths build MARKET orders with no price. Every size-based check
    divides notional by equity, so a zero price silently zeroes the exposure
    and a 100,000-unit ticket passes all of them.
    """
    from quant_nanggroe.engine.risk.checks import (
        ConstitutionalRiskGuard,
        PortfolioSnapshot,
        RiskLevel,
        TradeAction,
        TradeRequest,
    )

    guard = ConstitutionalRiskGuard()
    portfolio = PortfolioSnapshot(total_equity=100_000.0)

    unpriced = TradeRequest(
        symbol="EURUSD", action=TradeAction.BUY, quantity=100_000, price=0.0
    )
    assert unpriced.notional_value == 0.0
    assert unpriced.has_measurable_notional is False

    result = guard.check_trade(unpriced, portfolio)
    assert result.approved is False
    assert result.risk_level == RiskLevel.BREACH
    assert any("UNMEASURED" in r for r in result.reasons), (
        "the refusal must say WHY it refused — an operator needs to know the "
        "order was refused for missing price, not for being too large"
    )


def test_priced_order_is_still_approved(tmp_path, monkeypatch):
    """The fail-closed guard must not veto ordinary priced orders."""
    from quant_nanggroe.engine.risk.checks import (
        ConstitutionalRiskGuard,
        PortfolioSnapshot,
        TradeAction,
        TradeRequest,
    )

    guard = ConstitutionalRiskGuard()
    portfolio = PortfolioSnapshot(total_equity=100_000.0)

    # 1,000 LOTS of EURUSD is $110,000,000 of notional — the old
    # `quantity * price` arithmetic called that 1,100. Use a genuinely
    # ordinary sized position: 0.05 lots on a $100k account is $5,500 of
    # notional at a 1% stop, i.e. 0.055% risk against a 0.5% cap.
    priced = TradeRequest(
        symbol="EURUSD",
        action=TradeAction.BUY,
        quantity=0.05,
        price=1.10,
        stop_loss_pct=1.0,
    )
    assert priced.has_measurable_notional is True
    assert priced.notional_value == pytest.approx(0.05 * 100_000 * 1.10), (
        "notional must be lots x contract size x price; treating a lot as a "
        "unit understates FX exposure by 100,000x"
    )

    result = guard.check_trade(priced, portfolio)
    assert result.approved is True, f"unexpected veto: {result.reasons}"


# ── 5: a lot is not a unit ─────────────────────────────────────────────────


def test_notional_multiplies_by_contract_size():
    """FX notional is lots x 100,000 x price — not lots x price.

    `abs(quantity * price)` treats a lot as a single unit, so 0.5 lots of
    EURUSD at 1.10 reported notional 0.55 against a real $55,000. Every
    size-based limit (position size, leverage, sector, per-trade risk)
    divides notional by equity, so all of them were passing FX positions by
    a factor of 100,000. The guard and the live sizer disagreed on units:
    `autonomous.py` sizes with an explicit 100,000 contract size, and
    `tools.py:325` does the same.
    """
    from quant_nanggroe.engine.risk.checks import TradeAction, TradeRequest

    request = TradeRequest(
        symbol="EURUSD",
        action=TradeAction.BUY,
        quantity=0.5,
        price=1.10,
        stop_loss_pct=1.0,
    )
    assert request.notional_value == pytest.approx(55_000.0)
    assert request.notional_value == pytest.approx(0.5 * 100_000 * 1.10)


def test_oversized_fx_position_is_vetoed_not_approved():
    """A position far beyond the leverage cap must be refused.

    This is the check that could not fire before: 5 lots of EURUSD is
    $550,000 of notional on a $100k account (5.5x), and the old arithmetic
    saw 5.5 and approved it.
    """
    from quant_nanggroe.engine.risk.checks import (
        ConstitutionalRiskGuard,
        PortfolioSnapshot,
        RiskLevel,
        TradeAction,
        TradeRequest,
    )

    guard = ConstitutionalRiskGuard()
    portfolio = PortfolioSnapshot(total_equity=100_000.0)

    oversized = TradeRequest(
        symbol="EURUSD",
        action=TradeAction.BUY,
        quantity=5.0,
        price=1.10,
        stop_loss_pct=0.1,
    )
    result = guard.check_trade(oversized, portfolio)
    assert result.approved is False, (
        "5.5x equity exposure must be refused; before the contract-size fix "
        "this reported 5.5% and was approved"
    )
    assert result.risk_level == RiskLevel.BREACH


def test_a_trade_sized_exactly_at_the_limit_is_not_vetoed_by_float_error():
    """Sizing to the constitutional maximum must actually be allowed.

    Multiplying three ratios made an exact 0.5% position compute to
    0.5000000000000004%, which a bare `>` comparison rejected — the system
    refused the precise size its own sizer targets.
    """
    from quant_nanggroe.engine.risk.checks import (
        ConstitutionalRiskGuard,
        PortfolioSnapshot,
        TradeAction,
        TradeRequest,
    )

    guard = ConstitutionalRiskGuard()
    portfolio = PortfolioSnapshot(total_equity=100_000.0)

    # 0.5 lots at 1.10 = $55,000 notional; a 0.909...% stop gives exactly 0.5%.
    at_limit = TradeRequest(
        symbol="EURUSD",
        action=TradeAction.BUY,
        quantity=0.5,
        price=1.10,
        stop_loss_pct=0.5 / 55.0,
    )
    result = guard.check_trade(at_limit, portfolio)
    per_trade = [
        r for r in result.reasons if "Per-trade risk" in r
    ]
    assert not per_trade, (
        f"a position sized exactly at the constitutional limit was rejected: "
        f"{per_trade}"
    )


def test_risk_level_grades_on_stop_risk_not_gross_notional():
    """Leverage must not make a well-stopped position look dangerous.

    Grading on notional exposure labelled every correctly-sized FX trade
    EXTREME, because 3x leverage dominates the notional figure while the
    actual loss at the stop stays small. Risk level is an operator-facing
    signal; a signal that is always red is not a signal.
    """
    from quant_nanggroe.engine.risk.checks import (
        ConstitutionalRiskGuard,
        PortfolioSnapshot,
        RiskLevel,
        TradeAction,
        TradeRequest,
    )

    guard = ConstitutionalRiskGuard()
    portfolio = PortfolioSnapshot(total_equity=100_000.0)

    # 0.2 lots = $22,000 notional (22% of equity), inside both the 30%
    # sector cap and the 3x leverage cap. A 1% stop puts 0.22% at risk.
    tight_stop = TradeRequest(
        symbol="EURUSD",
        action=TradeAction.BUY,
        quantity=0.2,
        price=1.10,
        stop_loss_pct=1.0,
    )
    result = guard.check_trade(tight_stop, portfolio)
    assert result.approved is True, f"unexpected veto: {result.reasons}"
    assert result.risk_level == RiskLevel.SAFE, (
        "0.25% risk at the stop is within the 0.5% per-trade limit and must "
        "not grade as ELEVATED/HIGH/EXTREME purely because the position is "
        "leveraged"
    )
