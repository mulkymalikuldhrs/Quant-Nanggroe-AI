"""Known-answer tests for the forex runner.

All expected numbers are computed by hand from the ForexEngine cost table:
EUR/USD spread 1.0 pip, slippage 0.3 pip -> 0.8 pip per side.
With 100,000 units, 0.8 pip = $8 per side, $16 round-trip.
"""

from __future__ import annotations

import pandas as pd
import pytest

from quant_nanggroe.engine.backtest.forex_runner import (
    ForexBacktestConfig,
    ForexRunner,
)
from quant_nanggroe.engine.fx_symbols import normalize_fx_symbol

SLIP = 0.00008  # 0.8 pip on EUR/USD


def make_prices(rows):
    index = pd.date_range("2026-01-01", periods=len(rows), freq="h")
    return pd.DataFrame(rows, index=index, columns=["open", "high", "low", "close"])


def make_signals(index, signal, sl=None, tp=None):
    data = {"signal": signal}
    if sl is not None:
        data["stop_loss"] = sl
    if tp is not None:
        data["take_profit"] = tp
    return pd.DataFrame(data, index=index)


def flat_rows(count=6, price=1.1000):
    return [[price, price, price, price] for _ in range(count)]


def test_cost_model_round_trip():
    prices = make_prices(flat_rows())
    signals = make_signals(prices.index, [1, 1, 0, 0, 0, 0])
    result = ForexRunner("EURUSD=X").run(prices, signals)

    assert len(result.trades) == 1
    trade = result.trades[0]
    assert trade.entry_time == prices.index[1]
    assert trade.exit_time == prices.index[3]
    assert trade.entry_price == pytest.approx(1.1000 + SLIP)
    assert trade.exit_price == pytest.approx(1.1000 - SLIP)
    assert trade.gross_pnl == pytest.approx(0.0)
    assert trade.net_pnl == pytest.approx(-16.0)
    assert trade.costs == pytest.approx(16.0)
    assert trade.exit_reason == "signal"


def test_next_bar_open_execution():
    rows = flat_rows()
    rows[0] = [1.1000, 1.2005, 1.0995, 1.2000]  # bar-0 close must not move the fill
    prices = make_prices(rows)
    signals = make_signals(prices.index, [1, 1, 0, 0, 0, 0])
    result = ForexRunner("EURUSD=X").run(prices, signals)

    assert result.trades[0].entry_price == pytest.approx(1.1000 + SLIP)
    assert result.trades[0].entry_time == prices.index[1]


def test_stop_loss_intrabar():
    rows = flat_rows()
    rows[1] = [1.1000, 1.1005, 1.0995, 1.1000]
    rows[2] = [1.1000, 1.1002, 1.0989, 1.0992]
    prices = make_prices(rows)
    signals = make_signals(prices.index, [1, 1, 1, 0, 0, 0], sl=1.0990)
    result = ForexRunner("EURUSD=X").run(prices, signals)

    trade = result.trades[0]
    assert trade.exit_reason == "stop_loss"
    assert trade.exit_time == prices.index[2]
    assert trade.exit_price == pytest.approx(1.0990 - SLIP)
    assert trade.gross_pnl == pytest.approx(-100.0)
    assert trade.net_pnl == pytest.approx(-116.0)


def test_take_profit_intrabar():
    rows = flat_rows()
    rows[1] = [1.1000, 1.1005, 1.0995, 1.1000]
    rows[2] = [1.1000, 1.1012, 1.0998, 1.1005]
    prices = make_prices(rows)
    signals = make_signals(prices.index, [1, 1, 1, 0, 0, 0], tp=1.1010)
    result = ForexRunner("EURUSD=X").run(prices, signals)

    trade = result.trades[0]
    assert trade.exit_reason == "take_profit"
    assert trade.exit_price == pytest.approx(1.1010 - SLIP)
    assert trade.gross_pnl == pytest.approx(100.0)
    assert trade.net_pnl == pytest.approx(84.0)


def test_gap_through_stop_fills_at_open():
    rows = flat_rows()
    rows[1] = [1.1000, 1.1005, 1.0995, 1.1000]
    rows[2] = [1.0980, 1.0985, 1.0975, 1.0982]
    prices = make_prices(rows)
    signals = make_signals(prices.index, [1, 1, 1, 0, 0, 0], sl=1.0990)
    result = ForexRunner("EURUSD=X").run(prices, signals)

    trade = result.trades[0]
    assert trade.exit_reason == "stop_loss_gap"
    assert trade.exit_price == pytest.approx(1.0980 - SLIP)
    assert trade.gross_pnl == pytest.approx(-200.0)
    assert trade.net_pnl == pytest.approx(-216.0)


def test_same_bar_stop_and_target_prefers_stop():
    rows = flat_rows()
    rows[1] = [1.1000, 1.1012, 1.0988, 1.1000]
    prices = make_prices(rows)
    signals = make_signals(prices.index, [1, 1, 0, 0, 0, 0], sl=1.0990, tp=1.1010)
    result = ForexRunner("EURUSD=X").run(prices, signals)

    trade = result.trades[0]
    assert trade.exit_reason == "stop_loss"
    assert trade.net_pnl == pytest.approx(-116.0)


def test_short_round_trip():
    prices = make_prices(flat_rows())
    signals = make_signals(prices.index, [-1, -1, 0, 0, 0, 0])
    result = ForexRunner("EURUSD=X").run(prices, signals)

    trade = result.trades[0]
    assert trade.direction == -1
    assert trade.entry_price == pytest.approx(1.1000 - SLIP)
    assert trade.exit_price == pytest.approx(1.1000 + SLIP)
    assert trade.net_pnl == pytest.approx(-16.0)


def test_metrics_pf_none_without_losses_or_wins():
    prices = make_prices(flat_rows())
    signals = make_signals(prices.index, [1, 1, 0, 0, 0, 0])
    result = ForexRunner("EURUSD=X").run(prices, signals)

    assert result.metrics["total_trades"] == 1
    assert result.metrics["net_profit_factor"] == 0.0
    assert result.metrics["win_rate"] == 0.0
    assert result.metrics["total_return"] == pytest.approx(-16.0 / 100_000.0)


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("EURUSD=X", "EUR/USD"),
        ("eurusd.vx", "EUR/USD"),
        ("EURUSD", "EUR/USD"),
        ("EUR/USD", "EUR/USD"),
        ("eur-usd", "EUR/USD"),
        ("GBPUSD.FX", "GBP/USD"),
    ],
)
def test_symbol_normalization(raw, expected):
    assert normalize_fx_symbol(raw) == expected


@pytest.mark.parametrize("raw", ["", "EUR", "EUR/US", "EURUSD/GBP", "XXXXXX"])
def test_symbol_normalization_rejects_garbage(raw):
    with pytest.raises(ValueError):
        normalize_fx_symbol(raw)
