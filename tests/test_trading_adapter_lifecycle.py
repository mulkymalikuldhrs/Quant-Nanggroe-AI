"""Lifecycle filter on the trading paths (W18 / T18.8, T18.9).

Two fail-open holes are pinned here:

* ``TradingAdapter.fetch_signal`` called ``StrategyRegistry.create_all()`` with
  no lifecycle manager, so a KILLED strategy still voted — and then sliced the
  returned *dict* (``strategies[:20]``), which raises ``TypeError``, is caught
  by the outer handler, and silently turns the whole adapter into a permanent
  no-signal.
* ``AutonomousPipeline._generate_signal`` dereferenced the ``None`` that
  ``create_strategy`` returns for a killed strategy, and loaded with no filter
  at all whenever the lifecycle manager had failed to initialise.
"""

from __future__ import annotations

import pandas as pd
import pytest

from quant_nanggroe.engine.agentic.adapters import TradingAdapter
from quant_nanggroe.engine.strategies import registry as registry_mod
from quant_nanggroe.engine.strategies.base import SignalDirection, Strategy, StrategySignal
from quant_nanggroe.types.engine import StrategyStatus


class _StubLifecycle:
    """Minimal StrategyLifecycleManager surface: ``.strategies`` of states."""

    def __init__(self, states: dict[str, StrategyStatus]):
        self.strategies = {
            name: __import__("types").SimpleNamespace(state=state, value=state.value)
            for name, state in states.items()
        }


class _State:
    def __init__(self, state: StrategyStatus):
        self.state = state
        self.value = state.value


def _lifecycle(**states: StrategyStatus) -> _StubLifecycle:
    mgr = _StubLifecycle({})
    mgr.strategies = {name: _State(state) for name, state in states.items()}
    return mgr


@pytest.fixture()
def spy_strategy():
    """A registered-by-patch strategy that records instantiation and calls."""
    created = {"n": 0}
    called = {"n": 0}

    class SpyStrategy(Strategy):
        name = "spy"
        required_indicators: list[str] = []

        def __init__(self, parameters=None):
            super().__init__(parameters=parameters)
            created["n"] += 1

        def generate_signal(self, data, **kwargs):
            called["n"] += 1
            return StrategySignal(strategy_name=self.name, direction=SignalDirection.BUY, confidence=0.6)

    return SpyStrategy, created, called


@pytest.fixture()
def only_spy(spy_strategy, monkeypatch):
    SpyStrategy, created, called = spy_strategy
    monkeypatch.setattr(registry_mod, "_registry", {"spy": SpyStrategy}, raising=True)
    return created, called


def _df():
    return pd.DataFrame({"open": [1.0] * 30, "high": [2.0] * 30, "low": [0.5] * 30,
                         "close": [1.5] * 30, "volume": [10.0] * 30})


# ── T18.9: TradingAdapter ──────────────────────────────────────────────────

def test_killed_strategy_not_instantiated(only_spy):
    """Negative control: a KILLED strategy is neither built nor polled."""
    created, called = only_spy
    adapter = TradingAdapter()
    sig = adapter.fetch_signal(
        "EURUSD", dataframe=_df(), lifecycle=_lifecycle(spy=StrategyStatus.KILLED)
    )

    assert created["n"] == 0, "KILLED strategy was instantiated"
    assert called["n"] == 0, "KILLED strategy generated a signal"
    assert sig is not None and sig.bias.value == "neutral"


def test_active_strategy_votes_and_dict_slice_works(only_spy):
    """The dict returned by create_all() must be iterated, not sliced."""
    created, called = only_spy
    adapter = TradingAdapter()
    sig = adapter.fetch_signal(
        "EURUSD", dataframe=_df(), lifecycle=_lifecycle(spy=StrategyStatus.ACTIVE)
    )

    assert created["n"] == 1
    assert called["n"] == 1, "TypeError from slicing the dict swallowed the poll"
    assert sig is not None and sig.bias.value == "buy"


def test_adapter_passes_a_lifecycle_manager(only_spy, monkeypatch):
    """Without an injected manager the adapter must build one, not skip the filter."""
    captured = {}

    def _fake_create_all(lifecycle=None):
        captured["lifecycle"] = lifecycle
        return {}

    monkeypatch.setattr(registry_mod.StrategyRegistry, "create_all", classmethod(lambda cls, lifecycle=None: _fake_create_all(lifecycle)))
    adapter = TradingAdapter()
    adapter.fetch_signal("EURUSD", dataframe=_df())

    assert captured["lifecycle"] is not None, "adapter polled strategies with no lifecycle filter"


# ── T18.8: AutonomousPipeline ──────────────────────────────────────────────

def _pipeline(lifecycle):
    from quant_nanggroe.engine.agentic.autonomous import AutonomousPipeline

    pipe = object.__new__(AutonomousPipeline)
    pipe._lifecycle = lifecycle
    return pipe


def test_killed_strategy_not_loaded(only_spy):
    """Negative control: a KILLED strategy is refused before instantiation."""
    created, _called = only_spy
    pipe = _pipeline(_lifecycle(spy=StrategyStatus.KILLED))

    strategy, reason = pipe._load_strategy("spy")

    assert strategy is None
    assert "not ACTIVE" in reason
    assert created["n"] == 0


def test_active_strategy_loads(only_spy):
    created, _called = only_spy
    pipe = _pipeline(_lifecycle(spy=StrategyStatus.ACTIVE))

    strategy, reason = pipe._load_strategy("spy")

    assert strategy is not None and reason == ""
    assert created["n"] == 1


def test_missing_lifecycle_manager_denies_loading(only_spy):
    """No manager means the kill list cannot be read: deny, do not load."""
    created, _called = only_spy
    pipe = _pipeline(None)

    strategy, reason = pipe._load_strategy("spy")

    assert strategy is None
    assert "unavailable" in reason
    assert created["n"] == 0


def test_generate_signal_returns_hold_for_killed_strategy(only_spy):
    _created, called = only_spy
    pipe = _pipeline(_lifecycle(spy=StrategyStatus.KILLED))

    direction, confidence, reason = pipe._generate_signal("EURUSD", "spy", _df())

    assert direction == "hold"
    assert confidence == 0.0
    # Two fail-closed layers can refuse first: the evaluator's disable gate or
    # the lifecycle ledger. Both are valid; the test pins the refusal, not the
    # wording of whichever gate runs first.
    assert "spy" in reason
    assert "not ACTIVE" in reason or "disabled" in reason
    assert called["n"] == 0
