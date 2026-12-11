"""Parameter coercion and signal-contract regressions (2026-12-11).

Three registered strategies silently dropped out of every backtest and
walk-forward measurement:

* ``market_profile`` and ``volume_delta`` declare their own parameter model and
  read it attribute-style (``self._params.num_bins``).  The framework hands
  every strategy a bare ``StrategyParameters(params={})``, which has no such
  attributes, so ``generate_signal`` raised ``AttributeError`` on every window.
* ``quantmuse_adapter`` passed a ``metadata=`` keyword to ``StrategySignal``,
  whose model forbids extra fields, so its fail-closed HOLD path raised
  ``ValidationError`` instead of returning HOLD.

These tests fail on the pre-fix code and pass after it.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError

from quant_nanggroe.engine.strategies.base import (
    StrategyParameters,
    StrategySignal,
    coerce_parameters,
)
from quant_nanggroe.engine.strategies.market_profile import (
    MarketProfileParameters,
    MarketProfileStrategy,
)
from quant_nanggroe.engine.strategies.quantmuse_adapter import QuantMuseStrategyAdapter
from quant_nanggroe.engine.strategies.volume_delta import (
    VolumeDeltaParameters,
    VolumeDeltaStrategy,
)


def _ohlcv(n: int = 400) -> pd.DataFrame:
    rng = np.random.default_rng(20261211)
    close = 100.0 + np.cumsum(rng.normal(0, 0.5, n))
    high = close + rng.uniform(0.1, 1.0, n)
    low = close - rng.uniform(0.1, 1.0, n)
    open_ = close + rng.normal(0, 0.2, n)
    volume = rng.uniform(500, 5_000, n)
    idx = pd.date_range("2026-01-01", periods=n, freq="h")
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": volume},
        index=idx,
    )


@pytest.mark.parametrize(
    ("cls", "kwargs"),
    [
        (MarketProfileStrategy, {"num_bins": 20}),
        (VolumeDeltaStrategy, {"delta_trend_period": 7}),
    ],
)
def test_bare_parameters_are_coerced_and_signals_are_valid(cls, kwargs):
    # Framework-style call: a bare container, not the strategy's own model.
    strategy = cls(parameters=StrategyParameters(params=dict(kwargs)))

    # The overrides reach the strategy's typed model...
    for key, value in kwargs.items():
        assert getattr(strategy._params, key) == value
    # ...and the base-class contract is still satisfied.
    assert isinstance(strategy.parameters, StrategyParameters)

    signal = strategy.generate_signal(_ohlcv())
    assert isinstance(signal, StrategySignal)
    assert signal.strategy_name == strategy.name


def test_coercion_keeps_typed_instances_and_rejects_bad_types():
    typed = MarketProfileParameters(num_bins=33)
    assert coerce_parameters(typed, MarketProfileParameters) is typed

    # Negative control: an unparsable override is refused, not silently kept.
    with pytest.raises(ValidationError):
        coerce_parameters(StrategyParameters(params={"num_bins": "not-an-int"}),
                          MarketProfileParameters)


def test_quantmuse_adapter_hold_path_returns_signal_not_validation_error():
    adapter = QuantMuseStrategyAdapter()  # no wrapped strategy -> fail-closed HOLD
    signal = adapter.generate_signal(_ohlcv(50))
    assert isinstance(signal, StrategySignal)
    assert signal.direction.name == "HOLD"
    assert signal.confidence == 0.0
    assert "quantmuse_strategy_name" in signal.indicators
