"""Behaviour tests for ``scripts/walk_forward_validator.py``.

T4.3 requires that the validator selects parameters per fold on that fold's
training slice only, and that the purge gap is actually excluded. Both were
missing in the original script: the purge value was asserted but never used,
and the test window began immediately after the train window.

The test strategy's class attributes record every fit window and every test
window so leakage is observable, not inferred from output aggregates.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "walk_forward_validator.py"


def _load():
    spec = importlib.util.spec_from_file_location("walk_forward_validator", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class TrendStrategy:
    """Stateless direction strategy; records where it was fitted and scored."""

    FITS: list[list[int]] = []
    TEST_SIDES: list[str] = []
    TEST_INDICES: list[list[int]] = []
    EVENTS: list[tuple[str, list[int]]] = []

    def __init__(self, side: str = "BUY"):
        self.side = side

    @classmethod
    def reset(cls):
        cls.FITS = []
        cls.TEST_SIDES = []
        cls.TEST_INDICES = []
        cls.EVENTS = []

    def fit(self, frame):
        indices = list(frame.index)
        type(self).FITS.append(indices)
        type(self).EVENTS.append(("fit", indices))

    def generate_signals(self, frame):
        indices = list(frame.index)
        if len(frame) == 5:
            type(self).TEST_SIDES.append(self.side)
            type(self).TEST_INDICES.append(indices)
            type(self).EVENTS.append(("test", indices))
        return [{"price": float(p), "signal": self.side} for p in frame["close"]]


def _frame() -> pd.DataFrame:
    # 0-29 rising, 30-34 purge gap, 35-64 falling, 65-79 tail.
    close = (
        [100 + i for i in range(30)]
        + [129] * 5
        + [129 - (i - 34) for i in range(35, 65)]
        + [99] * 15
    )
    return pd.DataFrame({"close": close}, index=range(80))


def test_purge_bars_are_excluded_between_train_and_test():
    TrendStrategy.reset()
    mod = _load()

    result = mod.walk_forward(
        TrendStrategy,
        _frame(),
        param_grid={"side": ["BUY", "SELL"]},
        train_size=30,
        test_size=5,
        step=35,
        purge=5,
        warmup=2,
    )

    assert result["n_folds"] == 2
    assert TrendStrategy.TEST_INDICES[0][0] == 35, "test must start after train+purge"
    assert TrendStrategy.TEST_INDICES[1][0] == 70


def test_parameters_are_selected_from_each_folds_own_train_window():
    TrendStrategy.reset()
    mod = _load()

    mod.walk_forward(
        TrendStrategy,
        _frame(),
        param_grid={"side": ["BUY", "SELL"]},
        train_size=30,
        test_size=5,
        step=35,
        purge=5,
        warmup=2,
    )

    # Fold 0 trains on a rise and must choose BUY; fold 1 trains on a fall and
    # must choose SELL. If selection saw the test window, fold 0 would choose
    # SELL because its test bars fall.
    assert TrendStrategy.TEST_SIDES == ["BUY", "SELL"]


def test_no_fold_fits_on_its_own_test_bars():
    TrendStrategy.reset()
    mod = _load()

    mod.walk_forward(
        TrendStrategy,
        _frame(),
        param_grid={"side": ["BUY", "SELL"]},
        train_size=30,
        test_size=5,
        step=35,
        purge=5,
        warmup=2,
    )

    pending: list[list[int]] = []
    for kind, indices in TrendStrategy.EVENTS:
        if kind == "fit":
            pending.append(indices)
            continue
        tested = set(indices)
        for fit_window in pending:
            assert tested.isdisjoint(fit_window), (
                f"test {sorted(tested)} overlapped fit {sorted(fit_window)}"
            )
        pending.clear()
    assert not pending, "a fit was recorded after the last test window"


def test_purge_smaller_than_warmup_is_rejected():
    mod = _load()
    with pytest.raises(AssertionError, match="purge must be >= warmup"):
        mod.walk_forward(
            TrendStrategy,
            _frame(),
            train_size=30,
            test_size=5,
            step=35,
            purge=1,
            warmup=5,
        )


def test_metrics_counts_round_trips_not_held_bars():
    mod = _load()
    signals = [{"price": 100.0 + i, "signal": "BUY"} for i in range(5)]

    metrics = mod._metrics(signals)

    # One position held for five bars is ONE trade, not four bar transitions.
    assert metrics["trades"] == 1
    assert metrics["win_rate"] == 1.0


def test_metrics_closes_open_position_and_respects_short_side():
    mod = _load()
    long_open = mod._metrics([{"price": 100.0, "signal": "BUY"}, {"price": 110.0, "signal": "BUY"}])
    short_loss = mod._metrics([{"price": 100.0, "signal": "SELL"}, {"price": 110.0, "signal": "SELL"}])

    assert long_open["trades"] == 1
    assert long_open["pf"] > 1.0
    assert short_loss["trades"] == 1
    assert short_loss["pf"] < 1.0
