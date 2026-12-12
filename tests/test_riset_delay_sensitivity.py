"""Acceptance tests for X-R1 delay-sensitivity diagnostic."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from scripts.riset_delay_sensitivity import (
    DEFAULT_CONTRACT,
    classify,
    evaluate,
    load_bars,
    load_contract,
    momentum_signal,
    shuffled_bars,
    simulate_trades,
)

REPO = Path(__file__).resolve().parent.parent
DATA = REPO / "data" / "cached_ohlcv" / "BTC-USD_1d.tradeable.5y.csv"


def _bars(close: np.ndarray) -> pd.DataFrame:
    index = pd.date_range("2020-01-01", periods=len(close), freq="D")
    return pd.DataFrame(
        {
            "open": close,
            "high": close,
            "low": close,
            "close": close,
            "volume": np.full(len(close), 1_000.0),
        },
        index=index,
    )


def _contract(grid: list[int], lookback: int = 5, holding: int = 2) -> dict:
    return {
        "task": "X-R1",
        "data": {"path": "synthetic", "sha256": "0" * 64, "rows": 30},
        "signal": {"lookback_bars": lookback, "holding_bars": holding},
        "delay": {"grid_bars": grid},
        "costs": {"total_rate_per_side": 0.0003},
        "flatness_criteria": {
            "early_delay_max_bars": 5,
            "supported_max_abs_early_delta": 0.10,
            "supported_min_spearman": -0.50,
            "falsified_max_spearman": -0.80,
            "falsified_min_drop": 0.30,
        },
        "negative_control": {"method": "shuffle"},
    }


def test_contract_is_preregistered_and_frozen():
    contract = load_contract(DEFAULT_CONTRACT)
    assert contract["delay"]["grid_bars"] == [0, 1, 2, 3, 5, 7, 10, 15, 20]
    assert contract["signal"]["lookback_bars"] == 20
    assert contract["signal"]["holding_bars"] == 5
    assert contract["costs"]["total_rate_per_side"] == pytest.approx(0.0003)
    assert contract["negative_control"]["failure_action"].startswith("block the report")
    assert contract["capital_status"] == "NO-GO"


def test_delay_shifts_entry_and_exit_without_lookahead():
    close = np.linspace(100.0, 140.0, 30)
    signal = momentum_signal(close, lookback=5)
    # The signal at bar 5 is already true, so delay 0 must enter at bar 6.
    assert signal[5]
    _, trades0 = simulate_trades(close, close, signal, delay=0, holding=2, cost_rate=0.0)
    _, trades2 = simulate_trades(close, close, signal, delay=2, holding=2, cost_rate=0.0)
    assert trades0[0]["signal_index"] == 5
    assert trades0[0]["entry_index"] == 6
    assert trades0[0]["exit_index"] == 7
    assert trades2[0]["signal_index"] == 5
    assert trades2[0]["entry_index"] == 8
    assert trades2[0]["exit_index"] == 9


def test_signal_does_not_read_future_bars():
    close = np.linspace(100.0, 140.0, 30)
    baseline = momentum_signal(close, lookback=5)
    changed = close.copy()
    changed[20:] = 1.0
    perturbed = momentum_signal(changed, lookback=5)
    assert np.array_equal(baseline[:20], perturbed[:20])
    assert not np.array_equal(baseline[20:], perturbed[20:])


def test_costs_reduce_net_return():
    close = np.linspace(100.0, 140.0, 30)
    signal = momentum_signal(close, lookback=5)
    _, free = simulate_trades(close, close, signal, delay=0, holding=2, cost_rate=0.0)
    _, charged = simulate_trades(close, close, signal, delay=0, holding=2, cost_rate=0.01)
    assert charged[0]["net_return"] < free[0]["net_return"]


def test_shuffled_control_is_deterministic_and_preserves_close_first_bar():
    close = np.linspace(100.0, 140.0, 50)
    bars = _bars(close)
    first = shuffled_bars(bars, seed=7)
    second = shuffled_bars(bars, seed=7)
    assert first.equals(second)
    assert first["close"].iloc[0] == pytest.approx(close[0])
    assert not np.allclose(first["close"].to_numpy(), close)


def test_all_grid_points_are_reported_and_control_passes_on_real_data():
    contract = load_contract(DEFAULT_CONTRACT)
    bars = load_bars(DATA)
    result = evaluate(bars, contract, n_boot=100)
    assert [r["delay_bars"] for r in result["results"]] == contract["delay"]["grid_bars"]
    assert [r["delay_bars"] for r in result["negative_control"]["results"]] == contract["delay"]["grid_bars"]
    assert result["negative_control"]["pass"], result["negative_control"]["classification"]
    assert result["overall_verdict"] in {"SUPPORTED", "FALSIFIED", "INCONCLUSIVE"}


def test_monotone_decay_is_detected_by_the_falsifier():
    contract = _contract([0, 1, 2, 3, 5, 7, 10, 15, 20])
    fake = [
        {"delay_bars": d, "sharpe_ratio": s}
        for d, s in zip(
            contract["delay"]["grid_bars"],
            [1.0, 0.95, 0.9, 0.85, 0.8, 0.7, 0.6, 0.4, 0.2],
        )
    ]
    verdict = classify(fake, contract)
    assert verdict["verdict"] == "FALSIFIED"


def test_evaluate_reports_every_requested_delay_on_synthetic_data():
    close = np.linspace(100.0, 140.0, 40)
    bars = _bars(close)
    contract = _contract([0, 1, 2])
    result = evaluate(bars, contract, n_boot=10)
    assert [r["delay_bars"] for r in result["results"]] == [0, 1, 2]
    assert len(result["negative_control"]["results"]) == 3
    assert result["benchmark"]["label"] == "buy_and_hold"
