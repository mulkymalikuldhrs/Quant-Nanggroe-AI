"""Demotion must act: a demoted strategy cannot be instantiated.

The failure mode these tests pin is a demotion that is recorded but not
enforced — a KILLED, retired, or sentinel-disabled strategy that the factory
still hands out, so the next cycle trades it as if nothing happened.

Two independent enforcement points are exercised:

* the runtime lifecycle manager (KILLED / HIBERNATING / ARCHIVED), which is
  now the ONLY disable store and is loaded even when ``create`` gets no
  manager argument;
* the admission ledger (RETIRED), which refuses every strategy when unreadable.

The old ``__disabled__`` evolved-defaults sentinel is ignored by design: it
was a second store that could disagree with the lifecycle file.

Every test uses a temporary state file; the repo's own
``paper_state/strategy_lifecycle.json`` and ``data/evolved_defaults.json`` are
never read or written.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from quant_nanggroe.engine import strategy_lifecycle as sl
from quant_nanggroe.engine.strategies import registry as reg
from quant_nanggroe.engine.strategies.registry import (
    LifecycleStage,
    StrategyLifecycleRegistry,
    StrategyRegistry,
)
from quant_nanggroe.types.engine import StrategyStatus


@pytest.fixture()
def isolated_state(tmp_path: Path, monkeypatch):
    """Redirect both persistence files into ``tmp_path``."""
    state_dir = tmp_path / "paper_state"
    state_dir.mkdir()
    monkeypatch.setattr(sl, "_STATE_DIR", state_dir)
    monkeypatch.setattr(sl, "_STATE_FILE", state_dir / "strategy_lifecycle.json")
    evolved = tmp_path / "data" / "evolved_defaults.json"
    evolved.parent.mkdir()
    monkeypatch.setattr(reg, "_EVOLVED_DEFAULTS_PATH", evolved)
    return tmp_path


def test_legacy_sentinel_no_longer_disables(isolated_state):
    """The removed sentinel is inert: only lifecycle state gates creation."""
    reg._EVOLVED_DEFAULTS_PATH.write_text(
        json.dumps({"adx": {"__disabled__": True}}), encoding="utf-8")
    assert StrategyRegistry.create("adx") is not None


def test_persisted_kill_is_honored_without_manager_argument(isolated_state):
    manager = sl.StrategyLifecycleManager()
    manager.register_strategy("adx")
    manager.mark_killed("adx", "scorecard: negative edge", attributable=True)
    assert StrategyRegistry.create("adx") is None


def test_killed_strategy_is_not_instantiated(isolated_state):
    manager = sl.StrategyLifecycleManager()
    manager.register_strategy("adx")
    manager._transition("adx", StrategyStatus.KILLED, "scorecard: negative edge")
    assert StrategyRegistry.create("adx", lifecycle=manager) is None


def test_hibernating_strategy_is_not_instantiated(isolated_state):
    manager = sl.StrategyLifecycleManager()
    manager.register_strategy("adx")
    manager._transition("adx", StrategyStatus.HIBERNATING, "drawdown breach")
    assert StrategyRegistry.create("adx", lifecycle=manager) is None


def test_kill_reason_survives_a_restart(isolated_state):
    manager = sl.StrategyLifecycleManager()
    manager.register_strategy("adx")
    manager._transition("adx", StrategyStatus.KILLED, "scorecard: negative edge")

    reloaded = sl.StrategyLifecycleManager()  # reads the persisted file
    assert reloaded.strategies["adx"].state == StrategyStatus.KILLED
    assert reloaded.strategies["adx"].state_history[-1]["reason"] == "scorecard: negative edge"
    assert StrategyRegistry.create("adx", lifecycle=reloaded) is None


def test_retired_ledger_stage_refuses_instantiation(isolated_state, monkeypatch):
    ledger_path = isolated_state / "ledger.json"
    ledger = StrategyLifecycleRegistry(ledger_path)
    ledger.admit("adx", reason="test")
    from quant_nanggroe.engine.strategies.registry import GateEvidence
    ledger.transition("adx", LifecycleStage.RETIRED, reason="terminal test",
                      evidence=GateEvidence(
                          gate="retire", passed=True, reviewed_by="test",
                          source="tests/test_demotion.py", metrics={}))
    monkeypatch.setattr(reg, "strategy_lifecycle_registry", ledger)
    assert StrategyRegistry.create("adx") is None


def test_unreadable_ledger_refuses_every_strategy(isolated_state, monkeypatch):
    broken = isolated_state / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(reg, "strategy_lifecycle_registry", StrategyLifecycleRegistry(broken))
    assert StrategyRegistry.create("adx") is None
