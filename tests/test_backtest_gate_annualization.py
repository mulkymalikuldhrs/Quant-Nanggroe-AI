"""Regression: the gate must annualize with the interval it was actually given.

The v1-v3 evaluator used the M15 constant (35040 bars/year) for every run, so
the 1h gate overstated every Sharpe by sqrt(4) = 2 and the report labelled a
BTC-USD cache as EURUSD=X. Both defects changed an admission verdict, so both
get a test that fails on the old behavior.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "backtest_gate_all.py"

spec = importlib.util.spec_from_file_location("backtest_gate_all_under_test", SCRIPT)
gate = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(gate)


def test_market_config_uses_interval_annualization():
    assert gate.market_config("15m", "eurusd_m15_cache.csv")[0] == 35040
    assert gate.market_config("1h", "BTC-USD_1h.tradeable.csv")[0] == 8760


def test_market_config_infers_symbol_from_cache_name():
    _, symbol = gate.market_config("1h", "BTC-USD_1h.tradeable.csv")
    assert symbol == "BTC-USD"
    _, symbol = gate.market_config("15m", "eurusd_m15_cache.csv")
    assert symbol == "EURUSD"


def test_market_config_explicit_symbol_wins():
    _, symbol = gate.market_config("1h", "BTC-USD_1h.tradeable.csv", "BTCUSD")
    assert symbol == "BTCUSD"


def test_market_config_rejects_unknown_interval():
    with pytest.raises(ValueError, match="GATE_INTERVAL_UNSUPPORTED"):
        gate.market_config("7m", "BTC-USD_1h.tradeable.csv")


def test_fold_sharpe_scales_with_annualization(monkeypatch):
    rng = np.random.default_rng(7)
    returns = rng.normal(0.0002, 0.01, 200)
    eq = 100.0 * np.cumprod(1.0 + returns)

    monkeypatch.setattr(gate, "ANN", gate.BARS_PER_YEAR["1h"])
    _, sharpe_1h, _ = gate.fold_metrics(eq)
    monkeypatch.setattr(gate, "ANN", gate.BARS_PER_YEAR["15m"])
    _, sharpe_15m, _ = gate.fold_metrics(eq)

    assert sharpe_1h != 0.0
    # fold_metrics rounds each Sharpe to 3 decimals, so allow that quantization.
    assert sharpe_15m / sharpe_1h == pytest.approx(2.0, rel=1e-3)
