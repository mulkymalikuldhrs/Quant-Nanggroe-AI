"""QNA-native EVT tail fitting.

Source: Vibe-Trading/agent/src/quantlib/risk.py:621-702
MIT License.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd
from scipy.stats import genpareto

from quant_nanggroe.engine.risk.quantlib.var import _clean_returns

GPD_SHAPE_SIGNIFICANCE_SIGMAS = 2.0
"""Standard errors a GPD shape must clear before calling the tail fat or bounded."""


def fit_gpd_tail(
    returns: pd.Series | np.ndarray | Sequence[float],
    threshold_pct: float = 5.0,
) -> dict:
    """Fit the loss tail with a generalised Pareto distribution (POT method).

    Source: Vibe-Trading/agent/src/quantlib/risk.py:621-702

    Args:
        returns: Periodic return series.
        threshold_pct: Percentile defining the left tail, e.g. 5.0 keeps the
            worst 5% of returns. Must be in (0, 100).

    Returns:
        dict with GPD fit results.
    """
    if not 0.0 < threshold_pct < 100.0:
        raise ValueError(f"threshold_pct must be in (0, 100), got {threshold_pct}")
    values = _clean_returns(returns)
    threshold = float(np.percentile(values, threshold_pct))
    exceedances = threshold - values[values < threshold]
    if exceedances.size < 2:
        raise ValueError(
            f"need at least 2 exceedances to fit a GPD, got {exceedances.size} "
            f"at threshold_pct={threshold_pct}"
        )

    shape, _loc, scale = genpareto.fit(exceedances, floc=0.0)
    shape_stderr = float(abs(1.0 + shape) / np.sqrt(exceedances.size))
    band = GPD_SHAPE_SIGNIFICANCE_SIGMAS * shape_stderr
    if shape > band:
        tail_type = "fat"
    elif shape < -band:
        tail_type = "bounded"
    else:
        tail_type = "exponential"
    return {
        "threshold": threshold,
        "n_exceedances": int(exceedances.size),
        "exceedance_rate": float(exceedances.size / values.size),
        "shape_xi": float(shape),
        "shape_stderr": shape_stderr,
        "scale_sigma": float(scale),
        "tail_type": tail_type,
    }
