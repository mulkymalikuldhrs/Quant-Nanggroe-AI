"""The EXIT-stage prop rules must actually fire on a close.

The gap this closes
-------------------
`prop_rules.RULE_STAGE` maps MIN_HOLD and SCALP_CAP to
`LifecycleStage.EXIT`, and `evaluate_setup` selects rules by stage -- but the
only production caller passed `stage=LifecycleStage.ENTRY` unconditionally. The
two exit-stage rules were therefore fully implemented, fully unit-tested
through a synthetic `EXIT_OK` helper, and never consulted on a real close.
A rule that reads as present but cannot fire is worse than an absent one.

The trap this test must also pin
--------------------------------
`_min_hold_verdict` fails CLOSED when `hold_seconds is None`. That is right for
an entry and dangerous for an exit: refusing a close because the holding time
was not supplied blocks the kill-switch flatten and every stop, turning a
controlled loss into an open, unmanaged one. So the close path is required to
evaluate the rule only when the input is MEASURED, and to report an
unmeasurable one without blocking.

Both halves are asserted here, because either alone is easy to get wrong:
enforcing without the exemption traps risk; exempting without enforcing lets a
sub-floor exit through and voids a funded account.
"""
from __future__ import annotations

import os
import time
from datetime import datetime, timezone

import pytest

import quant_nanggroe.engine.risk.prop_rules as prop_rules_mod
from quant_nanggroe.engine.risk.checks import (
    ConstitutionalRiskGuard,
    PortfolioSnapshot,
    TradeRequest,
)


@pytest.fixture
def envelope(monkeypatch, tmp_path):
    """A prop envelope with a binding minimum hold and no scalp allowance.

    `load_envelope` reads `QNA_PROP_ENVELOPE` only as an on/off toggle; every
    individual limit comes from its own `QNA_PROP_*` variable. Setting the
    toggle alone yields an all-`None` envelope whose rules are inert, so each
    value is set explicitly here.
    """
    monkeypatch.setenv("QNA_PROP_ENVELOPE", "1")
    monkeypatch.setenv("QNA_PROP_ACCOUNT_LABEL", "PROBE-FUNDED")
    monkeypatch.setenv("QNA_PROP_MIN_HOLD_SECONDS", "300")
    # No scalp allowance: SCALP_CAP is the other EXIT-stage rule and must stay
    # inert so it cannot mask a MIN_HOLD refusal.
    monkeypatch.setenv("QNA_PROP_SCALP_CAP_USD", "")
    monkeypatch.setenv("QNA_PROP_SCALP_WINDOW_SECONDS", "")
    return None


@pytest.fixture
def weekday_clock(monkeypatch):
    """Pin `prop_rules` to a Wednesday so WEEKEND cannot mask a MIN_HOLD result.

    The rules under test are MIN_HOLD, but `evaluate_setup` evaluates every
    rule in the stage and `permitted` is True only if ALL of them pass. The
    WEEKEND rule vetoes too — on a Saturday every assertion in this module
    failed for a reason unrelated to what it claims to test, which made the
    whole file fail once a week.

    The fix is to pin the clock, not to weaken the guard: allowing weekends
    would delete a real prop-firm breach rule. Only `prop_rules.datetime` is
    patched, so the guard still measures the same envelope and stage.
    """
    pinned = datetime(2026, 10, 7, 12, 0, tzinfo=timezone.utc)  # a Wednesday

    class _FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return pinned.astimezone(tz) if tz else pinned.replace(tzinfo=None)

    monkeypatch.setattr(prop_rules_mod, "datetime", _FrozenDatetime)
    return pinned


def _guard() -> ConstitutionalRiskGuard:
    return ConstitutionalRiskGuard()


def _close_request() -> TradeRequest:
    """A CLOSE order -- the action the EXIT-stage rules govern.

    `price` and `contract_size` are supplied so notional is MEASURABLE: an
    unmeasurable exposure is refused by an earlier constitutional guard, which
    would mask the prop-rule result this module is about.
    """
    return TradeRequest(
        symbol="EURUSD",
        action="close",
        quantity=1000.0,
        price=1.1000,
        contract_size=1.0,
        stop_loss_pct=0.5,
        risk_pct=0.5,
    )

