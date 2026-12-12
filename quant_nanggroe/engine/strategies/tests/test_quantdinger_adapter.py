"""Tests for ``quant_nanggroe.engine.strategies.quantdinger_adapter``."""

from __future__ import annotations

import math
from typing import Any

import pytest

from quant_nanggroe.engine.strategies.base import (
    SignalDirection,
    SignalStrength,
    StrategyParameters,
)
from quant_nanggroe.engine.strategies.quantdinger_adapter import (
    QUANTDINGER_CANONICAL_ACTIONS,
    QuantDingerAdapterError,
    QuantDingerStrategyAdapter,
)
from quant_nanggroe.engine.strategies.registry import StrategyRegistry


class _CanonicalDecision:
    """Duck-typed mirror of QuantDinger's canonical StrategySignal."""

    def __init__(self, action: str, confidence: float = 0.9, reason: str = "") -> None:
        self.action = action
        self.confidence = confidence
        self.reason = reason
        self.amount = 1.0
        self.quote_amount = 100.0
        self.price_hint = 100.0


class _QuantDingerStyleStrategy:
    """Minimal wrapped QuantDinger-style strategy (generate_signal shape)."""

    def __init__(self, decision: Any) -> None:
        self._decision = decision

    def generate_signal(self, data, symbol: str = "", **kwargs):
        return self._decision


def _data() -> Any:
    return {"close": [100.0, 101.0, 102.0]}


# ── Required cases ───────────────────────────────────────────────


def test_buy_signal_from_quantdinger_decision():
    wrapped = _QuantDingerStyleStrategy(_CanonicalDecision("open_long", 0.9, "trend_up"))
    adapter = QuantDingerStrategyAdapter(parameters=StrategyParameters(), wrapped=wrapped)

    signal = adapter.generate_signal(_data(), symbol="SPY")

    assert signal.strategy_name == "quantdinger_adapter"
    assert signal.symbol == "SPY"
    assert signal.direction == SignalDirection.BUY
    assert signal.confidence == pytest.approx(0.9)
    assert signal.strength == SignalStrength.MODERATE
    assert "trend_up" in signal.reasoning
    assert signal.indicators["quantdinger_action"] == "open_long"


def test_hold_without_wrapped_strategy():
    adapter = QuantDingerStrategyAdapter(parameters=StrategyParameters())

    signal = adapter.generate_signal(_data(), symbol="SPY")

    assert signal.direction == SignalDirection.HOLD
    assert signal.confidence == 0.0
    assert "No QuantDinger strategy provided" in signal.reasoning


def test_hold_on_wrapped_strategy_exception():
    class _Boom:
        def generate_signal(self, data, symbol: str = "", **kwargs):
            raise RuntimeError("boom")

    adapter = QuantDingerStrategyAdapter(parameters=StrategyParameters(), wrapped=_Boom())

    signal = adapter.generate_signal(_data(), symbol="SPY")

    assert signal.direction == SignalDirection.HOLD
    assert signal.confidence == 0.0
    assert "QuantDinger error" in signal.reasoning
    assert "boom" in signal.reasoning


def test_hold_on_missing_method():
    class _NoMethods:
        """Wrapped object without generate_signal/handle_data and not callable."""

        attribute = "not a strategy"

    adapter = QuantDingerStrategyAdapter(parameters=StrategyParameters(), wrapped=_NoMethods())

    signal = adapter.generate_signal(_data(), symbol="SPY")

    assert signal.direction == SignalDirection.HOLD
    assert signal.confidence == 0.0
    assert "missing generate_signal()/handle_data()" in signal.reasoning


# ── Direction mapping ────────────────────────────────────────────


@pytest.mark.parametrize(
    ("action", "expected"),
    [
        ("open_long", SignalDirection.BUY),
        ("add_long", SignalDirection.BUY),
        ("close_short", SignalDirection.BUY),
        ("reduce_short", SignalDirection.BUY),
        ("open_short", SignalDirection.SELL),
        ("add_short", SignalDirection.SELL),
        ("close_long", SignalDirection.SELL),
        ("reduce_long", SignalDirection.SELL),
    ],
)
def test_canonical_action_mapping(action, expected):
    wrapped = _QuantDingerStyleStrategy(_CanonicalDecision(action, 0.8))
    adapter = QuantDingerStrategyAdapter(parameters=StrategyParameters(), wrapped=wrapped)

    signal = adapter.generate_signal(_data(), symbol="SPY")

    assert signal.direction == expected
    assert signal.indicators["quantdinger_action"] == action


