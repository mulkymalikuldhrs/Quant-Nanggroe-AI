"""Behaviour tests for ``scripts/momentum_sweep.py``.

T4.4 fixes two defects: the entry timestamp was recorded at the start of the
lookback window instead of the fill bar, and the sweep needs costs and an
explicit paper tag. These tests use a hand-built frame so the fill bar is
known exactly.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "momentum_sweep.py"


def _load():
    spec = importlib.util.spec_from_file_location("momentum_sweep", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _frame() -> pd.DataFrame:
    dates = pd.date_range("2026-01-01", periods=6, freq="D")
    close = [100.0, 101.0, 102.0, 103.0, 104.0, 90.0]
    return pd.DataFrame(
        {
            "date": dates,
            "open": close,
            "high": [c * 1.1 for c in close],
            "low": [c * 0.9 for c in close],
            "close": close,
            "volume": [1000.0] * len(close),
        }
    )


def test_entry_time_is_the_fill_bar_not_the_lookback_start():
    mod = _load()
    df = _frame()

    trades = mod.generate_trades(
        df,
        lookback=2,
        entry_threshold=0.01,
        exit_threshold=0.01,
        stop_loss=0.5,
        take_profit=0.01,
    )

    assert trades
    trade = trades[0]
    assert trade.entry_price == 102.0
    assert trade.entry_time == str(df["date"].values[2])
    assert trade.entry_time != str(df["date"].values[0])
    assert trade.exit_time == str(df["date"].values[3])


def test_slippage_is_a_per_leg_cost_not_a_fraction_of_the_price_move():
    mod = _load()
    raw = mod.generate_trades(
        _frame(),
        lookback=2,
        entry_threshold=0.01,
        exit_threshold=0.01,
        stop_loss=0.5,
        take_profit=0.01,
    )[0]
    trade = mod._apply_costs([raw])[0]

    # Gross is the raw price move; slippage is charged on both legs.
    assert trade.gross_pnl == pytest.approx(trade.exit_price - trade.entry_price)
    rate = mod.SLIP_BPS / 10000.0
    assert trade.slippage == pytest.approx(
        trade.entry_price * rate + trade.exit_price * rate
    )
    assert trade.net_pnl == pytest.approx(
        trade.gross_pnl - trade.slippage - trade.commission
    )
    # A 1% move must not be charged only 0.01% of notional.
    assert trade.slippage > trade.gross_pnl * 0.001


def test_commission_is_charged_on_both_legs():
    mod = _load()
    raw = mod.generate_trades(
        _frame(),
        lookback=2,
        entry_threshold=0.01,
        exit_threshold=0.01,
        stop_loss=0.5,
        take_profit=0.01,
    )[0]
    trade = mod._apply_costs([raw])[0]

    expected = (trade.entry_price + trade.exit_price) * mod.COST_RATE
    assert trade.commission == pytest.approx(expected)


def test_paper_trades_carry_no_oos_tag():
    mod = _load()
    raw = mod.generate_trades(
        _frame(),
        lookback=2,
        entry_threshold=0.01,
        exit_threshold=0.01,
        stop_loss=0.5,
        take_profit=0.01,
    )
    costed = mod._apply_costs(raw)

    assert costed
    for trade in costed:
        assert "paper" in trade.tags
        assert "oos" not in trade.tags
        assert trade.commission > 0.0
        assert trade.slippage > 0.0
        assert trade.net_pnl == pytest.approx(
            trade.gross_pnl - trade.slippage - trade.commission
        )


def test_metrics_reports_net_and_gross_separately():
    mod = _load()
    raw = mod.generate_trades(
        _frame(),
        lookback=2,
        entry_threshold=0.01,
        exit_threshold=0.01,
        stop_loss=0.5,
        take_profit=0.01,
    )
    costed = mod._apply_costs(raw)
    metrics = mod._metrics(costed)

    assert metrics["oos_trades"] == len(costed)
    assert metrics["net_pnl"] == pytest.approx(sum(t.net_pnl for t in costed))
    assert metrics["gross_profit_factor"] >= 0.0


def test_position_still_open_at_end_is_closed_at_last_bar():
    mod = _load()
    dates = pd.date_range("2026-02-01", periods=4, freq="D")
    close = [100.0, 101.0, 102.0, 103.0]
    df = pd.DataFrame(
        {
            "date": dates,
            "open": close,
            "high": close,
            "low": close,
            "close": close,
            "volume": [1000.0] * len(close),
        }
    )

    trades = mod.generate_trades(
        df,
        lookback=2,
        entry_threshold=0.01,
        exit_threshold=-1.0,
        stop_loss=0.9,
        take_profit=10.0,
    )

    assert len(trades) == 1
    trade = trades[0]
    assert trade.exit_reason == "EOD"
    assert trade.exit_price == 103.0
    assert trade.exit_time == str(dates.values[-1])
    assert trade.entry_price == 102.0
