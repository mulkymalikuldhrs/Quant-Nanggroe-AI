"""The kill-switch reset script must not clear anything without confirmation.

RISK-CEIL-001: `scripts/reset_ks.py` used to call `KillSwitch.reset()` with a
hard-coded confirmation and no argument at all. Any process — or a mistyped
shell command — cleared level 1/2 silently. These tests pin the refusal and the
audit row; they do not create a new approval path.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "reset_ks.py"
_spec = importlib.util.spec_from_file_location("reset_ks_under_test", _SCRIPT)
_mod = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(_mod)


class _FakeSwitch:
    def __init__(self):
        self.reset_calls = 0

    def status(self):
        return {"is_active": True, "current_level": "level_1"}

    def reset(self, confirmation: str = ""):
        self.reset_calls += 1
        return {"status": "RESET"}


def _wire(monkeypatch, tmp_path):
    fake = _FakeSwitch()
    monkeypatch.setattr(_mod, "configure_kill_switch_file", lambda: None)
    monkeypatch.setattr(_mod, "KillSwitch", lambda: fake)
    monkeypatch.setattr(_mod, "_AUDIT_PATH", tmp_path / "audit.jsonl")
    return fake


def test_missing_confirmation_refuses_and_clears_nothing(monkeypatch, tmp_path):
    fake = _wire(monkeypatch, tmp_path)

    assert _mod.main(["reset_ks.py"]) == 2
    assert fake.reset_calls == 0

    rows = [json.loads(line) for line in (tmp_path / "audit.jsonl").read_text().splitlines()]
    assert rows[-1]["event"] == "RESET_REFUSED_BAD_CONFIRMATION"


def test_wrong_confirmation_refuses_and_clears_nothing(monkeypatch, tmp_path):
    fake = _wire(monkeypatch, tmp_path)

    assert _mod.main(["reset_ks.py", "yes"]) == 2
    assert fake.reset_calls == 0


def test_exact_confirmation_resets_and_audits(monkeypatch, tmp_path):
    fake = _wire(monkeypatch, tmp_path)

    assert _mod.main(["reset_ks.py", _mod.RESET_CONFIRMATION]) == 0
    assert fake.reset_calls == 1

    rows = [json.loads(line) for line in (tmp_path / "audit.jsonl").read_text().splitlines()]
    assert rows[-1]["event"] == "KILL_SWITCH_RESET_ATTEMPT"
    assert rows[-1]["result"] == {"status": "RESET"}
    assert rows[-1]["operator"]
