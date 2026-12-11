"""Regression: profile/delta strategies must emit a direction, not only HOLD.

Before 2026-12-08 both modules passed ``action=`` to ``StrategySignal``, which has
no such field; pydantic dropped it and every signal stayed HOLD. A trending
fixture must produce a non-HOLD direction.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from quant_nanggroe.engine.strategies.base import SignalDirection
from quant_nanggroe.engine.strategies.market_profile import MarketProfileStrategy
from quant_nanggroe.engine.strategies.volume_delta import VolumeDeltaStrategy


def _trend(up: bool = True, n: int = 160) -> pd.DataFrame:
    step = 0.5 if up else -0.5
    close = 100.0 + np.arange(n, dtype=float) * step
    return pd.DataFrame(
        {
            "open": close - step / 2,
            "high": close + 0.75,
            "low": close - 0.75,
            "close": close,
            "volume": np.full(n, 1_000.0),
        }
    )


def test_market_profile_emits_direction_on_trend() -> None:
    signal = MarketProfileStrategy().generate_signal(_trend(up=True), symbol="TEST")
    assert signal.direction is SignalDirection.BUY


def test_volume_delta_emits_direction_on_trend() -> None:
    signal = VolumeDeltaStrategy().generate_signal(_trend(up=True), symbol="TEST")
    assert signal.direction is SignalDirection.BUY
