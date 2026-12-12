"""K-Means regime signals must be reproducible.

The strategy used the process-global ``np.random.choice`` to pick initial
centroids. Two runs over the same frame could therefore emit different
regimes, so every tuning or walk-forward number it produced was a single
unrepeatable draw. The fix seeds a strategy-local generator.
"""

from __future__ import annotations

import ast
import inspect
import textwrap

import numpy as np
import pandas as pd

from quant_nanggroe.engine.strategies.kmeans_regime import KMeansRegimeStrategy


def _frame(n: int = 240) -> pd.DataFrame:
    rng = np.random.default_rng(11)
    close = 100.0 * np.cumprod(1.0 + rng.normal(0.0002, 0.01, n))
    return pd.DataFrame(
        {
            "open": close,
            "high": close * 1.002,
            "low": close * 0.998,
            "close": close,
            "volume": np.full(n, 1000.0),
        },
        index=pd.date_range("2025-01-01", periods=n, freq="h"),
    )


def test_repeated_signals_are_identical() -> None:
    data = _frame()
    signals = [KMeansRegimeStrategy().generate_signal(data) for _ in range(5)]
    first = signals[0]
    for sig in signals[1:]:
        assert sig.direction == first.direction
        assert sig.indicators["regime_label"] == first.indicators["regime_label"]
        assert sig.indicators["cluster_mean_ret"] == first.indicators["cluster_mean_ret"]


def test_global_rng_state_does_not_change_the_signal() -> None:
    data = _frame()
    np.random.seed(1)
    a = KMeansRegimeStrategy().generate_signal(data)
    np.random.seed(987654)
    b = KMeansRegimeStrategy().generate_signal(data)
    assert a.direction == b.direction
    assert a.indicators == b.indicators


def test_generate_signal_uses_no_global_random_draw() -> None:
    src = textwrap.dedent(inspect.getsource(KMeansRegimeStrategy.generate_signal))
    global_draws = [
        node
        for node in ast.walk(ast.parse(src))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Attribute)
        and isinstance(node.func.value.value, ast.Name)
        and node.func.value.value.id == "np"
        and node.func.value.attr == "random"
        and node.func.attr != "default_rng"
    ]
    assert not global_draws, (
        "generate_signal must not draw from the global np.random state; "
        "use a locally seeded default_rng"
    )
