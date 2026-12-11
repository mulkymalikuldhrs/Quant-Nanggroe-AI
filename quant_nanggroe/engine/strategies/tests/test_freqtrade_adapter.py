"""Tests for ``quant_nanggroe.engine.strategies.freqtrade_adapter``."""

from __future__ import annotations

import pandas as pd
import pytest

from quant_nanggroe.engine.strategies.base import (
    SignalDirection,
    SignalStrength,
    StrategyParameters,
)
from quant_nanggroe.engine.strategies.freqtrade_adapter import (
    FreqtradeStrategyAdapter,
)


class FakeFreqtradeStrategy:
    """Minimal shim mimicking freqtrade strategy methods."""

    def populate_indicators(self, dataframe, metadata):
        dataframe["ind"] = 1.0
        return dataframe

    def populate_entry_trend(self, dataframe, metadata):
        dataframe["enter_long"] = 1
        return dataframe

    def populate_exit_trend(self, dataframe, metadata):
        dataframe["exit_long"] = 0
        return dataframe


def _frame() -> pd.DataFrame:
    return pd.DataFrame({"close": [1.0, 1.1, 1.2]})


def test_adapter_generates_buy_signal():
    adapter = FreqtradeStrategyAdapter(
        parameters=StrategyParameters(),
        wrapped=FakeFreqtradeStrategy(),
    )
    signal = adapter.generate_signal(_frame(), symbol="BTC/USDT")
    assert signal.direction == SignalDirection.BUY
    assert signal.confidence == 0.5
    assert signal.symbol == "BTC/USDT"


def test_adapter_generates_sell_signal():
    class ShortOnly(FakeFreqtradeStrategy):
        def populate_entry_trend(self, dataframe, metadata):
            return dataframe

        def populate_exit_trend(self, dataframe, metadata):
            dataframe["exit_long"] = 1
            return dataframe

    adapter = FreqtradeStrategyAdapter(
        parameters=StrategyParameters(),
        wrapped=ShortOnly(),
    )
    signal = adapter.generate_signal(_frame(), symbol="ETH/USDT")
    assert signal.direction == SignalDirection.SELL


def test_adapter_hold_without_wrapped():
    adapter = FreqtradeStrategyAdapter(parameters=StrategyParameters())
    signal = adapter.generate_signal(_frame())
    assert signal.direction == SignalDirection.HOLD
    assert signal.confidence == 0.0


def test_adapter_hold_on_exception():
    class BadStrategy:
        def populate_indicators(self, dataframe, metadata):
            raise RuntimeError("boom")

    adapter = FreqtradeStrategyAdapter(
        parameters=StrategyParameters(),
        wrapped=BadStrategy(),
    )
    signal = adapter.generate_signal(_frame())
    assert signal.direction == SignalDirection.HOLD
    assert "Error" in (signal.reasoning or "")
