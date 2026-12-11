"""QNA-native VaR and CVaR implementations.

Source: Vibe-Trading/agent/src/quantlib/risk.py:76-251
MIT License.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np
import pandas as pd
from scipy.stats import norm


def _clean_returns(returns: pd.Series | np.ndarray | Sequence[float]) -> np.ndarray:
    """Coerce a return series to a finite 1-D float array.

    Args:
        returns: Return observations as a pandas Series, numpy array or any
            sequence of floats. NaN and infinite values are dropped.

    Returns:
        A 1-D float64 array of the finite observations, in input order.

    Raises:
        ValueError: If the input is not 1-D or holds no finite observation.
    """
    values = np.asarray(returns, dtype=float)
    if values.ndim > 1:
        raise ValueError(f"returns must be 1-D, got shape {values.shape}")
    values = values.ravel()
    finite = values[np.isfinite(values)]
    if finite.size == 0:
        raise ValueError("returns contains no finite observation")
    return finite


def _validate_confidence(confidence: float) -> None:
    """Check that a confidence level is a strict probability.

    Args:
        confidence: Confidence level, e.g. 0.95.

    Raises:
        ValueError: If ``confidence`` is not strictly between 0 and 1.
    """
    if not 0.0 < confidence < 1.0:
        raise ValueError(f"confidence must be in (0, 1), got {confidence}")


def _validate_horizon(horizon: int) -> None:
    """Check that a holding period is a positive whole number of periods.

    Args:
        horizon: Holding period in periods (days for a daily return series).

    Raises:
        ValueError: If ``horizon`` is less than 1.
    """
    if horizon < 1:
        raise ValueError(f"horizon must be >= 1, got {horizon}")


def _tail_index(n: int, confidence: float) -> int:
    """Position of the VaR order statistic in an ascending-sorted sample.

    Args:
        n: Number of observations, at least 1.
        confidence: Confidence level in (0, 1).

    Returns:
        The index ``ceil((1 - confidence) * n) - 1`` clamped into ``[0, n - 1]``.
    """
    return int(min(max(math.ceil((1.0 - confidence) * n) - 1, 0), n - 1))


def historical_var(
    returns: pd.Series | np.ndarray | Sequence[float],
    confidence: float = 0.95,
    horizon: int = 1,
) -> float:
    """Value at Risk from the empirical distribution of past returns.

    Source: Vibe-Trading/agent/src/quantlib/risk.py:146-177

    Args:
        returns: Periodic return series.
        confidence: Confidence level, commonly 0.95 or 0.99.
        horizon: Holding period in periods, scaled by the square-root-of-time rule.

    Returns:
        Positive loss magnitude. Negative means the tail contains only gains.
    """
    _validate_confidence(confidence)
    _validate_horizon(horizon)
    values = np.sort(_clean_returns(returns))
    quantile_return = values[_tail_index(values.size, confidence)]
    return float(-quantile_return * np.sqrt(horizon))


def parametric_var(
    returns: pd.Series | np.ndarray | Sequence[float],
    confidence: float = 0.95,
    horizon: int = 1,
) -> float:
    """Value at Risk under a fitted normal distribution.

    Source: Vibe-Trading/agent/src/quantlib/risk.py:180-219

    Args:
        returns: Periodic return series.
        confidence: Confidence level, commonly 0.95 or 0.99.
        horizon: Holding period in periods.

    Returns:
        Positive loss magnitude.
    """
    _validate_confidence(confidence)
    _validate_horizon(horizon)
    values = _clean_returns(returns)
    if values.size < 2:
        raise ValueError("parametric_var needs at least 2 observations for a std estimate")
    mu = float(values.mean())
    sigma = float(values.std(ddof=1))
    z = float(norm.ppf(1.0 - confidence))
    return float(-(mu + z * sigma) * np.sqrt(horizon))


def historical_cvar(
    returns: pd.Series | np.ndarray | Sequence[float],
    confidence: float = 0.95,
    horizon: int = 1,
) -> float:
    """Conditional VaR (expected shortfall) from the empirical distribution.

    Source: Vibe-Trading/agent/src/quantlib/risk.py:222-251

    Args:
        returns: Periodic return series.
        confidence: Confidence level, commonly 0.95 or 0.99.
        horizon: Holding period in periods.

    Returns:
        Positive loss magnitude. Always >= historical_var on same inputs.
    """
    _validate_confidence(confidence)
    _validate_horizon(horizon)
    values = np.sort(_clean_returns(returns))
    tail = values[: _tail_index(values.size, confidence) + 1]
    return float(-tail.mean() * np.sqrt(horizon))
