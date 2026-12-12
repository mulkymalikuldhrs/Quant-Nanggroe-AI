"""Regression: synthetic walk-forward output must never pass as evidence.

`scripts/walkforward_runner.py` defaulted to `synthetic=True`, so a plain call
generated fabricated OHLC and fabricated returns. Those returns were drawn from
`np.random.default_rng(hash(str(direction)))` -- they depend only on whether the
signal said BUY or SELL, and reproduce identically on every run. Verified before
the fix: 'BUY' -> 0.1477 every time, 'SELL' -> -0.5719.

This is a fabricated-evidence generator sitting next to a money gate. These
tests assert the observable contract: synthetic is opt-in, its output is
labelled, and the real-data path imports cleanly.
"""
import inspect
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import walkforward_runner as wfr  # noqa: E402


class _Buy:
    direction = "BUY"


def test_synthetic_is_not_the_default():
    """A plain call must not fabricate."""
    assert inspect.signature(wfr.run_walkforward_campaign).parameters[
        "synthetic"
    ].default is False


def test_metrics_follow_the_price_series_not_a_seed():
    """BUY on a rising series must profit; SELL must lose. Same bars."""
    df = pd.DataFrame({"close": np.linspace(100.0, 120.0, 300)})

    class _Sell:
        direction = "SELL"

    bought = wfr._compute_sharpe_from_signal(_Buy(), df)
    sold = wfr._compute_sharpe_from_signal(_Sell(), df)
    assert bought["EVIDENCE"] == "MEASURED"
    assert bought["total_return"] > 0.19  # ~+20% minus one round trip
    assert sold["total_return"] < 0
    assert bought["sharpe"] != sold["sharpe"]


def test_same_inputs_are_deterministic():
    """Determinism is arithmetic now, not a hash-seeded normal draw."""
    df = pd.DataFrame({"close": np.linspace(100.0, 120.0, 300)})
    a = wfr._compute_sharpe_from_signal(_Buy(), df)
    b = wfr._compute_sharpe_from_signal(_Buy(), df)
    assert a["sharpe"] == b["sharpe"]
    assert a["total_return"] == pytest.approx(b["total_return"])


def test_synthetic_campaign_never_touches_the_persistent_registry(monkeypatch):
    """`synthetic=True` must not write fabricated rows to the WF registry."""

    class _FakeStrategy:
        name = "unit_fake"
        description = ""
        _default_parameters = {}

        def __init__(self, parameters=None):
            self.parameters = parameters

        def generate_signal(self, data):
            return _Buy()

    class _RegistrySpy:
        def __init__(self, *args, **kwargs):
            raise AssertionError("synthetic campaign instantiated the persistent registry")

    monkeypatch.setattr(wfr.LiveRegistry, "list_strategies", classmethod(lambda cls: ["unit_fake"]))
    monkeypatch.setattr(wfr.LiveRegistry, "get", classmethod(lambda cls, name: _FakeStrategy))
    monkeypatch.setattr(wfr, "WalkforwardRegistry", _RegistrySpy)

    out = wfr.run_walkforward_campaign(synthetic=True, max_strategies=1)
    assert out["status"] == "COMPLETE"
    assert out["evidence"] == "SYNTHETIC"


def test_wf_validation_import_resolves():
    """G-47: the only real-data WF producer died on ExecutionModel."""
    from quant_nanggroe.engine.backtest.execution import (
        ExecutionConfig,
        ExecutionSimulator,
    )

    sim = ExecutionSimulator(ExecutionConfig(market="valetax"))
    # Slippage is adverse on a buy: the fill must be worse than the price.
    assert sim.apply_slippage(100.0, 1) > 100.0
    assert sim.apply_slippage(100.0, -1) < 100.0


def test_wf_validation_uses_the_existing_class():
    """Guard the rename: the script must not reintroduce ExecutionModel."""
    src = (REPO / "scripts" / "run_wf_validation.py").read_text(encoding="utf-8")
    assert "ExecutionModel(" not in src
    assert "ExecutionSimulator" in src


def test_real_data_loader_does_not_fall_back_to_synthetic(tmp_path, monkeypatch):
    """The loader must be able to RETURN None, or the NO_REAL_DATA guard is dead.

    `_load_market_data` used to end in `return generate_synthetic_ohlc()`
    unconditionally, so it could never return None and the NO_REAL_DATA guard
    in run_walkforward_campaign could never fire. A plain campaign call then
    fabricated 1000 bars while reporting itself as "live". Relocate the cache
    to an empty tmp_path and require None -- never a DataFrame.
    """
    monkeypatch.setattr(wfr, "CACHE_DIR", tmp_path)
    out = wfr._load_market_data()
    assert out is None, (
        "loader fabricated data instead of returning None \u2014 the "
        "NO_REAL_DATA guard is unreachable again"
    )


def test_real_data_loader_rejects_a_cache_missing_ohlcv_columns(tmp_path, monkeypatch):
    """A file present but unusable must NOT be counted as real data.

    Reads the "measured, and measured to be nothing" rule: a CSV with only
    date+close is not OHLCV. Accepting it would manufacture a window count
    from a frame with no high/low/volume.
    """
    (tmp_path / "BROKEN-USD_1d.csv").write_text(
        "date,close\n2024-01-01,100.0\n", encoding="utf-8"
    )
    monkeypatch.setattr(wfr, "CACHE_DIR", tmp_path)
    assert wfr._load_market_data() is None


def test_real_data_loader_reads_the_cached_ohlcv():
    """The real path must actually return real bars, not None either."""
    out = wfr._load_market_data()
    if out is None:
        pytest.skip("no OHLCV cache present in this checkout")
    assert isinstance(out, pd.DataFrame)
    assert not out.empty
    # create_walkforward_windows calls data.index[i].date(), so the index MUST
    # be a DatetimeIndex. A plain RangeIndex measures nothing and fails late.
    assert isinstance(out.index, pd.DatetimeIndex)
    assert {"open", "high", "low", "close", "volume"}.issubset(out.columns)
    # Real bars are ordered by time. Unordered rows silently produce a
    # "backtest" that measures nothing.
    assert out.index.is_monotonic_increasing


@pytest.mark.parametrize("path", [
    "quant_nanggroe/engine/strategy_allocation.py",
    "quant_nanggroe/engine/transaction_costs.py",
])
def test_edited_modules_parse(path):
    import ast

    ast.parse((REPO / path).read_text(encoding="utf-8"))