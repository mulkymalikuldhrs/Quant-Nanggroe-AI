"""StrategyDisabler is a thin adapter over StrategyLifecycleManager.

The disabler used to write a ``__disabled__`` key into evolved defaults while
the lifecycle file still said ACTIVE. Two stores, two answers. These tests pin
the single-store contract: disable is a KILLED transition, enable is an ACTIVE
transition, ARCHIVED still absorbs, and an unrecorded strategy is refused
rather than silently created.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from quant_nanggroe.engine import strategy_lifecycle as sl
from quant_nanggroe.engine.evolution.strategy_disabler import StrategyDisabler
from quant_nanggroe.engine.strategies.registry import StrategyRegistry
from quant_nanggroe.types.engine import StrategyStatus


@pytest.fixture()
def manager(tmp_path: Path, monkeypatch):
    state_dir = tmp_path / "paper_state"
    state_dir.mkdir()
    monkeypatch.setattr(sl, "_STATE_DIR", state_dir)
    monkeypatch.setattr(sl, "_STATE_FILE", state_dir / "strategy_lifecycle.json")
    return sl.StrategyLifecycleManager()


def test_disable_refuses_unknown_strategy_without_lifecycle_record(manager):
    disabler = StrategyDisabler(lifecycle=manager)
    assert disabler.disable("never_registered") is False
    assert "never_registered" not in manager.strategies
    assert not sl._STATE_FILE.exists()


def test_disable_kills_through_lifecycle_and_blocks_instantiation(manager):
    manager.register_strategy("adx")
    disabler = StrategyDisabler(lifecycle=manager)

    assert disabler.disable("adx", "scorecard: negative edge") is True
    assert manager.strategies["adx"].state == StrategyStatus.KILLED
    assert manager.strategies["adx"].state_history[-1]["reason"] == "scorecard: negative edge"
    assert disabler.is_disabled("adx") is True
    assert StrategyRegistry.create("adx", lifecycle=manager) is None
    # The state survived to disk; a fresh registry call without a manager
    # still refuses.
    assert StrategyRegistry.create("adx") is None


def test_enable_reactivates_through_lifecycle(manager):
    manager.register_strategy("adx")
    disabler = StrategyDisabler(lifecycle=manager)
    disabler.disable("adx", "temporary")

    assert disabler.enable("adx") is True
    assert manager.strategies["adx"].state == StrategyStatus.ACTIVE
    assert disabler.is_disabled("adx") is False
    assert StrategyRegistry.create("adx", lifecycle=manager) is not None


def test_enable_refuses_unknown_strategy(manager):
    disabler = StrategyDisabler(lifecycle=manager)
    assert disabler.enable("never_registered") is False
    assert "never_registered" not in manager.strategies


def test_archived_strategy_cannot_be_enabled(manager):
    manager.register_strategy("adx")
    disabler = StrategyDisabler(lifecycle=manager)
    manager.archive("adx", "terminal retirement")

    assert disabler.enable("adx") is False
    assert manager.strategies["adx"].state == StrategyStatus.ARCHIVED
