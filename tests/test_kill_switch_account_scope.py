"""Account-scoped kill switch — the three rules and the isolation property.

A halt on account A must stop A and nothing else. A halt with no account key
(legacy file), an unreadable file, or an unresolved login must stop everything.
Scoping can only ever narrow a halt; it must never be able to widen trading.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from quant_nanggroe.engine.risk.kill_switch import (
    KillSwitch,
    KillSwitchLevel,
    KillSwitchStatus,
)

A = 214157
B = 372044706


@pytest.fixture
def state_file(tmp_path, monkeypatch):
    """Redirect the shared state file into tmp_path for every test."""
    path = tmp_path / "ks_state.json"
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(path))
    return path


def _switch(state_file: Path, account=None, level=None) -> KillSwitch:
    """A switch with the broker-dependent flatten disabled.

    The flatten itself is covered by tests/test_kill_switch_flatten.py; here it
    would reach for a live ExecutionManager that this test does not own.
    """
    ks = KillSwitch(account=account)
    ks.set_flatten_execution_manager_factory(lambda: None)
    if level is not None:
        ks.activate(level, reason="manual")
    return ks


def _state(state_file: Path) -> dict:
    return json.loads(state_file.read_text(encoding="utf-8"))


def _write_flat(state_file: Path, level: str = "level_3") -> None:
    state_file.write_text(
        json.dumps(
            {
                "status": "active",
                "current_level": level,
                "activated_at": datetime.now(timezone.utc).isoformat(),
                "reason": "systemic",
            }
        ),
        encoding="utf-8",
    )


def _write_v2(state_file: Path, accounts: dict[str, str]) -> None:
    """Write a v2 board: global inactive, the named logins active."""
    now = datetime.now(timezone.utc).isoformat()
    state_file.write_text(
        json.dumps(
            {
                "version": 2,
                "global": {
                    "status": "inactive",
                    "current_level": "none",
                    "activated_at": None,
                    "reason": "",
                },
                "accounts": {
                    login: {
                        "status": "active",
                        "current_level": level,
                        "activated_at": now,
                        "reason": "test",
                    }
                    for login, level in accounts.items()
                },
            }
        ),
        encoding="utf-8",
    )


# ── the core isolation property ──────────────────────────────────────────────

def test_a_halt_on_account_a_does_not_block_account_b(state_file):
    """NEGATIVE CONTROL: the halt must actually bite A, or B's pass is vacuous."""
    a = _switch(state_file, account=A, level=KillSwitchLevel.LEVEL_1)
    b = _switch(state_file, account=B)

    assert a.can_trade() is False, "the halt did not apply to the account that raised it"
    assert b.can_trade() is True, "account A's halt leaked onto account B"

    on_disk = _state(state_file)
    assert on_disk["version"] == 2
    assert on_disk["accounts"][str(A)]["status"] == "active"
    assert str(B) not in on_disk["accounts"] or (
        on_disk["accounts"][str(B)]["status"] == "inactive"
    )


def test_a_keyless_file_halts_every_account(state_file):
    """R1 — the live legacy file carries no key and must keep halting all."""
    _write_flat(state_file, "level_3")

    for login in (A, B, None):
        assert _switch(state_file, account=login).can_trade() is False, (
            f"a keyless level_3 halt did not block account={login!r}"
        )


def test_an_unreadable_file_halts_every_account(state_file):
    """R2 — corruption is a global fail-closed, never a free pass."""
    state_file.write_text("{not json", encoding="utf-8")

    for login in (A, B, None):
        assert _switch(state_file, account=login).can_trade() is False, (
            f"an unreadable state file did not halt account={login!r}"
        )


def test_an_unresolved_login_halts_everything(state_file):
    """R3 — no identity to check against means the gate stays closed."""
    _write_v2(state_file, {str(A): "level_1"})

    unresolved = _switch(state_file)  # account=None
    assert unresolved.can_trade() is False, (
        "an unresolved login ignored another account's halt"
    )
    assert unresolved.current_level == KillSwitchLevel.LEVEL_1


# ── escalation, deactivation, sibling preservation ───────────────────────────

def test_one_accounts_activation_does_not_downgrade_a_sibling(state_file):
    b = _switch(state_file, account=B, level=KillSwitchLevel.LEVEL_3)
    a = _switch(state_file, account=A, level=KillSwitchLevel.LEVEL_1)
    assert a.can_trade() is False and b.can_trade() is False

    # A escalating to level_2 must neither be blocked by B's level_3 nor
    # rewrite B's entry.
    assert a.activate(KillSwitchLevel.LEVEL_2, reason="manual") is not None
    on_disk = _state(state_file)
    assert on_disk["accounts"][str(A)]["current_level"] == "level_2"
    assert on_disk["accounts"][str(B)]["current_level"] == "level_3"
    assert b.can_trade() is False


def test_deactivate_clears_only_that_account(state_file):
    a = _switch(state_file, account=A, level=KillSwitchLevel.LEVEL_1)
    b = _switch(state_file, account=B, level=KillSwitchLevel.LEVEL_1)

    event = a.deactivate(force=True)
    assert event is not None
    assert event.account == str(A)

    assert a.can_trade() is True
    assert b.can_trade() is False, "A's deactivation cleared B's halt"

    on_disk = _state(state_file)
    assert on_disk["accounts"][str(A)]["status"] == "inactive"
    assert on_disk["accounts"][str(B)]["status"] == "active"


def test_flush_preserves_sibling_accounts(state_file):
    a = _switch(state_file, account=A, level=KillSwitchLevel.LEVEL_1)
    b = _switch(state_file, account=B, level=KillSwitchLevel.LEVEL_2)

    # Any later write by one account must round-trip the other untouched.
    a.activate(KillSwitchLevel.LEVEL_1, reason="still manual")
    on_disk = _state(state_file)
    assert on_disk["accounts"][str(B)]["current_level"] == "level_2"
    assert on_disk["accounts"][str(B)]["status"] == "active"
    assert b.can_trade() is False


# ── legacy compatibility ─────────────────────────────────────────────────────

def test_a_flat_file_is_migrated_without_losing_the_global_halt(state_file):
    _write_flat(state_file, "level_3")
    a = _switch(state_file, account=A)
    assert a.can_trade() is False

    # A can add its own slice but cannot clear the keyless global halt, which
    # is not A's to clear. The write migrates the file to v2.
    a.activate(KillSwitchLevel.LEVEL_1, reason="manual")
    on_disk = _state(state_file)
    assert on_disk["version"] == 2
    assert on_disk["global"]["status"] == "active"
    assert on_disk["global"]["current_level"] == "level_3"
    assert on_disk["accounts"][str(A)]["status"] == "active"

    # A clears only its own slice; the global halt survives both the write and
    # a fresh process, whether scoped or unresolved.
    assert a.deactivate(force=True) is not None
    on_disk = _state(state_file)
    assert on_disk["global"]["status"] == "active"
    assert on_disk["accounts"][str(A)]["status"] == "inactive"

    assert _switch(state_file, account=B).can_trade() is False
    assert _switch(state_file).can_trade() is False


def test_constants_are_not_touched_by_scoping():
    """Scoping must not have moved a single risk limit."""
    from quant_nanggroe.engine.risk import constants

    assert constants.MAX_DRAWDOWN_PCT == 0.1
    assert constants.KILL_SWITCH_DAILY_PNL == -0.016
    assert constants.KILL_SWITCH_WEEKLY_PNL == -0.024
