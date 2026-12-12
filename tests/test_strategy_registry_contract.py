"""Registry identity contract.

Pins the live strategy count and the ``xgboost_alpha_ml`` exception that makes
the registry (116 names) diverge from the legacy walk-forward registry snapshot
(113 rows in ``data/walk_forward_registry_prefix_fix.json``). No test pinned
116 before, so a strategy silently joining or leaving the registry was
invisible to CI. The walk-forward row count is deliberately not asserted: the
snapshot is a dated artifact, not a live invariant, and pinning it would turn a
stale data file into a test failure.

Negative control: ``WalkForwardRegistry.record_walk_forward`` must raise
``KeyError`` for an unregistered name instead of creating an implicit row.
"""

from __future__ import annotations

import subprocess
import sys

import pytest

from quant_nanggroe.engine.strategies.base import BaseStrategy, Strategy
from quant_nanggroe.engine.strategies.registry import StrategyRegistry


def _clean_process_counts() -> tuple[int, int]:
    """(names, unique) from a process that has imported only the registry.

    The registry is a module-global dict. Importing ``engine.agentic`` runs
    AutoRegistry and adds 169 more names to the same dict, so an in-suite count
    is import-order dependent. The canonical 116 is defined for a clean
    registry load, so measure it there.
    """
    code = (
        "from quant_nanggroe.engine.strategies.registry import StrategyRegistry;"
        "n = StrategyRegistry.list_strategies();"
        "print(len(n), len(set(n)))"
    )
    out = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=True,
    )
    names, unique = out.stdout.split()
    return int(names), int(unique)


def test_registry_has_116_unique_live_strategies():
    names, unique = _clean_process_counts()
    assert names == 116
    assert unique == 116


def test_every_registered_name_resolves_to_a_strategy_class():
    for name in StrategyRegistry.list_strategies():
        cls = StrategyRegistry.get(name)
        assert isinstance(cls, type), f"{name} did not resolve to a class"
        assert issubclass(
            cls, (Strategy, BaseStrategy)
        ), f"{name} -> {cls} derives from neither strategy base"


def test_xgboost_alpha_ml_is_a_distinct_registration():
    assert "xgboost_alpha" in StrategyRegistry.list_strategies()
    assert "xgboost_alpha_ml" in StrategyRegistry.list_strategies()
    assert StrategyRegistry.get("xgboost_alpha") is not StrategyRegistry.get(
        "xgboost_alpha_ml"
    )


def test_walk_forward_rejects_unregistered_strategy():
    from quant_nanggroe.engine.strategy.registry import (
        WalkForwardRegistry,
        WalkForwardResult,
    )

    result = WalkForwardResult(
        window_index=0,
        train_start="2024-01-01",
        train_end="2024-02-01",
        test_start="2024-02-02",
        test_end="2024-03-01",
        train_sharpe=None,
        test_sharpe=0.0,
        train_return=None,
        test_return=0.0,
        train_max_dd=None,
        test_max_dd=0.0,
    )
    with pytest.raises(KeyError):
        WalkForwardRegistry().record_walk_forward("not_a_registered_strategy", result)
