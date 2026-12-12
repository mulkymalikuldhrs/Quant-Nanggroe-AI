"""Contract tests for signal construction: strict fields and adapter attribution."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from quant_nanggroe.engine.strategies.base import SignalDirection, StrategySignal
from quant_nanggroe.engine.strategies.qlib_strategy_adapter import QlibStrategyAdapter


def test_unknown_signal_fields_are_rejected() -> None:
    """Negative control: a dropped kwarg must fail loudly, not become HOLD."""
    with pytest.raises(ValidationError):
        StrategySignal(action="BUY")  # type: ignore[call-arg]


def test_qlib_adapter_sets_strategy_name_and_direction() -> None:
    wrapped = SimpleNamespace(
        generate_trade_decision=lambda data: SimpleNamespace(action="BUY", confidence=0.8)
    )
    signal = QlibStrategyAdapter(wrapped=wrapped).generate_signal({}, symbol="TEST")
    assert signal.strategy_name == "qlib_adapter"
    assert signal.symbol == "TEST"
    assert signal.direction is SignalDirection.BUY
    assert signal.indicators["source"] == "qlib_adapter"
