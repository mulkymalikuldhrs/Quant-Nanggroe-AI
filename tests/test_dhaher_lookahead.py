"""Lookahead controls for the Dhaher backtest path (W18 / T18.1).

Two distinct defects are pinned here:

1. Column-level leakage — a strategy's signals for bar *t* must not change when
   bars after *t* are appended.  ``DhaherSystem`` currently passes this (its
   indicators are causal); the test keeps it that way.

2. Fill-time leakage — ``Backtester._backtest_one`` used to fill ``signals[i]``
   at ``candles[i]["close"]``.  ``signals[i]`` is computed from bar *i*'s own
   close, so that fill is impossible in reality: the bar had to close before
   the signal existed.  The engine must fill at the **next** bar's open.

The gap scenario below is the discriminating control: a gap-up to a price the
signal bar never traded.  Filling at ``close[i]`` books the gap as profit;
filling at ``open[i+1]`` cannot.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quant_nanggroe.backtest.backtester import Backtester
from quant_nanggroe.backtest.strategy_factory import StrategyVariant
from quant_nanggroe.engine.strategies.dhaher_system import DhaherSystem


def _candles(rows):
    return [
        {"timestamp": i, "open": o, "high": h, "low": lo, "close": c}
        for i, (o, h, lo, c) in enumerate(rows)
    ]


def _flat(n, price=100.0):
    return [(price, price, price, price)] * n


def _fixed_signals(signal_map):
    """Signal function: 1/-1/0 per bar index, ignores the data."""

    def fn(candles, params):
        out = [0] * len(candles)
        for idx, val in signal_map.items():
            if idx < len(out):
                out[idx] = val
        return out

    return fn


def _variant(signal_map):
    return StrategyVariant("fixed", {}, _fixed_signals(signal_map))


# ── 1. Column-level causality ────────────────────────────────────────────────


def test_dhaher_signals_prefix_invariant():
    """Appending future bars must not change any already-produced signal."""
    rng = np.random.default_rng(7)
    n = 320
    close = 100 + np.cumsum(rng.normal(0, 0.5, n))
    df = pd.DataFrame(
        {
            "open": close + 0.05,
            "high": close + 0.6,
            "low": close - 0.6,
            "close": close,
            "tick_volume": rng.integers(500, 2000, n),
        },
        index=pd.date_range("2024-01-01", periods=n, freq="h"),
    )

    strat = DhaherSystem(use_adx_filter=True, min_confluence=2)
    cut = 220
    full = strat.generate_signals(df.copy())
    prefix = strat.generate_signals(df.iloc[:cut].copy())

    for col in ("entry", "ob", "fvg", "bos", "lg", "sl", "tp"):
        np.testing.assert_array_equal(
            full[col].iloc[:cut].to_numpy(),
            prefix[col].to_numpy(),
            err_msg=f"{col} changed when future bars were appended (lookahead)",
        )


# ── 2. Fill timing ──────────────────────────────────────────────────────────


def _gap_candles():
    # bars 0-4 flat 100; bar 5 flat 100 (signal bar); bar 6 gaps up to 105 open;
    # bar 7 opens 106 and is used to close the long.
    rows = _flat(6, 100.0) + [
        (105.0, 106.0, 104.0, 105.5),
        (106.0, 106.5, 105.5, 106.0),
        (106.0, 106.0, 106.0, 106.0),
    ]
    return _candles(rows)


def test_backtester_fills_at_next_bar_open():
    candles = _gap_candles()
    result = Backtester()._backtest_one(_variant({5: 1, 6: -1}), candles)

    assert result.trades, "expected at least one trade"
    entry = result.trades[0]["entry"]
    assert entry == pytest.approx(candles[6]["open"]), (
        f"entry filled at {entry}; signals[5] must fill at candles[6]['open'] "
        f"({candles[6]['open']}), never at candles[5]['close']"
    )


def test_backtester_does_not_book_signal_bar_gap_as_profit():
    """Negative control: the close->next-open gap must not be captured."""
    candles = _gap_candles()
    result = Backtester()._backtest_one(_variant({5: 1, 6: -1}), candles)

    entry = result.trades[0]["entry"]
    exit_ = result.trades[0]["exit"]
    position = Backtester.START_BALANCE * 0.0025 / entry
    expected = (exit_ - entry) * position

    # Leaky engine: entry 100.0 -> exit 106.0 books ~+60 USDT on 10k at 0.25%.
    # Honest engine: entry 105.0 -> exit 106.0 books ~+0.24 USDT.
    assert result.total_pnl == pytest.approx(expected, rel=1e-6, abs=1e-9)
    assert result.total_pnl < 1.0, (
        f"total_pnl={result.total_pnl:.4f} implies the gap from close[5]=100.0 to "
        f"open[6]=105.0 was captured — fill-time lookahead"
    )


def test_no_execution_before_first_bar():
    """A signal on the last bar must not be filled (no next bar to fill on)."""
    candles = _candles(_flat(5, 100.0))
    result = Backtester()._backtest_one(_variant({4: 1}), candles)
    assert result.num_trades == 0