@pytest.mark.parametrize("action", sorted(QUANTDINGER_CANONICAL_ACTIONS))
def test_all_canonical_actions_are_mapped(action):
    assert action in {a for a in QUANTDINGER_CANONICAL_ACTIONS}
    assert action in {
        "open_long", "add_long", "close_short", "reduce_short",
        "open_short", "add_short", "close_long", "reduce_long",
    }


def test_invalid_action_fails_closed_to_hold():
    wrapped = _QuantDingerStyleStrategy(_CanonicalDecision("do_something_weird", 0.9))
    adapter = QuantDingerStrategyAdapter(parameters=StrategyParameters(), wrapped=wrapped)

    signal = adapter.generate_signal(_data(), symbol="SPY")

    assert signal.direction == SignalDirection.HOLD
    assert signal.confidence == 0.0
    assert "Unsupported QuantDinger action" in signal.reasoning


# ── Edge cases ───────────────────────────────────────────────────


def test_nan_and_out_of_range_confidence_is_clamped():
    for bad in (float("nan"), float("inf"), -1.0, 2.0):
        wrapped = _QuantDingerStyleStrategy(_CanonicalDecision("open_long", bad))
        adapter = QuantDingerStrategyAdapter(parameters=StrategyParameters(), wrapped=wrapped)
        signal = adapter.generate_signal(_data(), symbol="SPY")
        assert signal.confidence == pytest.approx(
            0.0 if not math.isfinite(bad) else (0.0 if bad < 0 else 1.0)
        )


def test_decision_without_action_fails_closed():
    class _NoAction:
        confidence = 0.9

    wrapped = _QuantDingerStyleStrategy(_NoAction())
    adapter = QuantDingerStrategyAdapter(parameters=StrategyParameters(), wrapped=wrapped)

    signal = adapter.generate_signal(_data(), symbol="SPY")

    assert signal.direction == SignalDirection.HOLD
    assert "missing 'action'" in signal.reasoning


def test_none_decision_fails_closed():
    wrapped = _QuantDingerStyleStrategy(None)
    adapter = QuantDingerStrategyAdapter(parameters=StrategyParameters(), wrapped=wrapped)

    signal = adapter.generate_signal(_data(), symbol="SPY")

    assert signal.direction == SignalDirection.HOLD
    assert "no decision" in signal.reasoning


def test_dict_decision_is_supported():
    wrapped = _QuantDingerStyleStrategy({"action": "open_short", "confidence": 0.7, "reason": "breakdown"})
    adapter = QuantDingerStrategyAdapter(parameters=StrategyParameters(), wrapped=wrapped)

    signal = adapter.generate_signal(_data(), symbol="SPY")

    assert signal.direction == SignalDirection.SELL
    assert signal.confidence == pytest.approx(0.7)
    assert "breakdown" in signal.reasoning


def test_handle_data_style_wrapped_strategy():
    class _HandleDataStyle:
        def handle_data(self, context, data):
            return _CanonicalDecision("add_long", 0.85, "handle_data path")

    adapter = QuantDingerStrategyAdapter(parameters=StrategyParameters(), wrapped=_HandleDataStyle())

    signal = adapter.generate_signal(_data(), symbol="SPY")

    assert signal.direction == SignalDirection.BUY
    assert signal.confidence == pytest.approx(0.85)


# ── Registry integration ─────────────────────────────────────────


def test_adapter_is_registered():
    assert StrategyRegistry.get("quantdinger_adapter") is QuantDingerStrategyAdapter


def test_registry_create_returns_instance():
    instance = StrategyRegistry.create("quantdinger_adapter")
    assert isinstance(instance, QuantDingerStrategyAdapter)
    assert instance.wrapped is None
    # Fail-closed by default even via registry creation.
    signal = instance.generate_signal(_data(), symbol="SPY")
    assert signal.direction == SignalDirection.HOLD


# ── QuantDinger availability contract ────────────────────────────


def test_require_quantdinger_raises_typed_error_when_unavailable(monkeypatch):
    import builtins

    def _raise(name, *args, **kwargs):
        if name == "quantdinger":
            raise ImportError("No module named 'quantdinger'")
        return builtins.__import__(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _raise)
    adapter = QuantDingerStrategyAdapter(parameters=StrategyParameters())

    with pytest.raises(QuantDingerAdapterError, match="QuantDinger is unavailable"):
        adapter.require_quantdinger()
