"""Backtest trades are round-trips, and their costs are the costs charged.

Three defects motivated this file:

* `Portfolio.open_position()` returned a synthetic `TradeRecord`, which the
  engine appended to `all_trades`. One round-trip became two trades, and the
  entry commission was counted twice in trade analytics.
* The forced end-of-backtest close used the raw last price and recorded the
  exit commission on the record without deducting it from cash. The equity
  curve was also recorded before that close, so it described a book that was
  still open.
* `BaselineSpec` advertised 0.001 / 5 bps while the simulator applied the
  crypto defaults 0.002 / 10 bps, because those values were indistinguishable
  from the generic execution defaults.
"""
from __future__ import annotations

import math

import pandas as pd
import pytest

from quant_nanggroe.engine.backtest.baseline import BaselineSpec
from quant_nanggroe.engine.backtest.engine import (
    BacktestConfig,
    BacktestEngine,
    MarketType,
)


def _engine() -> BacktestEngine:
    return BacktestEngine(
        BacktestConfig(
            initial_capital=100_000.0,
            market=MarketType.EQUITY,
            commission_rate=0.001,
            slippage_bps=5.0,
            max_positions=1,
            short_enabled=False,
        )
    )


def _half_capital(target_weight: float, equity: float, price: float) -> float:
    return 0.5 * equity / price


def _prices(values: list[float]) -> pd.DataFrame:
    idx = pd.date_range("2024-01-01", periods=len(values), freq="D")
    return pd.DataFrame({"close": values}, index=idx)


def test_one_round_trip_is_one_trade():
    prices = _prices([100.0, 101.0, 102.0, 103.0])
    signals = pd.DataFrame({"close": [1.0, 1.0, 0.0, 0.0]}, index=prices.index)

    result = _engine().run(prices, signals, position_sizer=_half_capital)

    assert len(result["trades"]) == 1, [t.exit_reason for t in result["trades"]]
    trade = result["trades"][0]
    assert trade.exit_reason == "signal"
    assert trade.commission > 0.0


def test_forced_close_charges_costs_and_lands_in_the_equity_curve():
    prices = _prices([100.0, 101.0, 102.0, 103.0])
    signals = pd.DataFrame({"close": [1.0, 1.0, 1.0, 1.0]}, index=prices.index)

    result = _engine().run(prices, signals, position_sizer=_half_capital)

    assert len(result["trades"]) == 1
    trade = result["trades"][0]
    assert trade.exit_reason == "end_of_backtest"

    net_pnl = trade.pnl - trade.commission
    expected = 100_000.0 + net_pnl
    assert math.isclose(result["final_equity"], expected, rel_tol=0, abs_tol=1e-6), (
        f"final_equity={result['final_equity']} but net of costs={expected}"
    )
    assert math.isclose(result["equity_curve"].iloc[-1], result["final_equity"], rel_tol=0, abs_tol=1e-9)
    # Slippage on the exit must make the realized price worse than the raw close.
    assert trade.exit_price < prices["close"].iloc[-1]


def test_baseline_spec_costs_are_the_costs_applied():
    spec = BaselineSpec(fast=5, slow=20)
    sim = BacktestEngine(spec.config()).execution

    assert math.isclose(sim.commission_rate, spec.commission_rate)
    assert math.isclose(sim.slippage_bps, spec.slippage_bps)
    assert spec.to_dict()["commission_rate"] == spec.commission_rate


def test_baseline_spec_refuses_costs_the_simulator_would_replace():
    # 0.001 / 5 is the generic default, which the crypto market table
    # overwrites. A pre-registered spec must not lie about its costs.
    with pytest.raises(ValueError, match="would be overridden"):
        BaselineSpec(commission_rate=0.001).config()
