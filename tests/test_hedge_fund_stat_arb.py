"""Tests for the hedge_fund_stat_arb strategy.

Covers registration, signal direction on synthetic z-score excursions,
exit logic, position sizing, and risk-check behaviour.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quant_nanggroe.engine.strategies.base import SignalDirection
from quant_nanggroe.engine.strategies.hedge_fund_stat_arb import HedgeFundStatArbStrategy
from quant_nanggroe.engine.strategies.registry import StrategyRegistry


@pytest.fixture
def strategy():
    return HedgeFundStatArbStrategy()


def _make_data(price_a, price_b):
    return {"price_a": pd.Series(price_a), "price_b": pd.Series(price_b)}


# ── Registration ──────────────────────────────────────────────────────


def test_strategy_registers_in_registry():
    assert "hedge_fund_stat_arb" in StrategyRegistry.list_strategies()


def test_strategy_metadata():
    assert HedgeFundStatArbStrategy.name == "hedge_fund_stat_arb"
    assert HedgeFundStatArbStrategy.version == "1.0.0"


# ── Required interface ────────────────────────────────────────────────


def test_required_columns(strategy):
    assert strategy.required_columns() == ["price_a", "price_b"]


def test_warmup_period(strategy):
    """CORRECTION 2026-10-18: the CCI regime rewrite lowered lookback 30 → 14
    (`hedge_fund_stat_arb.py:46`); the evidence was measured through the new
    warmup, so the test follows the code, not the old docstring."""
    assert strategy.warmup_period() == 14


# ── Signal generation ─────────────────────────────────────────────────


def test_insufficient_data_returns_hold(strategy):
    """3 bars < warmup 14 → HOLD."""
    short = np.array([1.10, 1.11, 1.12])
    data = _make_data(short, short * 1.2)
    result = strategy.generate_signal(data)
    assert result.direction == SignalDirection.HOLD
    assert result.confidence == 0.0


def test_long_signal_when_ratio_low(strategy):
    """When price_a/price_b ratio is far below its rolling mean, z is very
    negative → BUY signal."""
    n = 32
    a = np.full(n, 1.10)
    b = np.full(n, 1.30)
    # Last bar: price_a collapses, ratio drops from ~0.846 to ~0.60
    a[-1] = 0.78
    data = _make_data(a, b)
    result = strategy.generate_signal(data)
    assert result.direction == SignalDirection.BUY
    assert result.confidence > 0.0


def test_short_signal_when_ratio_high(strategy):
    """When price_a/price_b ratio is far above its rolling mean, z is very
    positive → SELL signal."""
    n = 32
    a = np.full(n, 1.10)
    b = np.full(n, 1.30)
    # Last bar: price_a surges, ratio rises from ~0.846 to ~1.20
    a[-1] = 1.56
    data = _make_data(a, b)
    result = strategy.generate_signal(data)
    assert result.direction == SignalDirection.SELL
    assert result.confidence > 0.0


def test_hold_when_zscore_within_exit_band(strategy):
    """When z-score is near zero (|z| <= 0.5), the signal is HOLD."""
    n = 32
    a = np.full(n, 1.10)
    b = np.full(n, 1.30)
    data = _make_data(a, b)
    result = strategy.generate_signal(data)
    assert result.direction == SignalDirection.HOLD


def test_signal_contains_expected_fields(strategy):
    """CORRECTION 2026-10-18: generate_signal now returns a StrategySignal
    model (`base.py:58`), not a dict — field access, not key access."""
    n = 32
    a = np.full(n, 1.10)
    b = np.full(n, 1.30)
    data = _make_data(a, b)
    result = strategy.generate_signal(data)
    assert result.strategy_name == "hedge_fund_stat_arb"
    assert result.reasoning != ""
    assert result.stop_loss is not None
    assert result.take_profit is not None


def test_stop_loss_and_take_profit_values(strategy):
    assert strategy.stop_loss_pct == 2.0
    assert strategy.take_profit_pct == 5.0


# ── Position sizing ─────────────────────────────────────────────────────


def test_kelly_size_zero_when_no_signal(strategy):
    assert strategy._kelly_size(0.0) == 0.0
    assert strategy._kelly_size(0.3) == 0.0  # below entry threshold


def test_kelly_size_positive_in_extreme_zone(strategy):
    size = strategy._kelly_size(5.0)  # well beyond z_entry
    assert size > 0.0
    assert size <= strategy.position_size  # capped


# ── Z-score computation ─────────────────────────────────────────────────


def test_compute_zscore_returns_float(strategy):
    n = 32
    a = np.full(n, 1.10)
    b = np.full(n, 1.30)
    ratio = pd.Series(a) / pd.Series(b)
    z = strategy._compute_zscore(ratio)
    assert isinstance(z, float)


# ── Risk check ──────────────────────────────────────────────────────────


def test_risk_check_passes_with_normal_portfolio(strategy):
    portfolio = {"position_size": 0.01}
    assert strategy.risk_check({"signal": "LONG", "confidence": 0.5}, portfolio) is True


def test_risk_check_fails_when_position_exceeds_max(strategy):
    portfolio = {"position_size": 1.5}
    assert strategy.risk_check({"signal": "LONG", "confidence": 0.5}, portfolio) is False


def test_risk_check_fails_when_pnl_breaches_stop(strategy):
    strategy.current_pnl = -250.0  # stop_loss_pct=2 → threshold = 2 * 100 = 200
    portfolio = {"position_size": 0.01}
    assert strategy.risk_check({"signal": "LONG", "confidence": 0.5}, portfolio) is False


def test_check_stop_loss_triggers_on_loss(strategy):
    entry = 1.1000
    current = 1.0750  # ~2.3 % loss
    assert strategy.check_stop_loss(entry, current) is True


def test_check_stop_loss_does_not_trigger_on_small_loss(strategy):
    entry = 1.1000
    current = 1.0950  # ~0.5 % loss
    assert strategy.check_stop_loss(entry, current) is False


def test_check_take_profit_triggers_on_gain(strategy):
    entry = 1.1000
    current = 1.1580  # ~5.3 % gain
    assert strategy.check_take_profit(entry, current) is True


def test_check_take_profit_does_not_trigger_on_small_gain(strategy):
    entry = 1.1000
    current = 1.1100  # ~0.9 % gain
    assert strategy.check_take_profit(entry, current) is False
