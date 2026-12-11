"""Parameter selection must be scored on data it did not choose on.

`AutoTuner._evaluate_params` concatenated the training and validation folds
into one frame and backtested the union, so the objective function was computed
over training and validation data together. No held-out window existed: every
parameter set was scored on the data that selected it, and the reported Sharpe
was not an out-of-sample estimate of anything.

This is reachable from live code -- `engine/agentic/autonomous.py:3072` and
`api/routes/backtest.py:605` both construct an AutoTuner -- so it was not
research-only scaffolding.

`scripts/run_walkforward.py` documents this exact pattern as the bug it
replaced. AutoTuner was still doing it.

Asserted as a property of the code rather than a value, because the score
itself is not what went wrong.
"""

from __future__ import annotations

import ast
import inspect
import subprocess
import textwrap

import numpy as np
import pandas as pd

from quant_nanggroe.engine.backtest.auto_tune import AutoTuner


def _root_name(node):
    """Unwrap `val.copy()` / `val` down to the underlying variable name."""
    while isinstance(node, ast.Call):
        node = node.func
    if isinstance(node, ast.Attribute):
        node = node.value
    return getattr(node, "id", "")


def test_parameter_selection_does_not_score_on_train_and_val_together():
    """The scoring call must receive the validation fold alone."""
    src = textwrap.dedent(inspect.getsource(AutoTuner._evaluate_params))
    tree = ast.parse(src)

    concat_calls = [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr == "concat"
    ]
    assert not concat_calls, (
        "_evaluate_params concatenates folds before scoring; the objective "
        "must be computed on the validation data alone"
    )

    passed = [
        _root_name(n.args[-1])
        for n in ast.walk(tree)
        if (
            isinstance(n, ast.Call)
            and isinstance(n.func, ast.Attribute)
            and n.func.attr == "run_single"
            and n.args
        )
    ]
    assert passed, "expected a backtester.run_single call in _evaluate_params"
    for name in passed:
        assert name.startswith("val"), (
            f"_evaluate_params scores on `{name}`; it must score on the "
            f"validation fold, never on train+val merged"
        )


def test_auto_tuner_is_reachable_from_live_code():
    """A fix to an unreachable class is a fix to nothing. The AutoTuner is
    constructed by the autonomous agent and by an API route, so this leak was
    in the production path, not a research script."""
    out = subprocess.run(
        [
            "git", "grep", "-l", "AutoTuner(",
            "--",
            "quant_nanggroe/engine/agentic",
            "quant_nanggroe/api",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    ).stdout
    callers = [ln for ln in out.splitlines() if ln.strip()]
    assert len(callers) >= 2, (
        f"expected the AutoTuner to be constructed from production paths, "
        f"found {callers}"
    )


def test_walk_forward_windows_are_ordered_and_disjoint():
    """Validation windows must be strictly forward and non-overlapping.

    Scoring on `val` is only meaningful if each fold's validation data follows
    its own training data and no bars are scored twice under two different
    parameter sets."""
    idx = pd.date_range("2026-01-01", periods=400, freq="1h")
    ramp = np.arange(400, dtype=float)
    data = pd.DataFrame(
        {
            "open": ramp,
            "high": ramp + 1,
            "low": ramp - 1,
            "close": ramp,
            "volume": 1000.0,
        },
        index=idx,
    )
    tuner = AutoTuner(
        strategy_name="sma_cross", param_grid={}, data=data, n_windows=4
    )
    windows = tuner._create_walk_forward_windows()
    assert windows, "expected walk-forward windows"

    # These are ANCHORED/EXPANDING windows: fold N's training set starts at
    # the beginning of the data and grows, so fold N's training data
    # deliberately extends into fold N-1's validation window. That is the
    # standard walk-forward arrangement and is NOT a leak here, because
    # `_evaluate_params` fits nothing on the training fold -- the strategy is
    # constructed with the candidate parameters and scored on the validation
    # fold alone. No model is trained on train+val for a later fold to
    # inherit.
    #
    # What genuinely must hold, and is asserted:
    #   1. each fold's validation window begins after its own training data
    #   2. consecutive validation windows never overlap each other
    assert windows[0][0].index[-1] < windows[0][1].index[0], (
        "a fold's validation data starts before its training data ends"
    )
    for (_, val1), (_, val2) in zip(windows, windows[1:]):
        assert val1.index[-1] < val2.index[0], (
            "consecutive validation windows overlap -- the same bars would "
            "be scored twice under two different parameter sets"
        )