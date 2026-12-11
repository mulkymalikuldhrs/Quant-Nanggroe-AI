"""A confirmation string is a misclick guard, not an approval.

CANONICAL.md 4 states that deactivating a level_3 halt "is not an automated
action", enforced by `level_3_requires_approval` (kill_switch.py:193).

`deactivate()` honoured that. `reset()` did not: it cleared `_current_level`
to NONE for ANY level given the confirmation string alone, with no approval
check and no cooldown. And it was reachable -- `POST /api/agents/kill-switch/
reset` called it directly.

That made the approval gate a comment. The documented control existed; the
second path around it did too. Worse, the confirmation string ships as a
literal in the dashboard client (`api-client.ts:223`), so "providing the
confirmation" is one click on a toggle whose else-branch resumes trading after
a full shutdown.

These tests cover the property, not the implementation: whatever else changes,
`reset()` must not clear a level_3 halt on a confirmation string alone.
"""
import json

import pytest

from quant_nanggroe.engine.risk.kill_switch import (
    RESET_CONFIRMATION,
    KillSwitch,
    KillSwitchLevel,
    KillSwitchStatus,
)


def _sw(tmp_path, monkeypatch, level=KillSwitchLevel.LEVEL_3, approval=False):
    """A kill switch whose state file is redirected into tmp_path.

    `KillSwitch._ks_file` resolves from `QNA_KILL_SWITCH_STATE_FILE`, which is
    how every other test in this suite isolates the state file. The repo's real
    `data/kill_switch_state.json` holds a LIVE level_3 halt and is never a test
    fixture -- redirecting the path is the only correct isolation, because
    editing the live file would clear a real halt.
    """
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(tmp_path / "ks_state.json"))
    ks = KillSwitch()
    ks._level3_approved = approval
    ks._current_level = level
    ks._status = KillSwitchStatus.ACTIVE
    return ks


# ── the defect ───────────────────────────────────────────────────────────────


def test_a_confirmation_string_cannot_clear_level_3(tmp_path, monkeypatch):
    """THE DEFECT. This returned INACTIVE and resumed trading."""
    ks = _sw(tmp_path, monkeypatch)
    result = ks.reset(confirmation=RESET_CONFIRMATION)

    assert result.get("status") == "APPROVAL_REQUIRED", (
        f"level_3 was reset on a confirmation string alone: {result}"
    )
    assert ks.is_active, "the halt was cleared without approval"
    assert ks._current_level == KillSwitchLevel.LEVEL_3


def test_the_refusal_states_why(tmp_path, monkeypatch):
    """A refusal that does not say what is required cannot be acted on."""
    result = _sw(tmp_path, monkeypatch).reset(confirmation=RESET_CONFIRMATION)
    assert "reason" in result and "approve_level3_deactivation" in result["reason"]


def test_an_unapproved_reset_leaves_no_resumed_state_on_disk(tmp_path, monkeypatch):
    """A refused reset must not leave a "resumed" state for a reader to find.

    The state file is what other processes read. A refusal that wrote NONE
    would be worse than one that wrote nothing: the next process would read
    "trading resumed" and believe it.
    """
    ks = _sw(tmp_path, monkeypatch)
    ks.reset(confirmation=RESET_CONFIRMATION)

    state_path = tmp_path / "ks_state.json"
    if not state_path.exists():
        # Nothing was written at all -- also safe, and the assertion below is
        # then vacuous, so assert the live state instead.
        assert ks._current_level == KillSwitchLevel.LEVEL_3
        return

    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert state.get("current_level") == "level_3"
    assert state.get("status") == "active"


# ── the controls that must still work ────────────────────────────────────────


def test_the_wrong_confirmation_is_still_refused(tmp_path, monkeypatch):
    result = _sw(tmp_path, monkeypatch, level=KillSwitchLevel.LEVEL_1).reset(confirmation="nope")
    assert result.get("status") == "STILL_ACTIVE"
    assert _sw(tmp_path, monkeypatch, level=KillSwitchLevel.LEVEL_1).is_active


def test_a_nothing_to_reset_reports_nothing_to_do(tmp_path, monkeypatch):
    ks = _sw(tmp_path, monkeypatch)
    ks._status = KillSwitchStatus.INACTIVE
    assert ks.reset(confirmation=RESET_CONFIRMATION).get("status") == "NOT_ACTIVE"


def test_level_1_still_resets_on_confirmation(tmp_path, monkeypatch):
    """The gate is aimed at level_3. Refusing everything is not a protection.

    Level_1 is scoped to the trading day and may auto-expire
    (CANONICAL.md 4), so an operator must still be able to clear it.
    """
    ks = _sw(tmp_path, monkeypatch, level=KillSwitchLevel.LEVEL_1)
    result = ks.reset(confirmation=RESET_CONFIRMATION)

    assert result.get("status") != "APPROVAL_REQUIRED", (
        "level_1 must not be gated behind the level_3 approval"
    )
    assert not ks.is_active, "level_1 should still clear on confirmation"


def test_an_explicitly_approved_level_3_can_be_reset(tmp_path, monkeypatch):
    """With approval granted, the escape hatch is real -- not decorative."""
    ks = _sw(tmp_path, monkeypatch, approval=True)
    ks._level3_approved = True
    result = ks.reset(confirmation=RESET_CONFIRMATION)

    assert result.get("status") != "APPROVAL_REQUIRED", (
        f"an explicitly approved level_3 reset was still refused: {result}"
    )


def test_reset_cannot_be_used_to_sneak_past_the_approval_gate(tmp_path, monkeypatch):
    """Two failed resets must not have consumed the approval.

    An approval is one-shot (`deactivate` resets `_level3_approved` after
    use). If `reset()` cleared it on a refusal, a second call would behave
    differently from the first, which is a subtle way to make a gate weaker
    over time.
    """
    ks = _sw(tmp_path, monkeypatch, approval=True)
    ks._level3_approved = False

    first = ks.reset(confirmation=RESET_CONFIRMATION)
    second = ks.reset(confirmation=RESET_CONFIRMATION)

    assert first.get("status") == second.get("status") == "APPROVAL_REQUIRED"
    assert ks.is_active