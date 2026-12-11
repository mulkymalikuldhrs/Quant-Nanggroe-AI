"""Signal-wiring regressions for strategies that could never emit a trade.

Measured 2026-12-10: ``dema_strategy`` and ``hull_ma`` compared a 0..1 DI
spread to 20, ``ewma_vol`` and ``garch_vol`` returned HOLD on both branches,
and ``wyckoff`` tested the prior extreme against a window that contained it.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from quant_nanggroe.engine.strategies.dema_strategy import DEMAStrategy
from quant_nanggroe.engine.strategies.ewma_vol import EWMAVolStrategy
from quant_nanggroe.engine.strategies.garch_vol import GARCHVolStrategy
from quant_nanggroe.engine.strategies.hull_ma import HullMAStrategy
from quant_nanggroe.engine.strategies.wyckoff import WyckoffStrategy


def _frame(closes, *, volume=None) -> pd.DataFrame:
    close = pd.Series(closes, dtype=float)
    n = len(close)
    return pd.DataFrame(
        {
            "open": close,
            "high": close + 0.001,
            "low": close - 0.001,
            "close": close,
            "volume": volume if volume is not None else np.full(n, 100.0),
        }
    )


def test_dema_trades_a_clean_uptrend():
    signal = DEMAStrategy().generate_signal(_frame(np.linspace(1.0, 1.2, 80)))

    assert signal.direction.value == "BUY"


def test_hull_trades_a_clean_uptrend():
    signal = HullMAStrategy().generate_signal(_frame(np.linspace(1.0, 1.2, 80)))

    assert signal.direction.value == "BUY"


def _vol_spike_closes() -> np.ndarray:
    calm = 1.10 + np.sin(np.arange(120)) * 0.00001
    shocks = 1.10 * np.cumprod(np.concatenate([[1.0], np.tile([1.03, 0.97], 10)]))
    return np.concatenate([calm, shocks])


def test_ewma_vol_emits_a_direction_on_a_spike():
    signal = EWMAVolStrategy().generate_signal(_frame(_vol_spike_closes()))

    assert signal.direction.value != "HOLD"


def test_garch_vol_emits_a_direction_on_a_spike():
    signal = GARCHVolStrategy().generate_signal(_frame(_vol_spike_closes()))

    assert signal.direction.value != "HOLD"


def test_wyckoff_spring_can_actually_trigger():
    closes = [100.0] * 24 + [100.5]
    lows = [99.9] * 24 + [96.0]
    highs = [100.1] * 24 + [100.6]
    volumes = [100.0] * 24 + [1000.0]
    frame = pd.DataFrame(
        {"open": closes, "high": highs, "low": lows, "close": closes, "volume": volumes}
    )

    signal = WyckoffStrategy().generate_signal(frame)

    assert signal.direction.value == "BUY"
    assert "Spring" in signal.reasoning


def _fib_frame(*, up: bool) -> pd.DataFrame:
    n = 60
    closes = np.full(n, 1.10)
    highs = np.full(n, 1.15)
    lows = np.full(n, 1.05)
    if up:
        lows[15], highs[15], closes[15] = 1.00, 1.05, 1.02
        highs[25], lows[25], closes[25] = 1.20, 1.15, 1.18
        closes[-1] = 1.20 + 0.618 * 0.20 + 0.02
    else:
        highs[15], lows[15], closes[15] = 1.20, 1.15, 1.18
        lows[25], highs[25], closes[25] = 1.00, 1.05, 1.02
        closes[-1] = 1.00 - 0.618 * 0.20 - 0.02
    return pd.DataFrame(
        {"open": closes, "high": highs, "low": lows, "close": closes,
         "volume": np.full(n, 100.0)}
    )


def test_fibonacci_extension_measures_beyond_the_completed_swing():
    from quant_nanggroe.engine.strategies.fibonacci_extension import (
        FibonacciExtensionStrategy,
    )

    strategy = FibonacciExtensionStrategy()
    assert strategy.generate_signal(_fib_frame(up=True)).direction.value == "SELL"
    assert strategy.generate_signal(_fib_frame(up=False)).direction.value == "BUY"
