"""Tests for ``quant_nanggroe.engine.strategies.quantmuse_adapter``."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quant_nanggroe.engine.strategies.base import (
    SignalDirection,
    SignalStrength,
    StrategyParameters,
)
from quant_nanggroe.engine.strategies.quantmuse.base import StrategyBase, StrategyResult
from quant_nanggroe.engine.strategies.quantmuse_adapter import QuantMuseStrategyAdapter


def _price_frame() -> pd.DataFrame:
    np.random.seed(0)
    dates = pd.date_range("2024-01-01", periods=60, freq="D")
    prices = pd.DataFrame(
        {
            "AAA": 100 + np.random.randn(60).cumsum(),
            "BBB": 50 + np.random.randn(60).cumsum(),
            "CCC": 200 + np.random.randn(60).cumsum(),
        },
        index=dates,
    )
    return prices


class DummyQuantMuseStrategy(StrategyBase):
    """Minimal QuantMuse strategy shim."""

    def generate_signals(self, factor_data, price_data):
        prices = price_data if isinstance(price_data, pd.DataFrame) else pd.DataFrame()
        selected = list(prices.columns)[:1]
        weights = {selected[0]: 1.0} if selected else {}
        return StrategyResult(
            strategy_name=self.name,
            selected_stocks=selected,
            weights=weights,
            performance_metrics={"dummy": 1.0},
        )


def test_adapter_generates_signal_with_wrapped():
    adapter = QuantMuseStrategyAdapter(
        parameters=StrategyParameters(),
        wrapped=DummyQuantMuseStrategy(name="dummy"),
    )
    signal = adapter.generate_signal(_price_frame(), symbol="AAA")
    assert signal.strategy_name == "quantmuse_adapter"
    assert signal.symbol == "AAA"
    assert signal.direction == SignalDirection.BUY
    assert isinstance(signal.indicators, dict)


def test_adapter_returns_hold_without_wrapped():
    adapter = QuantMuseStrategyAdapter(parameters=StrategyParameters())
    signal = adapter.generate_signal(_price_frame(), symbol="AAA")
    assert signal.direction == SignalDirection.HOLD
    assert signal.confidence == 0.0
    assert "No QuantMuse strategy instance provided" in (signal.reasoning or "")


def test_adapter_returns_hold_on_exception():
    class BadWrapped:
        def generate_signals(self, factor_data, price_data):
            raise RuntimeError("boom")

    adapter = QuantMuseStrategyAdapter(
        parameters=StrategyParameters(),
        wrapped=BadWrapped(),
    )
    signal = adapter.generate_signal(_price_frame(), symbol="AAA")
    assert signal.direction == SignalDirection.HOLD
    assert "QuantMuse error" in (signal.reasoning or "")


def test_adapter_returns_hold_when_symbol_not_selected():
    class OtherPick(StrategyBase):
        def generate_signals(self, factor_data, price_data):
            return StrategyResult(
                strategy_name=self.name,
                selected_stocks=["BBB"],
                weights={"BBB": 1.0},
            )

    adapter = QuantMuseStrategyAdapter(
        parameters=StrategyParameters(),
        wrapped=OtherPick(name="other"),
    )
    signal = adapter.generate_signal(_price_frame(), symbol="AAA")
    assert signal.direction == SignalDirection.HOLD


def test_adapter_is_registered():
    from quant_nanggroe.engine.strategies.registry import StrategyRegistry
    assert StrategyRegistry.get("quantmuse_adapter") is QuantMuseStrategyAdapter


def test_registry_create_returns_instance():
    from quant_nanggroe.engine.strategies.registry import StrategyRegistry
    instance = StrategyRegistry.create("quantmuse_adapter")
    assert isinstance(instance, QuantMuseStrategyAdapter)
