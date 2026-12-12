"""The gate must not fill a close-based signal at that same bar's close.

Every strategy in the canonical registry marks its signal on the bar whose
close it just read (``animus`` anchors ``entry`` at ``close[i]``;
``StrategySignal`` is built from a window ending at ``i``). Evaluator v1-v4
executed those entries at ``close[i]``, a price that is only known once the bar
has already closed, so every measured Sharpe was optimistic. v5 executes at the
next bar's ``open``. These tests fail on the same-bar convention.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "backtest_gate_all.py"

_spec = importlib.util.spec_from_file_location("backtest_gate_all_under_test", SCRIPT)
gate = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(gate)


def test_entry_fills_at_next_open_not_signal_close():
    # Flat closes; the only difference between the two runs is bar 3's open.
    close = np.array([100.0, 100.0, 100.0, 100.0, 100.0])
    good_open = np.array([100.0, 100.0, 100.0, 50.0, 100.0])
    flat_open = np.array([100.0, 100.0, 100.0, 100.0, 100.0])
    entries = np.array([0.0, 0.0, 1.0, 0.0, 0.0])

    eq_gap, trades_gap = gate.backtest(close, entries, None, None, open_=good_open, cost_bps=0.0)
    eq_flat, trades_flat = gate.backtest(close, entries, None, None, open_=flat_open, cost_bps=0.0)

    assert trades_gap == trades_flat == 1
    # Filled at 50 and marked at 100 -> +100 %; a same-bar fill at close[2]=100
    # would leave both runs flat and indistinguishable.
    assert eq_gap[-1] == pytest.approx(2000.0, rel=1e-9)
    assert eq_flat[-1] == pytest.approx(1000.0, rel=1e-9)


def test_signal_on_the_final_bar_cannot_be_filled():
    close = np.array([100.0] * 6)
    entries = np.zeros(6)
    entries[-1] = 1.0

    eq, trades = gate.backtest(close, entries, None, None, open_=close, cost_bps=0.0)

    assert trades == 0
    assert eq[-1] == pytest.approx(1000.0, rel=1e-12)


def test_stop_levels_travel_with_the_delayed_decision():
    # Decision at bar 2 carries stop 95, filled at bar 3 open 100; bar 4 closes
    # through the stop, so the exit is at 95 (-5 %), not at the signal bar's 90.
    close = np.array([100.0, 100.0, 100.0, 100.0, 90.0])
    open_ = np.array([100.0, 100.0, 100.0, 100.0, 100.0])
    entries = np.array([0.0, 0.0, 1.0, 0.0, 0.0])
    sl = np.array([np.nan, np.nan, 95.0, np.nan, np.nan])

    eq, trades = gate.backtest(close, entries, sl, None, open_=open_, cost_bps=0.0)

    assert trades == 1
    assert eq[-1] == pytest.approx(950.0, rel=1e-9)
