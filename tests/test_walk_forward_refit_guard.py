"""The default walk-forward path must refuse pre-computed full-series signals.

``BacktestEngine.run_walk_forward`` used to slice a signal frame generated once
over the whole series into folds. For any strategy with a trainable model, those
signals were produced using data from the test fold, so the "out-of-sample"
result leaked the future. The default now refuses unless the caller either
supplies ``strategy_class`` (per-fold re-fit) or explicitly opts into the legacy
pre-computed path.
"""

from __future__ import annotations

import pandas as pd
import pytest

from quant_nanggroe.engine.backtest.engine import BacktestEngine


def _frame() -> pd.DataFrame:
    idx = pd.date_range("2026-01-01", periods=20, freq="D")
    return pd.DataFrame({"close": [100.0 + i for i in range(20)]}, index=idx)


def test_precomputed_signals_are_refused_by_default():
    engine = BacktestEngine()
    prices = _frame()
    signals = prices[["close"]].copy()

    with pytest.raises(ValueError, match="strategy_class"):
        engine.run_walk_forward(prices=prices, signals=signals)


def test_explicit_opt_in_still_allows_a_stateless_baseline(monkeypatch):
    engine = BacktestEngine()
    prices = _frame()
    signals = prices[["close"]].copy()

    captured = {}

    class _FakeAnalyzer:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        def analyze(self, *args, **kwargs):
            return {"mode": "fake"}

    import quant_nanggroe.engine.backtest.walk_forward as wf

    monkeypatch.setattr(wf, "WalkForwardAnalyzer", _FakeAnalyzer)

    result = engine.run_walk_forward(
        prices=prices,
        signals=signals,
        force_precomputed=True,
    )

    assert result == {"mode": "fake"}
    assert captured["force_precomputed"] is True
