"""F-04: the OOS producer must not fill a signal on the bar that produced it."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pandas as pd

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build_oos_evidence_v2.py"


def _producer():
    spec = importlib.util.spec_from_file_location("oos_v2", _SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _gap_frame():
    prices = [100.0] * 5 + [110.0] * 5
    return pd.DataFrame({
        "open": prices,
        "high": prices,
        "low": prices,
        "close": prices,
    })


def test_a_signal_on_a_gap_bar_enters_at_the_next_open():
    mod = _producer()
    signals = ["HOLD"] * 4 + ["BUY"] + ["HOLD"] * 4 + ["SELL"]

    trades = mod.simulate(_gap_frame(), signals, "x", start=4, end=10, warm=4)

    assert len(trades) == 1
    trade = trades[0]
    assert trade["entry_bar"] == 5, "filled on the signal bar itself"
    assert trade["entry_price"] == 110.0, "signal bar close was used as the fill"
    assert trade["net_pnl"] < 0, "gap edge was captured for free"