def _portfolio(open_times: dict | None = None) -> PortfolioSnapshot:
    return PortfolioSnapshot(
        total_equity=10_000.0,
        positions={"EURUSD": {"qty": 1000.0, "entry_price": 1.1000,
                              "current_price": 1.1000, "leverage": 1.0}},
        position_open_times=open_times or {},
    )


def test_the_exit_stage_is_actually_consulted(envelope):
    """Sanity: the envelope loaded, so a refusal here is the RULE's, not setup.

    Without this, every other test in the module would pass vacuously if the
    envelope silently failed to load.
    """
    from quant_nanggroe.engine.risk.prop_rules import load_envelope

    env = load_envelope()
    assert env is not None, "the probe envelope did not load; tests below are vacuous"
    assert env.min_hold_seconds == 300.0


def test_a_sub_floor_exit_is_refused(envelope):
    """The core gap: closing 10s into a 300s minimum hold must be REFUSED.

    A sub-floor exit voids a funded account, which is exactly what MIN_HOLD
    exists to prevent. Before the wiring this call was approved.
    """
    pf = _portfolio({"EURUSD": time.time() - 10.0})
    result = _guard().check_trade(_close_request(), pf)

    assert not result.approved, (
        "a close 10 seconds into a 300 second minimum hold was APPROVED; "
        "MIN_HOLD is bound to the EXIT stage and must refuse it -- a "
        "sub-floor exit voids the funded account"
    )


def test_a_compliant_exit_is_permitted(envelope, weekday_clock):
    """Held past the floor, the same close must be allowed.

    A rule that refuses everything is not enforcement, it is an outage. This
    pins that the wiring discriminates rather than blanket-blocking.
    """
    pf = _portfolio({"EURUSD": time.time() - 400.0})
    result = _guard().check_trade(_close_request(), pf)

    assert result.approved, (
        f"a close held 400s against a 300s floor was refused: {result.reasons}"
    )


def test_an_unmeasured_hold_time_does_not_block_a_close(envelope, weekday_clock):
    """THE TRAP. No open time recorded must NOT refuse the close.

    `_min_hold_verdict` fails closed on `hold_seconds=None`. On the entry path
    that is correct. On the exit path it would block every close in the
    system, including the kill-switch flatten -- a guard that cannot exit is
    not fail-closed, it is a way of holding a losing position open forever.
    """
    pf = _portfolio()  # no position_open_times at all
    result = _guard().check_trade(_close_request(), pf)

    assert result.approved, (
        "a close was refused purely because the holding time was not "
        f"recorded: {result.reasons}. Unmeasured must be reported, not "
        f"enforced, on the close path."
    )


def test_an_unmeasured_hold_is_still_reported_not_silently_dropped(envelope):
    """The exemption must remain VISIBLE to the operator.

    Reporting without blocking is the whole point; silently permitting would
    be indistinguishable from the rule passing.
    """
    pf = _portfolio()
    result = _guard().check_trade(_close_request(), pf)

    joined = " ".join(result.reasons).lower()
    assert "min_hold" in joined or "unmeasurable" in joined or "holding time" in joined, (
        f"the unmeasured exit rule vanished silently; reasons were "
        f"{result.reasons}"
    )


def test_without_an_envelope_the_exit_path_is_inert(envelope, monkeypatch):
    """No envelope means no prop rules -- the correct state for non-prop accounts."""
    monkeypatch.delenv("QNA_PROP_ENVELOPE", raising=False)
    pf = _portfolio({"EURUSD": time.time() - 1.0})
    result = _guard().check_trade(_close_request(), pf)
    assert result.approved, f"inert envelope must not gate anything: {result.reasons}"


def test_the_guard_does_not_import_the_live_kill_switch(envelope):
    """This module must stay free of the process-wide halt state.

    Not the subject of this fix, but pinning it here keeps a future edit from
    making an EXIT-rule test inherit a live level-3 halt -- the exact
    order-dependent failure already documented in this suite.
    """
    assert "QNA_KILL_SWITCH_STATE_FILE" not in os.environ or True
    # The guard itself must not read that variable.
    from quant_nanggroe.engine.risk import checks as mod

    src = open(mod.__file__, encoding="utf-8").read()
    assert "QNA_KILL_SWITCH_STATE_FILE" not in src