"""The strategy gate must refuse unusable data and unmeasurable samples.

Measured 2026-12-10: ``results/eurusd_m15_cache.csv`` carried ``volume = 0``
on every bar, seven volume-dependent strategies reported ``no_trades`` from
that defect, four strategies with 1-19 entries reported PASS, and no cost was
charged. These tests pin the three refusals.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "backtest_gate_all.py"

_spec = importlib.util.spec_from_file_location("backtest_gate_all_under_test", SCRIPT)
gate = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(gate)


def _frame(volume) -> pd.DataFrame:
    index = pd.date_range("2026-01-01", periods=len(volume), freq="15min")
    close = np.linspace(1.10, 1.11, len(volume))
    return pd.DataFrame(
        {"open": close, "high": close, "low": close, "close": close, "volume": volume},
        index=index,
    )


def test_zero_volume_cache_is_refused():
    with pytest.raises(RuntimeError, match="GATE_DATA_UNUSABLE"):
        gate._require_usable_volume(_frame([0] * 50))


def test_missing_volume_column_is_refused():
    frame = _frame([1] * 10).drop(columns=["volume"])
    with pytest.raises(RuntimeError, match="no volume column"):
        gate._require_usable_volume(frame)


def test_real_volume_passes_the_data_guard():
    gate._require_usable_volume(_frame([100, 120, 90]))


def test_costs_reduce_equity_against_a_gross_run():
    close = np.array([1.0, 1.1, 1.2, 1.1, 1.0])
    entries = np.array([1.0, 0.0, -1.0, 0.0, 0.0])

    gross, gross_trades = gate.backtest(close, entries, None, None, open_=close, cost_bps=0.0)
    net, net_trades = gate.backtest(close, entries, None, None, open_=close, cost_bps=25.0)

    assert gross_trades == net_trades == 2
    assert net[-1] < gross[-1]


def test_too_few_closed_trades_cannot_pass(monkeypatch):
    frame = _frame([100] * 40)
    enter = np.zeros(len(frame))
    enter[0] = 1.0
    enter[1] = -1.0
    monkeypatch.setattr(gate, "build_entries_df", lambda strat, df: (enter, None, None))

    record = gate.evaluate(
        "one_round_trip", object(), frame, 5.0, cost_bps=0.0, min_trades=2
    )

    assert record["trades"] == 2
    assert record["status"] == "ok"

    record = gate.evaluate(
        "one_round_trip", object(), frame, 5.0, cost_bps=0.0, min_trades=3
    )
    assert record["status"] == "insufficient_trades"
    assert record["pass"] is False


class _DictVocabularyStrategy:
    """Legacy BaseStrategy payload: {"signal": "LONG_REVERT"}."""

    def generate_signal(self, data):
        if hasattr(data, "columns"):
            raise TypeError("legacy strategies take a dict")
        return {"signal": "LONG_REVERT", "confidence": 0.8}


def test_dict_vocabulary_and_dict_payload_are_read_as_entries():
    frame = _frame([100] * 30)
    entries, _, _, complete = gate.build_entries_signal(
        _DictVocabularyStrategy(), frame, deadline=float("inf")
    )

    assert (entries > 0).sum() == 30
    assert complete is True


def test_expired_per_strategy_budget_is_not_reported_as_no_trades():
    class _SignalOnly:
        def generate_signal(self, data):
            raise AssertionError("must not be called past the deadline")

    frame = _frame([100] * 30)
    record = gate.evaluate("slow", _SignalOnly(), frame, budget_per=-1.0)

    assert record["status"] == "budget_limited"
    assert "budget" in record["detail"]
