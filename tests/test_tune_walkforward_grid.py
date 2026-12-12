from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "tune_walkforward_grid", ROOT / "scripts" / "tune_walkforward_grid.py"
)
tune = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = tune
assert SPEC.loader is not None
SPEC.loader.exec_module(tune)


class _Params:
    def __init__(self, **values):
        self.__dict__.update(values)


class _Strategy:
    def __init__(self, params):
        self._params = params
        self.public_number = 7
        self.public_flag = True
        self.public_text = "x"
        self._private_number = 99

    def get_parameters(self):
        return self._params


def test_parameter_items_accepts_mapping_and_object():
    assert tune._parameter_items({"a": 1}) == [("a", 1)]
    assert tune._parameter_items(_Params(a=1)) == [("a", 1)]
    assert tune._parameter_items(object()) == []


def test_numeric_baseline_reads_object_params_and_skips_non_numeric():
    baseline = tune._numeric_baseline(
        _Strategy(_Params(period=14, threshold=2.5, name="x", enabled=True, bad=math.nan))
    )
    assert baseline == {"period": 14, "public_number": 7, "threshold": 2.5}


def test_numeric_baseline_tolerates_mapping_result():
    baseline = tune._numeric_baseline(_Strategy({"period": 20, "label": "fast"}))
    assert baseline == {"period": 20, "public_number": 7}


def test_proposed_keeps_integers_at_least_one_and_changes_value():
    assert tune._proposed(10, 0.5) == 5
    assert tune._proposed(1, 0.5) == 1
    assert tune._proposed(10, 2.0) == 20
    assert tune._proposed(2.5, 0.5) == pytest.approx(1.25)


def test_candidates_include_baseline_and_cap_parameters():
    baseline = {"a": 1, "b": 2.0, "c": 3, "d": 4, "e": 5, "f": 6, "g": 7}
    candidates = tune._candidates(baseline)
    assert candidates[0].label == "baseline"
    assert candidates[0].params == baseline
    assert len(candidates) == 1 + tune.MAX_PARAMS * len(tune.FACTORS)
    assert all("g" not in c.params or c.params["g"] == 7 for c in candidates)
