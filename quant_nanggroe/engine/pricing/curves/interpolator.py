"""Minimal curve interpolators for QNA's in-house pricing curves.

FinancePy ships richer interpolation schemes, but QNA needs only a small,
well-tested subset. Keeping these implementations local avoids the GPL
dependency and gives full control over numerical behavior.

Implemented interpolators
-------------------------
* :class:`LinearInterpolator` -- linear on discount factors.
* :class:`FlatForwardInterpolator` -- piecewise-constant forward rates.
"""

from __future__ import annotations

from typing import Sequence

import numpy as np


class LinearInterpolator:
    """Linear interpolation of discount factors.

    Interpolation is performed on ``(t, df)`` pairs. For ``t`` outside the
    observed knot range the curve is extrapolated flat using the nearest
    endpoint discount factor.

    Parameters
    ----------
    t:
        Maturities in years. MUST be strictly increasing and all ``>= 0``.
    df:
        Discount factors aligned with ``t``. Each value MUST be positive.

    Raises
    ------
    ValueError
        If ``t`` and ``df`` lengths differ, are empty, or violate ordering
        constraints.
    """

    def __init__(self, t: Sequence[float], df: Sequence[float]) -> None:
        if len(t) != len(df):
            raise ValueError("t and df must have the same length")
        if not t:
            raise ValueError("t and df must not be empty")
        if any(x < 0 for x in t):
            raise ValueError("t values must be non-negative")
        if any(x <= 0 for x in df):
            raise ValueError("df values must be positive")

        t_sorted = sorted(t)
        if list(t) != t_sorted:
            raise ValueError("t must be strictly increasing")

        self._t: list[float] = list(t)
        self._df: list[float] = list(df)

    def df(self, t: float) -> float:
        """Return the interpolated discount factor for maturity ``t``.

        Parameters
        ----------
        t:
            Time to maturity in years. MUST be ``>= 0``.

        Returns
        -------
        float
            Interpolated discount factor.
        """
        if t <= 0:
            return self._df[0]

        if t >= self._t[-1]:
            return self._df[-1]

        idx = int(np.searchsorted(self._t, t)) - 1
        idx = max(idx, 0)
        t0, t1 = self._t[idx], self._t[idx + 1]
        df0, df1 = self._df[idx], self._df[idx + 1]
        weight = (t - t0) / (t1 - t0)
        return float(df0 + weight * (df1 - df0))

    def df_vector(self, t: Sequence[float]) -> list[float]:
        """Return interpolated discount factors for multiple maturities.

        Parameters
        ----------
        t:
            Sequence of maturities in years. Each element MUST be ``>= 0``.

        Returns
        -------
        list[float]
            Interpolated discount factors.
        """
        return [self.df(float(x)) for x in t]


class FlatForwardInterpolator:
    """Piecewise-constant forward interpolation from discount factors.

    The implied forward rate between knots is held constant, producing a
    discount curve that is continuous but has kinks at knot points.

    Parameters
    ----------
    t:
        Maturities in years. MUST be strictly increasing and all ``>= 0``.
    df:
        Discount factors aligned with ``t``. Each value MUST be positive.

    Raises
    ------
    ValueError
        If inputs violate ordering, length, or positivity constraints.
    """

    def __init__(self, t: Sequence[float], df: Sequence[float]) -> None:
        if len(t) != len(df):
            raise ValueError("t and df must have the same length")
        if not t:
            raise ValueError("t and df must not be empty")
        if any(x < 0 for x in t):
            raise ValueError("t values must be non-negative")
        if any(x <= 0 for x in df):
            raise ValueError("df values must be positive")

        t_sorted = sorted(t)
        if list(t) != t_sorted:
            raise ValueError("t must be strictly increasing")

        self._t: list[float] = list(t)
        self._df: list[float] = list(df)

    def _forward(self, idx: int) -> float:
        """Implied simple forward discount factor from knot ``idx`` to ``idx+1``."""
        t0, t1 = self._t[idx], self._t[idx + 1]
        df0, df1 = self._df[idx], self._df[idx + 1]
        return float(df1 / df0) ** (1.0 / (t1 - t0)) - 1.0

    def df(self, t: float) -> float:
        """Return the discount factor under flat-forward interpolation.

        Parameters
        ----------
        t:
            Time to maturity in years. MUST be ``>= 0``.

        Returns
        -------
        float
            Discount factor.
        """
        if t <= 0:
            return self._df[0]

        if t >= self._t[-1]:
            return self._df[-1]

        idx = int(np.searchsorted(self._t, t)) - 1
        idx = max(idx, 0)
        forward = self._forward(idx)
        t0 = self._t[idx]
        df0 = self._df[idx]
        return float(df0 * ((1.0 + forward) ** (t - t0)))

    def df_vector(self, t: Sequence[float]) -> list[float]:
        """Return flat-forward interpolated discount factors.

        Parameters
        ----------
        t:
            Sequence of maturities in years. Each element MUST be ``>= 0``.

        Returns
        -------
        list[float]
            Discount factors.
        """
        return [self.df(float(x)) for x in t]
