"""A feature that changes when future data arrives is a look-ahead.

Look-ahead bias is not detectable by reading a number. Every statistic below
was computed correctly over the data it was given; the defect is that the data
included bars that had not happened yet when the row's decision was taken.

So the tests here assert a PROPERTY rather than a value:

    computing row i with only bars 0..i must give the same answer as
    computing row i with the whole series

That is the operational meaning of causality, and it is the only assertion that
distinguishes a causal transform from a leaking one. A test that pins the
output of the buggy version would have passed against the bug.

Both defects here were found by exactly this reasoning: two modules doing the
same job, one correct and one not.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quant_nanggroe.engine.factors.pipeline import CombineMethod, FactorPipeline
from quant_nanggroe.engine.models.feature_store import FeatureStore


def _rising(n=200):
    """A monotonically rising series -- the shape that exposes a temporal
    statistic most sharply, because the future mean differs most from the past
    mean at the start."""
    return pd.DataFrame({"x": np.arange(1.0, n + 1.0)})


# ── feature_store._normalize ─────────────────────────────────────────────

def test_normalize_row_does_not_change_when_future_data_arrives():
    series = _rising(200)
    full = FeatureStore._normalize(series)
    for cut in (100, 150):
        partial = FeatureStore._normalize(series.iloc[:cut])
        common = partial.index.intersection(full.index)
        # The last row of the partial frame is the one with the most history
        # available at the time, so it is the strongest test.
        last = common[-1]
        assert np.isclose(partial.loc[last, "x"], full.loc[last, "x"], equal_nan=True), (
            f"row {last} was renormalized when later bars arrived -- the "
            f"transform is using the whole sample, not the past"
        )


def test_normalize_row_is_independent_of_the_series_length():
    """The decisive check: the same bar, normalized in a short series and a
    long one, must agree. Whole-sample normalization fails this by
    construction -- on a 200-bar rising series the first row reads -1.7062
    over 100 bars and -1.7191 over 200."""
    series = _rising(200)
    a = FeatureStore._normalize(series.iloc[:60])
    b = FeatureStore._normalize(series)
    for i in (5, 20, 55):
        assert np.isclose(a["x"].iloc[i], b["x"].iloc[i], equal_nan=True), (
            f"bar {i} changed when the series was extended -- future leakage"
        )


def test_normalize_first_row_has_no_defined_spread():
    """One observation has no standard deviation. Inventing one would be a
    value the model could not have computed live, so it stays NaN and the
    caller drops it -- `prepare_training_data` already does."""
    out = FeatureStore._normalize(_rising(50))
    assert pd.isna(out["x"].iloc[0])


def test_normalize_still_standardises_a_stationary_series():
    """A guard against 'fixing' causality by breaking normalisation: over a
    long stationary series, later rows must still land near zero mean."""
    rng = np.random.default_rng(0)
    df = pd.DataFrame({"x": rng.normal(0.0, 1.0, 5000)})
    out = FeatureStore._normalize(df).dropna()
    assert abs(float(out["x"].mean())) < 0.05
    assert 0.9 < float(out["x"].std()) < 1.1


# ── factors/pipeline ZSCORE_AVERAGE ──────────────────────────────────────

def _panel(n=6):
    """A dict of Series, which is what `combine_signals` takes.

    The factors must NOT move together: a cross-sectional z-score divides by
    the spread ACROSS factors within a row, so two identical columns give a
    zero spread and an all-NaN result. That is the correct answer for
    degenerate input, and it is why the fixtures below are built to disagree.
    """
    idx = pd.date_range("2026-01-01", periods=n, freq="D")
    rng = np.random.default_rng(7)
    a = np.cumsum(rng.normal(0.0, 1.0, n)) + 10.0
    b = np.cumsum(rng.normal(0.0, 1.0, n)) + 5.0
    c = np.cumsum(rng.normal(0.0, 1.0, n)) - 3.0
    return {
        "A": pd.Series(a, index=idx),
        "B": pd.Series(b, index=idx),
        "C": pd.Series(c, index=idx),
    }


def test_zscore_average_is_cross_sectional_not_temporal():
    """`signal_df.mean()` with no axis averages DOWN the time axis -- one mean
    per column computed from every bar in the sample -- so an early row is
    z-scored using bars that had not happened. The other branches of
    `combine_signals` all use axis=1; only ZSCORE_AVERAGE did not.

    Cross-sectional z-scoring centres each ROW on itself, so the combined
    signal at a row is the average of that row's factor z-scores, and the
    factors' own dispersion is what it is divided by. A temporal mean would
    instead leave a drift across rows proportional to each factor's trend.
    """
    out = FactorPipeline().combine_signals(
        _panel(6), method=CombineMethod.ZSCORE_AVERAGE
    )
    # With three disagreeing factors the combined z-score is small and bounded:
    # it cannot exceed sqrt(n_factors) in magnitude for centred input.
    finite = out.dropna()
    assert len(finite) == 6, "every row must be computable with cross-sectional stats"
    assert float(finite.abs().max()) < 2.0, (
        f"magnitude {float(finite.abs().max()):.3f} is too large for a mean of "
        f"three cross-sectional z-scores -- a temporal mean leaked in"
    )


def test_zscore_average_ignores_bars_after_the_row():
    """The decisive causality property: extending the sample with future bars
    must not change an early row. A temporal mean fails this by construction."""
    early = _panel(6)
    full = _panel(12)
    pipe = FactorPipeline()
    a = pipe.combine_signals(early, method=CombineMethod.ZSCORE_AVERAGE)
    b = pipe.combine_signals(full, method=CombineMethod.ZSCORE_AVERAGE)
    for i in range(6):
        assert np.isclose(a.iloc[i], b.iloc[i], equal_nan=True), (
            f"row {i} changed when later bars were added -- future leakage"
        )


def test_zscore_average_of_a_constant_column_is_nan_not_inf():
    """A zero spread across factors must yield NaN, never an infinite signal
    that would then be traded on."""
    idx = pd.date_range("2026-01-01", periods=4, freq="D")
    flat = {f"F{i}": pd.Series([1.0, 2.0, 3.0, 4.0], index=idx) for i in range(3)}
    out = FactorPipeline().combine_signals(flat, method=CombineMethod.ZSCORE_AVERAGE)
    assert out.isna().all(), "a zero cross-sectional spread must be NaN, not inf"
    assert not np.isinf(out.to_numpy()).any()


def test_every_combine_method_is_ordered_consistently():
    """MEAN, RANK_AVERAGE and ZSCORE_AVERAGE are all cross-sectional by
    intent. Pin that they agree on axis, so the next method added cannot
    silently default to axis=0 again."""
    import ast
    import inspect

    from quant_nanggroe.engine.factors import pipeline as P

    src = inspect.getsource(P.FactorPipeline.combine_signals)
    tree = ast.parse(inspect.cleandoc(src))
    # Every reduction over signal_df that is not a per-column accessor must
    # name its axis explicitly.
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        if isinstance(f, ast.Attribute) and f.attr in {"mean", "std", "sum"}:
            if not isinstance(f.value, ast.Name) or f.value.id != "signal_df":
                continue
            if not any(kw.arg == "axis" for kw in node.keywords):
                pytest.fail(
                    f"`signal_df.{f.attr}(...)` has no explicit axis; the "
                    f"default axis=0 averages down the TIME axis and leaks "
                    f"the future"
                )
