"""Tests for ``quant_nanggroe.engine.strategies.qlib_strategy_adapter``."""

from __future__ import annotations

import pandas as pd
import pytest

from quant_nanggroe.engine.strategies.base import (
    SignalDirection,
    SignalStrength,
    StrategyParameters,
)
from quant_nanggroe.engine.strategies.qlib_strategy_adapter import QlibStrategyAdapter, QlibStrategyError


class DummyQlibStrategy:
    def generate_trade_decision(self, data):
        class Decision:
            action = "buy"
            confidence = 0.8
        return Decision()


def test_adapter_generates_buy_signal():
    adapter = QlibStrategyAdapter(parameters=StrategyParameters(), wrapped=DummyQlibStrategy())
    signal = adapter.generate_signal(pd.DataFrame(), symbol="AAPL")
    assert signal.direction == SignalDirection.BUY
    assert signal.confidence == 0.8
    assert signal.symbol == "AAPL"


def test_adapter_returns_hold_without_wrapped():
    adapter = QlibStrategyAdapter(parameters=StrategyParameters())
    signal = adapter.generate_signal(pd.DataFrame(), symbol="AAPL")
    assert signal.direction == SignalDirection.HOLD
    assert signal.confidence == 0.0
    assert "No wrapped Qlib strategy provided" in (signal.reasoning or "")


def test_adapter_returns_hold_on_exception():
    class BadWrapped:
        def generate_trade_decision(self, data):
            raise RuntimeError("boom")

    adapter = QlibStrategyAdapter(parameters=StrategyParameters(), wrapped=BadWrapped())
    signal = adapter.generate_signal(pd.DataFrame(), symbol="AAPL")
    assert signal.direction == SignalDirection.HOLD
    assert "Qlib error" in (signal.reasoning or "")


def test_adapter_missing_generate_trade_decision():
    class NoMethod:
        pass

    adapter = QlibStrategyAdapter(parameters=StrategyParameters(), wrapped=NoMethod())
    signal = adapter.generate_signal(pd.DataFrame(), symbol="AAPL")
    assert signal.direction == SignalDirection.HOLD
    assert "missing generate_trade_decision" in (signal.reasoning or "")


def test_adapter_is_registered():
    from quant_nanggroe.engine.strategies.registry import StrategyRegistry
    assert StrategyRegistry.get("qlib_adapter") is QlibStrategyAdapter


def test_registry_create_returns_instance():
    from quant_nanggroe.engine.strategies.registry import StrategyRegistry
    instance = StrategyRegistry.create("qlib_adapter")
    assert isinstance(instance, QlibStrategyAdapter)
    signal = instance.generate_signal(pd.DataFrame(), symbol="AAPL")
    assert signal.direction == SignalDirection.HOLD
