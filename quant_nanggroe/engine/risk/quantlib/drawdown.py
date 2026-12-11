"""QNA-native drawdown metrics.

Source: Vibe-Trading/agent/src/quantlib/risk.py:254-518
MIT License.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd


def _coerce_equity(equity: pd.Series | np.ndarray | Sequence[float]) -> pd.Series:
    """Coerce equity input to a finite float pandas Series.

    Args:
        equity: Equity curve values.

    Returns:
        Cleaned pandas Series.

    Raises:
        ValueError: If the input is not 1-D, has no finite observations,
            or contains values <= 0.
    """
    if not isinstance(equity, pd.Series):
        array = np.asarray(equity, dtype=float)
        if array.ndim > 1:
            raise ValueError(f"equity must be 1-D, got shape {array.shape}")
        series = pd.Series(array)
    else:
        series = equity.copy()

    series = series.astype(float)
    series = series[np.isfinite(series.to_numpy())]
    if series.empty:
        raise ValueError("equity contains no finite observation")
    values = series.to_numpy()
    if (values <= 0.0).any():
        raise ValueError("equity must be strictly positive to express drawdown as a fraction")
    return series


def drawdown_series(equity: pd.Series | np.ndarray | Sequence[float]) -> pd.Series:
    """Compute continuous percentage drawdown from running peak as a positive loss fraction.

    Source: Vibe-Trading/agent/src/quantlib/risk.py:254-285

    Args:
        equity: Net-value / equity series, strictly positive.

    Returns:
        Pandas Series of drawdown fractions in ``[0.0, 1.0)``.
    """
    series = _coerce_equity(equity)
    values = series.to_numpy()
    running_peak = np.maximum.accumulate(values)
    dd = -(values / running_peak - 1.0)
    return pd.Series(dd, index=series.index, name="drawdown")


def ulcer_index(equity: pd.Series | np.ndarray | Sequence[float]) -> float:
    """Calculate Peter Martin's Ulcer Index measuring downside drawdown volatility.

    Source: Vibe-Trading/agent/src/quantlib/risk.py:288-304

    Args:
        equity: Net-value / equity series, strictly positive.

    Returns:
        Ulcer Index as a positive decimal fraction.
    """
    dd = drawdown_series(equity).to_numpy()
    return float(np.sqrt(np.mean(dd**2)))


def pain_index(equity: pd.Series | np.ndarray | Sequence[float]) -> float:
    """Calculate the Pain Index measuring mean absolute drawdown depth and duration.

    Source: Vibe-Trading/agent/src/quantlib/risk.py:307-323

    Args:
        equity: Net-value / equity series, strictly positive.

    Returns:
        Pain Index as a positive decimal fraction.
    """
    dd = drawdown_series(equity).to_numpy()
    return float(np.mean(dd))


def drawdown_distribution_analysis(
    equity: pd.Series | np.ndarray | Sequence[float],
) -> dict:
    """Decompose an equity curve into discrete drawdown episodes and aggregate risk metrics.

    Source: Vibe-Trading/agent/src/quantlib/risk.py:326-438

    Returns:
        dict with episode-level aggregates and per-episode details.
    """
    series = _coerce_equity(equity)
    values = series.to_numpy()
    n = len(values)
    running_peak = np.maximum.accumulate(values)
    dd = -(values / running_peak - 1.0)
    ui = float(np.sqrt(np.mean(dd**2)))
    pi = float(np.mean(dd))

    episodes: list[dict] = []
    in_drawdown = False
    curr_peak_idx = 0
    curr_trough_idx = 0
    curr_max_depth = 0.0
    index = series.index

    for i in range(n):
        if values[i] >= values[curr_peak_idx]:
            if in_drawdown:
                duration = i - curr_peak_idx
                episodes.append(
                    {
                        "peak_index": index[curr_peak_idx],
                        "trough_index": index[curr_trough_idx],
                        "recovery_index": index[i],
                        "max_depth": float(curr_max_depth),
                        "duration": duration,
                        "recovered": True,
                    }
                )
                in_drawdown = False
            curr_peak_idx = i
            curr_trough_idx = i
            curr_max_depth = 0.0
        else:
            in_drawdown = True
            depth = dd[i]
            if depth > curr_max_depth:
                curr_max_depth = depth
                curr_trough_idx = i

    if in_drawdown:
        duration = (n - 1) - curr_peak_idx
        episodes.append(
            {
                "peak_index": index[curr_peak_idx],
                "trough_index": index[curr_trough_idx],
                "recovery_index": None,
                "max_depth": float(curr_max_depth),
                "duration": duration,
                "recovered": False,
            }
        )

    if episodes:
        max_dd = float(max(e["max_depth"] for e in episodes))
        max_dur = int(max(e["duration"] for e in episodes))
        avg_depth = float(np.mean([e["max_depth"] for e in episodes]))
        completed_durations = [e["duration"] for e in episodes if e["recovered"]]
        avg_dur = float(np.mean(completed_durations)) if completed_durations else 0.0
    else:
        max_dd = 0.0
        max_dur = 0
        avg_depth = 0.0
        avg_dur = 0.0

    return {
        "max_drawdown": max_dd,
        "max_drawdown_duration": max_dur,
        "avg_drawdown_depth": avg_depth,
        "avg_drawdown_duration": avg_dur,
        "ulcer_index": ui,
        "pain_index": pi,
        "episode_count": len(episodes),
        "episodes": episodes,
    }


def max_drawdown_analysis(equity: pd.Series | np.ndarray | Sequence[float]) -> dict:
    """Locate the worst peak-to-trough decline of an equity curve and its recovery.

    Source: Vibe-Trading/agent/src/quantlib/risk.py:441-517

    Returns:
        dict with worst drawdown details.
    """
    series = _coerce_equity(equity)
    values = series.to_numpy()
    running_peak = np.maximum.accumulate(values)
    drawdown = values / running_peak - 1.0
    trough_pos = int(np.argmin(drawdown))
    peak_pos = int(np.argmax(values[: trough_pos + 1]))

    at_or_above_peak = np.flatnonzero(values[trough_pos:] >= values[peak_pos])
    recovery_pos = int(trough_pos + at_or_above_peak[0]) if at_or_above_peak.size else None

    index = series.index
    is_dated = isinstance(index, pd.DatetimeIndex)
    return {
        "max_drawdown": float(-drawdown[trough_pos]),
        "peak_date": index[peak_pos],
        "trough_date": index[trough_pos],
        "recovery_date": index[recovery_pos] if recovery_pos is not None else None,
        "recovered": recovery_pos is not None,
        "peak_to_trough_periods": trough_pos - peak_pos,
        "trough_to_recovery_periods": None if recovery_pos is None else recovery_pos - trough_pos,
        "underwater_days": int((index[trough_pos] - index[peak_pos]).days) if is_dated else None,
        "recovery_days": (
            int((index[recovery_pos] - index[trough_pos]).days)
            if is_dated and recovery_pos is not None
            else None
        ),
    }
