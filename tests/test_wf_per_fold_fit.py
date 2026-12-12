"""Every walk-forward fold must fit on its own in-sample window.

The leak this locks down existed in two places:

1. ``WalkForwardAnalyzer._analyze_strategy_cpcv`` -- the DEFAULT path for
   ``analyze_strategy`` when ``mode='cpcv'`` -- built a fresh strategy
   instance per CPCV combination but never called ``fit`` on the training
   window.  ``train_prices`` was computed and then discarded, so a strategy
   with learned state (scalers, GARCH, HMM, ML) either ran untrained or, if
   the caller had fitted it earlier, carried parameters learned from data
   that included that fold's out-of-sample bars.  ``_analyze_cpcv`` had the
   same shape.

2. ``scripts/walkforward_runner.evaluate_strategy`` generated signals for a
   window without ever calling ``fit``, so a trainable strategy could only
   have been fitted outside the fold loop -- i.e. on the whole series.

The test constructs an indicator that RECORDS the index it was fitted on and
then asserts, per fold, that the recorded fit set is disjoint from that
fold's out-of-sample bars, that it equals the in-sample window the engine was
actually run on (rolling mode), and that the fit sets differ across folds --
which is only possible if the strategy was refitted per fold rather than
once globally.

Against the pre-fix code the CPCV/runner cases record ZERO fits and fail
here; the fix makes them pass.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from quant_nanggroe.engine.backtest.walk_forward import (  # noqa: E402
    WalkForwardAnalyzer,
)

# ── fixtures ─────────────────────────────────────────────────────────────


def make_prices(n: int = 300, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    close = 100.0 * np.exp(np.cumsum(rng.normal(0.0, 0.01, n)))
    idx = pd.date_range("2024-01-01", periods=n, freq="D")
    open_ = close * (1 + rng.normal(0, 0.0005, n))
    high = np.maximum(open_, close) * 1.002
    low = np.minimum(open_, close) * 0.998
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close,
         "volume": 1000.0},
        index=idx,
    )


class _Signal:
    def __init__(self, direction):
        self.direction = direction


class RecordingIndicator:
    """A trainable indicator: ``fit`` records the exact index it saw.

    ``fit`` is the only place state is learned, so any fold whose OOS bars
    appear in ``FIT_LOG`` has trained on its own test data.
    """

    FIT_LOG: list[list[pd.Timestamp]] = []
    GENERATED: list[list[pd.Timestamp]] = []

    def __init__(self, **_kwargs):
        pass

    # Strategy protocol used by WalkForwardAnalyzer._generate_strategy_signals
    def required_columns(self):
        return ["open", "high", "low", "close", "volume"]

    def warmup_period(self):
        return 2

    def fit(self, frame):
        type(self).FIT_LOG.append(list(frame.index))
        self._threshold = float(frame["close"].mean())

    def generate_signal(self, window):
        # Record every window the strategy is shown, so the test can prove
        # no fitted fold was later handed its own test bars as TRAINING.
        type(self).GENERATED.append(list(window.index))
        threshold = getattr(self, "_threshold", 0.0)
        last = float(window["close"].iloc[-1])
        return _Signal("buy" if last >= threshold else "sell")

    @classmethod
    def reset(cls):
        cls.FIT_LOG = []
        cls.GENERATED = []


class RecordingEngine:
    """Minimal BacktestEngine surface: records frames, returns metrics."""

    def __init__(self):
        self.frames: list[list[pd.Timestamp]] = []

    def run(self, prices, signals, **_kwargs):
        self.frames.append(list(prices.index))
        equity = pd.Series(
            np.linspace(10_000.0, 10_100.0, len(prices)), index=prices.index
        )
        return {
            "metrics": {
                "sharpe_ratio": 0.1,
                "total_return": 0.01,
                "max_drawdown": 0.01,
                "total_trades": 3,
                "win_rate": 0.5,
            },
            "equity_curve": equity,
        }


def _labels_between(index: pd.DatetimeIndex, start, end) -> set:
    """All index labels in the closed [start, end] interval."""
    pos_start = index.get_loc(start)
    pos_end = index.get_loc(end)
    return set(index[pos_start:pos_end + 1])


# ── CPCV (the default mode, and the leak) ────────────────────────────────


def test_cpcv_folds_refit_on_their_own_in_sample_window():
    RecordingIndicator.reset()
    prices = make_prices(300)

    analyzer = WalkForwardAnalyzer(
        engine=RecordingEngine(),
        mode="cpcv",
        n_groups=6,
        n_test_groups=2,
        purge_gap=3,
        embargo=2,
        min_observations=20,
    )
    result = analyzer.analyze_strategy(prices, RecordingIndicator, {})

    assert result["windows"], "CPCV produced no folds; the test cannot judge"
    fit_sets = [set(labels) for labels in RecordingIndicator.FIT_LOG]

    # PRE-FIX: this was 0 -- the CPCV branch never called fit at all.
    assert len(fit_sets) == len(result["windows"]), (
        f"{len(fit_sets)} fits recorded for {len(result['windows'])} folds; "
        "every fold must fit exactly once"
    )

    for i, (fold, fit_set) in enumerate(zip(result["windows"], fit_sets)):
        oos_labels = _labels_between(
            prices.index, fold.test_start, fold.test_end
        )
        assert fit_set, f"fold {i} was never fitted"
        leaked = fit_set & oos_labels
        assert not leaked, (
            f"fold {i} fitted on {len(leaked)} of its own out-of-sample bars "
            f"(e.g. {sorted(leaked)[:3]}); the fit window must be its purged "
            f"in-sample window only"
        )

    # Distinct fit sets prove per-fold refitting; one global fit would make
    # every recorded set identical.
    assert len({frozenset(s) for s in fit_sets}) == len(fit_sets), (
        "every fold was fitted on the same bars -- that is a single global "
        "fit, not per-fold refitting"
    )


# ── rolling mode: exact in-sample window ─────────────────────────────────


def test_rolling_fold_fit_equals_the_engine_train_window():
    RecordingIndicator.reset()
    prices = make_prices(240)
    engine = RecordingEngine()

    analyzer = WalkForwardAnalyzer(
        engine=engine,
        train_window=60,
        test_window=20,
        mode="rolling",
        purge_gap=3,
        min_observations=10,
    )
    result = analyzer.analyze_strategy(prices, RecordingIndicator, {})

    assert result["windows"], "rolling walk-forward produced no folds"
    assert len(RecordingIndicator.FIT_LOG) == len(result["windows"]), (
        "expected exactly one fit per fold"
    )

    # The engine observes (train, test) per fold. The fit set must equal the
    # train frame EXACTLY, and be disjoint from the test frame.
    assert len(engine.frames) == 2 * len(result["windows"])
    fit_sets = [set(labels) for labels in RecordingIndicator.FIT_LOG]
    for i, fit_set in enumerate(fit_sets):
        train_labels = set(engine.frames[2 * i])
        test_labels = set(engine.frames[2 * i + 1])
        assert fit_set == train_labels, (
            f"fold {i} fitted on {len(fit_set)} bars but the engine trained "
            f"on {len(train_labels)}; the fit window must BE the in-sample "
            f"window"
        )
        assert not (fit_set & test_labels), (
            f"fold {i} fit window overlaps its out-of-sample bars"
        )

    assert len({frozenset(s) for s in fit_sets}) == len(fit_sets), (
        "rolling folds were fitted on identical windows"
    )


# ── the runner script's evaluate_strategy ────────────────────────────────


def _load_runner():
    path = REPO / "scripts" / "walkforward_runner.py"
    spec = importlib.util.spec_from_file_location("walkforward_runner_t", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_runner_fits_each_window_on_its_train_slice_only():
    runner = _load_runner()
    RecordingIndicator.reset()
    prices = make_prices(400)
    windows = runner.create_walkforward_windows(prices, n_windows=4)
    assert len(windows) >= 2, "need several windows to prove per-window fitting"

    for window in windows:
        RecordingIndicator.reset()
        metrics = runner.evaluate_strategy(
            RecordingIndicator, window, {}
        )
        assert metrics is not None, f"window {window['window_index']} failed"
        assert len(RecordingIndicator.FIT_LOG) == 1, (
            "evaluate_strategy must fit the strategy exactly once per window"
        )
        assert set(RecordingIndicator.FIT_LOG[0]) == set(window["train"].index), (
            "the fit window must be this window's training slice"
        )
        assert not (set(RecordingIndicator.FIT_LOG[0])
                    & set(window["test"].index)), (
            "the fit window overlaps the window's out-of-sample slice"
        )

    # Different windows have different training slices -> different fits.
    per_window_fits = []
    for window in windows:
        RecordingIndicator.reset()
        runner.evaluate_strategy(RecordingIndicator, window, {})
        per_window_fits.append(frozenset(RecordingIndicator.FIT_LOG[0]))
    assert len(set(per_window_fits)) == len(per_window_fits), (
        "all windows were fitted on the same bars; the strategy was not "
        "refitted per walk-forward window"
    )
