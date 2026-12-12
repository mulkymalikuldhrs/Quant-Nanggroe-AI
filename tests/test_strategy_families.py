"""Fibonacci family consolidation parity (blueprint §10)."""

from __future__ import annotations

import pandas as pd

from quant_nanggroe.engine.strategies import create_strategy, list_strategies
from quant_nanggroe.engine.strategies.fibonacci_family import (
    FibonacciFanStrategy,
    FibonacciRetracementStrategy,
)


def _frame(price: float, rows: int = 60) -> pd.DataFrame:
    return pd.DataFrame({"high": [100.0] * rows, "low": [0.0] * rows, "close": [price] * rows})


def test_registry_names_unchanged_after_consolidation():
    names = set(list_strategies())
    assert {"fibonacci_retracement", "fibonacci_fan"} <= names


def test_both_variants_resolve_to_family_module():
    assert isinstance(create_strategy("fibonacci_retracement"), FibonacciRetracementStrategy)
    assert isinstance(create_strategy("fibonacci_fan"), FibonacciFanStrategy)


def test_retracement_keeps_fib_level_indicator():
    signal = create_strategy("fibonacci_retracement").generate_signal(_frame(61.8), symbol="XAUUSD")
    assert signal.direction.value == "SELL"
    assert signal.indicators["fib_level"] == 0.382
    assert "fib 0.382 resistance" in signal.reasoning


def test_fan_keeps_fan_level_indicator():
    signal = create_strategy("fibonacci_fan").generate_signal(_frame(61.8), symbol="XAUUSD")
    assert signal.direction.value == "SELL"
    assert signal.indicators["fan_level"] == 0.382
    assert "fib fan 0.382 resistance" in signal.reasoning


def test_variants_hold_away_from_levels():
    for name in ("fibonacci_retracement", "fibonacci_fan"):
        signal = create_strategy(name).generate_signal(_frame(35.0))
        assert signal.direction.value == "HOLD", name


def test_short_history_holds():
    for name in ("fibonacci_retracement", "fibonacci_fan"):
        signal = create_strategy(name).generate_signal(_frame(61.8, rows=10))
        assert signal.direction.value == "HOLD"
        assert signal.reasoning == "Insufficient data"
