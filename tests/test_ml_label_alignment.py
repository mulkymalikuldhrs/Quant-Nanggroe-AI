"""Label/feature alignment for the ML strategy (W18 / T18.5).

``XGBoostAlphaMLStrategy._build_target`` intentionally uses ``shift(-1)``: the
label for bar *t* is the return from *t* to *t+1*.  That is correct supervised
labelling — ``pct_change().shift(-1)`` at row *t* is ``close[t+1]/close[t]-1``,
which is known only after bar *t+1* closes and is never fed back as a feature.

The defect was alignment inside ``train()``: ``frame.iloc[:len(target)]`` paired
bar *i* features with bar *i+1*'s label, so the model learned a one-bar-off
relationship.  These tests pin the correct pairing.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quant_nanggroe.engine.strategies.ml.strategies import XGBoostAlphaMLStrategy


class _Recorder:
    """Captures exactly what train() hands to the model."""

    def __init__(self):
        self.X = None
        self.y = None

    def fit(self, X, y, **kwargs):
        self.X = X.copy()
        self.y = pd.Series(y).copy()

    def build_artifact(self):
        return None

    def save(self, path):  # pragma: no cover - not exercised
        return path


def _data(n=40, seed=3):
    rng = np.random.default_rng(seed)
    close = 100 + np.cumsum(rng.normal(0, 0.5, n))
    return {
        "close": close,
        "high": close + 0.4,
        "low": close - 0.4,
        "volume": rng.integers(1000, 2000, n).astype(float),
    }


@pytest.fixture()
def trained():
    data = _data()
    strat = XGBoostAlphaMLStrategy()
    rec = _Recorder()
    strat.model = rec
    strat.train(data)
    return data, strat, rec


def test_target_at_bar_t_is_return_into_bar_t_plus_one():
    data = _data()
    strat = XGBoostAlphaMLStrategy()
    target = strat._build_target(data)
    close = np.asarray(data["close"])
    # shift(-1) puts the return 0 -> 1 at index 0; the final bar has no label.
    assert target.index[0] == 0
    assert target.iloc[0] == pytest.approx(close[1] / close[0] - 1.0)
    assert target.index[-1] == len(close) - 2


def test_features_and_labels_share_the_same_bar(trained):
    data, _strat, rec = trained
    close = np.asarray(data["close"])
    assert list(rec.X.index) == list(rec.y.index), "X and y must be index-aligned"
    for pos, bar in enumerate(rec.X.index):
        assert rec.X["close"].iloc[pos] == pytest.approx(close[bar])
        expected = close[bar + 1] / close[bar] - 1.0
        assert rec.y.iloc[pos] == pytest.approx(expected), (
            f"row {pos} (bar {bar}) label is not the return into bar {bar + 1}"
        )


def test_last_bar_has_no_label(trained):
    data, _strat, rec = trained
    assert max(rec.y.index) == len(data["close"]) - 2
