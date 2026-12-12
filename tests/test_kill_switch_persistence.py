"""Kill-switch persistence must survive process restarts.

The switch only reads/writes a shared state file when
``QNA_KILL_SWITCH_STATE_FILE`` is set, and ``configure_kill_switch_file()``
points it at ``<repo>/data/kill_switch_state.json`` at every runtime startup.
These tests pin the persistence contract without touching the live file:

  * the default target is the shared ``data/`` path,
  * an explicit inactive record reads back as "may trade",
  * an activation is written to disk and is visible to a NEW process,
  * a corrupt file fails closed.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from quant_nanggroe.engine.risk import kill_switch as ks_mod
from quant_nanggroe.engine.risk.kill_switch import (
    KillSwitch,
    KillSwitchLevel,
    configure_kill_switch_file,
)


@pytest.fixture(autouse=True)
def _clear_env(monkeypatch):
    monkeypatch.delenv("QNA_KILL_SWITCH_STATE_FILE", raising=False)


def test_configure_points_at_the_shared_data_file(monkeypatch):
    monkeypatch.delenv("QNA_KILL_SWITCH_STATE_FILE", raising=False)
    configure_kill_switch_file()
    try:
        target = Path(os.environ["QNA_KILL_SWITCH_STATE_FILE"])
    finally:
        os.environ.pop("QNA_KILL_SWITCH_STATE_FILE", None)
    assert target.name == "kill_switch_state.json"
    assert target.parent.name == "data", (
        f"default kill-switch state landed outside data/: {target}"
    )


def test_an_explicit_inactive_record_reads_as_tradeable(monkeypatch, tmp_path):
    state = tmp_path / "ks_state.json"
    state.write_text(
        json.dumps(
            {
                "version": 2,
                "global": {
                    "status": "inactive",
                    "current_level": "none",
                    "activated_at": None,
                    "reason": "explicit record",
                },
                "accounts": {},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(state))

    assert KillSwitch().can_trade() is True


def test_an_activation_is_persisted_for_the_next_process(monkeypatch, tmp_path):
    state = tmp_path / "ks_state.json"
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(state))

    first = KillSwitch()
    first.activate(KillSwitchLevel.LEVEL_3, reason="persistence drill")
    assert state.exists(), "activation did not write the shared state file"

    on_disk = json.loads(state.read_text(encoding="utf-8"))
    assert on_disk["global"]["current_level"] == "level_3"

    # A brand-new instance (a new process) must observe the halt from disk.
    second = KillSwitch()
    assert second.current_level.value == "level_3"
    assert second.can_trade() is False


def test_a_corrupt_state_file_fails_closed(monkeypatch, tmp_path):
    state = tmp_path / "ks_state.json"
    state.write_text("{ not valid json", encoding="utf-8")
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(state))

    ks = KillSwitch()
    assert ks.current_level.value in ("level_2", "level_3"), (
        f"an unreadable state file must halt; got {ks.current_level.value}"
    )
    assert ks.can_trade() is False


def test_the_runtime_artefact_is_a_valid_v2_record():
    """The workstation's persisted state, when present, must parse as v2.

    The file is a gitignored runtime artefact, so its absence on a fresh clone
    is not a failure; its presence with a bad shape is.
    """
    path = Path(ks_mod.__file__).resolve().parents[3] / "data" / "kill_switch_state.json"
    if not path.exists():
        pytest.skip("no persisted runtime kill-switch state on this host")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data.get("version") == 2, f"{path} is not a v2 record"
    assert "global" in data and isinstance(data["global"], dict)
