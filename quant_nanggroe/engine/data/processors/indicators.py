"""Pure pandas/numpy technical indicator helpers.

Provenance
----------
Ported from ``E:\\FinRL\\finrl\\meta\\preprocessor\\preprocessors.py``.
The original implementation relies on ``stockstats``; this module provides
dependency-free equivalents for the default FinRL indicator set defined in
``E:\\FinRL\\finrl\\config.py:21``:

    * macd
    * boll_ub / boll_lb
    * rsi_30
    * cci_30
    * dx_30
    * close_30_sma / close_60_sma
"""

from __future__ import annotations

from typing import Iterable

import numpy as np
import pandas as pd

__all__ = ["add_indicators"]


def add_indicators(df: pd.DataFrame, indicator_list: Iterable[str]) -> pd.DataFrame:
    """Append ``indicator_list`` columns to ``df`` in place on a copy.

    Parameters
    ----------
    df:
        Input frame with ``["date", "tic", "open", "high", "low", "close", "volume"]``.
    indicator_list:
        Indicator names to compute. Unknown names are silently ignored so
        callers can pass combined default/custom lists safely.

    Returns
    -------
    pandas.DataFrame
        Copy of ``df`` with indicator columns appended.

    Raises
    ------
    ValueError
        If ``"close"`` is missing from ``df``.
    """
    if "close" not in df.columns:
        raise ValueError("DataFrame must include a 'close' column for indicators")

    frame = df.copy()
    frame = frame.sort_values(["date", "tic"], ignore_index=True)

    for name in indicator_list:
        if name in frame.columns:
            continue
        if name == "macd":
            frame = _add_macd(frame)
        elif name == "boll_ub":
            frame["boll_ub"] = _bollinger(frame["close"], window=20, width=2.0).upper
        elif name == "boll_lb":
            frame["boll_lb"] = _bollinger(frame["close"], window=20, width=2.0).lower
        elif name == "rsi_30":
            frame["rsi_30"] = _rsi(frame["close"], window=30)
        elif name == "cci_30":
            frame["cci_30"] = _cci(frame, window=30)
        elif name == "dx_30":
            frame["dx_30"] = _dx(frame, window=30)
        elif name == "close_30_sma":
            frame["close_30_sma"] = frame["close"].rolling(window=30, min_periods=1).mean()
        elif name == "close_60_sma":
            frame["close_60_sma"] = frame["close"].rolling(window=60, min_periods=1).mean()
        else:
            frame[name] = np.nan

    return frame


def _add_macd(frame: pd.DataFrame) -> pd.DataFrame:
    """Append standard MACD columns to ``frame`` in place on a copy."""
    out = frame.copy()
    fast = out["close"].ewm(span=12, adjust=False).mean()
    slow = out["close"].ewm(span=26, adjust=False).mean()
    macd = fast - slow
    signal = macd.ewm(span=9, adjust=False).mean()
    out["macd"] = macd
    out["macd_signal"] = signal
    out["macd_hist"] = macd - signal
    return out


class _BollingerResult:
    upper: pd.Series
    lower: pd.Series


def _bollinger(series: pd.Series, window: int, width: float) -> _BollingerResult:
    """Return upper/lower Bollinger Bands for ``series``."""
    result = _BollingerResult()
    result.upper = pd.Series(np.nan, index=series.index)
    result.lower = pd.Series(np.nan, index=series.index)
    rolling = series.rolling(window=window, min_periods=window)
    mean = rolling.mean()
    std = rolling.std(ddof=0)
    result.upper = mean + width * std
    result.lower = mean - width * std
    return result


def _rsi(series: pd.Series, window: int) -> pd.Series:
    """Relative Strength Index."""
    delta = series.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1.0 / window, adjust=False, min_periods=window).mean()
    avg_loss = loss.ewm(alpha=1.0 / window, adjust=False, min_periods=window).mean()
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    return 100.0 - (100.0 / (1.0 + rs))


def _cci(frame: pd.DataFrame, window: int) -> pd.Series:
    """Commodity Channel Index."""
    typical = (frame["high"] + frame["low"] + frame["close"]) / 3.0
    rolling_mean = typical.rolling(window=window, min_periods=window).mean()
    rolling_std = typical.rolling(window=window, min_periods=window).std(ddof=0)
    return (typical - rolling_mean) / (0.015 * rolling_std.replace(0.0, np.nan))


def _dx(frame: pd.DataFrame, window: int) -> pd.Series:
    """Directional Movement Index."""
    high = frame["high"]
    low = frame["low"]
    close = frame["close"]
    plus_dm = high.diff()
    minus_dm = -low.diff()
    plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0.0)
    minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0.0)
    tr = pd.concat([high - low, (high - close.shift()).abs(), (low - close.shift()).abs()], axis=1).max(axis=1)
    atr = tr.rolling(window=window, min_periods=window).sum()
    plus_di = 100.0 * (plus_dm.rolling(window=window, min_periods=window).sum() / atr.replace(0.0, np.nan))
    minus_di = 100.0 * (minus_dm.rolling(window=window, min_periods=window).sum() / atr.replace(0.0, np.nan))
    dx = (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0.0, np.nan)
    return 100.0 * dx
