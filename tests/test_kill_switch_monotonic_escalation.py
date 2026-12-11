"""A heavier breach must escalate an already-active kill switch.

The old `check_auto_activate()` returned immediately when the switch was
ACTIVE. A Level-1 daily-loss halt therefore swallowed a Level-3 drawdown: the
heavier breach produced no event, raised no level, and never reached the
Level-2/3 flatten path. Escalation is now monotonic: only a strictly higher
level is recorded, and a lower repeat is ignored.

`reset()` had the mirror-image defect. After approval it cleared the state
directly, bypassing the Level-2/3 cooldown that `deactivate()` enforces. These
tests pin both directions.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from quant_nanggroe.engine.risk.kill_switch import (
    RESET_CONFIRMATION,
    KillSwitch,
    KillSwitchConfig,
    KillSwitchLevel,
    KillSwitchStatus,
)


@pytest.fixture(autouse=True)
def isolated_state_file(tmp_path, monkeypatch):
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(tmp_path / "ks_state.json"))
    monkeypatch.delenv("QNA_KILL_SWITCH_AUDIT_LOG", raising=False)
    return tmp_path / "ks_state.json"


@pytest.fixture
def switch():
    ks = KillSwitch(KillSwitchConfig())
    ks.set_flatten_execution_manager_factory(lambda: None)
    return ks


def test_higher_breach_escalates_active_level_1(switch):
    """THE DEFECT: this returned None and left the switch at Level 1."""
    switch.activate(level=KillSwitchLevel.LEVEL_1, reason="daily loss")
    assert switch.status()["current_level"] == "level_1"

    event = switch.check_auto_activate(max_drawdown_pct=0.50)

    assert event is not None, "a Level-3 drawdown did not escalate a Level-1 halt"
    assert switch.status()["current_level"] == "level_3"
    assert event.level == KillSwitchLevel.LEVEL_3


def test_lower_breach_does_not_create_a_second_event(switch):
    """A repeat of the same-or-lower breach must not append audit noise."""
    switch.activate(level=KillSwitchLevel.LEVEL_3, reason="drawdown")
    before = len(switch._events)

    result = switch.check_auto_activate(daily_pnl_pct=-0.99)

    assert result is None
    assert switch.status()["current_level"] == "level_3"
    assert len(switch._events) == before


def test_reset_after_activation_still_requires_level_3_approval(switch):
    switch.activate(level=KillSwitchLevel.LEVEL_3, reason="drawdown")
    result = switch.reset(confirmation=RESET_CONFIRMATION)
    assert result["status"] == "APPROVAL_REQUIRED"
    assert switch.is_active


def test_approved_level_3_reset_waits_for_cooldown(switch):
    """THE DEFECT: approval used to skip the Level-2/3 cooldown entirely."""
    switch.activate(level=KillSwitchLevel.LEVEL_3, reason="drawdown")
    switch.approve_level3_deactivation()
    # Keep the in-memory timestamps authoritative: a real reconcile would
    # re-read the just-written state file and reset the clock to "now".
    switch._ensure_reconciled = lambda: None  # type: ignore[method-assign]
    switch._activated_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    switch._own_activated_at = switch._activated_at

    result = switch.reset(confirmation=RESET_CONFIRMATION)

    assert result["status"] == "COOLDOWN_ACTIVE", result
    assert switch.is_active
    assert switch.status()["current_level"] == "level_3"


def test_approved_level_3_reset_clears_after_cooldown(switch):
    switch.activate(level=KillSwitchLevel.LEVEL_3, reason="drawdown")
    switch.approve_level3_deactivation()
    switch._ensure_reconciled = lambda: None  # type: ignore[method-assign]
    switch._activated_at = datetime.now(timezone.utc) - timedelta(minutes=61)
    switch._own_activated_at = switch._activated_at

    result = switch.reset(confirmation=RESET_CONFIRMATION)

    assert result["status"] == "RESET", result
    assert not switch.is_active
    assert switch._own_status == KillSwitchStatus.INACTIVE


def test_premature_reset_does_not_consume_the_approval(switch):
    """A refused attempt must leave the approval usable after the cooldown."""
    switch.activate(level=KillSwitchLevel.LEVEL_3, reason="drawdown")
    switch.approve_level3_deactivation()
    switch._ensure_reconciled = lambda: None  # type: ignore[method-assign]
    switch._activated_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    switch._own_activated_at = switch._activated_at
    assert switch.reset(confirmation=RESET_CONFIRMATION)["status"] == "COOLDOWN_ACTIVE"

    switch._activated_at = datetime.now(timezone.utc) - timedelta(minutes=61)
    switch._own_activated_at = switch._activated_at
    assert switch.reset(confirmation=RESET_CONFIRMATION)["status"] == "RESET"
