"""Data splitting, group-aware scaling, and feature engineering utilities.

Provenance
----------
Ported from ``E:\\FinRL\\finrl\\meta\\preprocessor\\preprocessors.py``.

* :func:`data_split` — ``preprocessors.py:26``
* :class:`GroupByScaler` — ``preprocessors.py:44``
* :class:`FeatureEngineer` — ``preprocessors.py:106``
"""

from __future__ import annotations

import logging
import os
from typing import Sequence

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.preprocessing import MaxAbsScaler

logger = logging.getLogger(__name__)

__all__ = ["FeatureEngineer", "GroupByScaler", "data_split"]


def data_split(
    df: pd.DataFrame,
    start: str,
    end: str,
    target_date_col: str = "date",
) -> pd.DataFrame:
    """Return rows within ``[start, end)`` reindexed by date factor.

    Parameters
    ----------
    df:
        Source frame containing at least ``target_date_col`` and ``"tic"``.
    start:
        ISO-8601 start date inclusive.
    end:
        ISO-8601 end date exclusive.
    target_date_col:
        Name of the date column.

    Returns
    -------
    pandas.DataFrame
        Filtered, sorted frame whose index is the 0-based date factor
        within the requested window.

    Raises
    ------
    ValueError
        If ``target_date_col`` is missing from ``df``.
    """
    if target_date_col not in df.columns:
        raise ValueError(f"Missing date column {target_date_col!r} in input frame")

    data = df[(df[target_date_col] >= start) & (df[target_date_col] < end)]
    data = data.sort_values([target_date_col, "tic"], ignore_index=True)
    data.index = data[target_date_col].factorize()[0]
    return data


class GroupByScaler(BaseEstimator, TransformerMixin):
    """Sklearn-compatible scaler that fits and transforms per group.

    This mirrors FinRL's ``GroupByScaler`` by fitting an independent
    ``scaler`` for every level of the grouping column. The scaler class
    defaults to :class:`sklearn.preprocessing.MaxAbsScaler`.

    Provenance
    ----------
    ``E:\\FinRL\\finrl\\meta\\preprocessor\\preprocessors.py:44``
    """

    def __init__(
        self,
        by: str | Sequence[str],
        scaler: type[BaseEstimator] = MaxAbsScaler,
        columns: Sequence[str] | None = None,
        scaler_kwargs: dict | None = None,
    ) -> None:
        """Store grouping and column metadata.

        Parameters
        ----------
        by:
            Column name(s) to group by. Each group receives its own fitted
            scaler.
        scaler:
            Scikit-learn scaler class, not an instance. It will be
            instantiated with ``scaler_kwargs`` for each group.
        columns:
            Columns to transform. Defaults to all numeric columns in the
            frame at :meth:`fit` time if ``None``.
        scaler_kwargs:
            Keyword arguments forwarded to ``scaler`` on instantiation.
        """
        self.by = list([by] if isinstance(by, str) else list(by))
        self.scaler = scaler
        self.columns = list(columns) if columns is not None else None
        self.scaler_kwargs = {} if scaler_kwargs is None else dict(scaler_kwargs)
        self._group_scalers: dict[tuple, BaseEstimator] = {}
        self._columns: list[str] = []

    # ------------------------------------------------------------------
    # sklearn interface
    # ------------------------------------------------------------------
    def fit(self, X: pd.DataFrame, y=None) -> GroupByScaler:
        """Fit an independent scaler for each group in ``X``.

        Parameters
        ----------
        X:
            Training frame.
        y:
            Ignored; present for sklearn compatibility.

        Returns
        -------
        GroupByScaler
            Fitted instance.

        Raises
        ------
        ValueError
            If grouping columns are missing from ``X``.
        """
        missing = [col for col in self.by if col not in X.columns]
        if missing:
            raise ValueError(f"Missing group columns in fit frame: {missing}")

        self._columns = list(self.columns) if self.columns else X.select_dtypes(include="number").columns.tolist()
        self._group_scalers = {}
        for group, frame in X.groupby(self.by, sort=True):
            scaler = self.scaler(**self.scaler_kwargs)
            scaler.fit(frame[self._columns])
            self._group_scalers[group] = scaler
        return self

    def transform(self, X: pd.DataFrame, y=None) -> pd.DataFrame:
        """Scale ``X`` using group-specific scalers learned in :meth:`fit`.

        Parameters
        ----------
        X:
            Frame to transform.
        y:
            Ignored; present for sklearn compatibility.

        Returns
        ------
        pandas.DataFrame
            Transformed frame with only ``self._columns`` mutated.

        Raises
        ------
        ValueError
            If :meth:`fit` was not called first, or grouping columns are
            missing.
        """
        if not self._group_scalers:
            raise ValueError("GroupByScaler has not been fitted yet")

        missing = [col for col in self.by if col not in X.columns]
        if missing:
            raise ValueError(f"Missing group columns in transform frame: {missing}")

        out = X.copy()
        for group, frame in out.groupby(self.by, sort=True):
            scaler = self._group_scalers.get(group)
            if scaler is None:
                logger.warning("No scaler for unseen group %s; skipping", group)
                continue
            out.loc[frame.index, self._columns] = scaler.transform(frame[self._columns])
        return out


class FeatureEngineer:
    """Enrich price data with indicators, then tidy the frame.

    This class is intentionally backend-free: no Yahoo/Alpaca dependency is
    pulled in here. It operates on a generic price DataFrame with the
    standard columns ``["date", "tic", "open", "high", "low", "close", "volume"]``.

    Provenance
    ----------
    ``E:\\FinRL\\finrl\\meta\\preprocessor\\preprocessors.py:106``
    """

    #: Default FinRL indicator list when none is supplied.
    DEFAULT_INDICATORS: list[str] = [
        "macd",
        "boll_ub",
        "boll_lb",
        "rsi_30",
        "cci_30",
        "dx_30",
        "close_30_sma",
        "close_60_sma",
    ]

    def __init__(
        self,
        *,
        tech_indicator_list: list[str] | None = None,
        use_stockstats: bool = True,
    ) -> None:
        """Configure feature engineering behavior.

        Parameters
        ----------
        tech_indicator_list:
            Indicator names to compute. Falls back to
            :attr:`DEFAULT_INDICATORS` when ``None``.
        use_stockstats:
            If ``True``, prefer ``stockstats`` if available. Otherwise use
            the bundled pure pandas/numpy helpers in
            :mod:`quant_nanggroe.engine.data.processors.indicators`.
        """
        self.tech_indicator_list = list(
            tech_indicator_list if tech_indicator_list is not None else self.DEFAULT_INDICATORS
        )
        self.use_stockstats = bool(use_stockstats)
        self._stockstats_available = self._check_stockstats()

    # ------------------------------------------------------------------
    # indicator helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _check_stockstats() -> bool:
        """Return whether ``stockstats`` can be imported."""
        try:
            import stockstats  # noqa: F401
            return True
        except ImportError:
            return False

    def add_technical_indicator(self, df: pd.DataFrame, tech_indicator_list: list[str]) -> pd.DataFrame:
        """Append technical indicator columns to ``df``.

        The frame is expected to contain ``["date", "tic", "open", "high", "low", "close", "volume"]``.
        New columns are added in place to a copy of ``df``.

        Parameters
        ----------
        df:
            Input price frame.
        tech_indicator_list:
            Indicator names to compute.

        Returns
        -------
        pandas.DataFrame
            Frame with indicator columns appended.

        Raises
        ------
        ValueError
            If ``tech_indicator_list`` is empty or required price columns are
            missing.
        ImportError
            If ``use_stockstats`` is ``True`` but ``stockstats`` is not installed.
        """
        if not tech_indicator_list:
            raise ValueError("tech_indicator_list must contain at least one indicator")

        required = {"date", "tic", "open", "high", "low", "close", "volume"}
        missing = required.difference(df.columns)
        if missing:
            raise ValueError(f"Missing required columns in input frame: {missing}")

        if self.use_stockstats and self._stockstats_available:
            return self._add_with_stockstats(df, tech_indicator_list)
        return self._add_pure_python(df, tech_indicator_list)

    def _add_with_stockstats(self, df: pd.DataFrame, tech_indicator_list: list[str]) -> pd.DataFrame:
        """Use ``stockstats`` to enrich ``df`` with indicators."""
        from stockstats import StockDataFrame as Sdf  # local import keeps optional

        df = df.copy()
        df = df.sort_values(["date", "tic"], ignore_index=True)
        df = Sdf.retype(df)
        for indicator in tech_indicator_list:
            if indicator not in df.columns:
                raise ValueError(f"Unknown stockstats indicator: {indicator}")
        return df

    def _add_pure_python(self, df: pd.DataFrame, tech_indicator_list: list[str]) -> pd.DataFrame:
        """Use pandas/numpy helpers to enrich ``df`` with indicators."""
        from quant_nanggroe.engine.data.processors.indicators import add_indicators

        return add_indicators(df, tech_indicator_list)

    # ------------------------------------------------------------------
    # turbulence
    # ------------------------------------------------------------------
    def add_turbulence(self, df: pd.DataFrame) -> pd.DataFrame:
        """Compute the FinRL-style market turbulence index.

        Parameters
        ----------
        df:
            Feature frame containing at least ``"close"`` and ``"date"``.

        Returns
        -------
        pandas.DataFrame
            Frame with an added ``"turbulence"`` column.
        """
        if "close" not in df.columns or "date" not in df.columns:
            raise ValueError("DataFrame must include 'close' and 'date' for turbulence")

        df = df.copy().sort_values(["date", "tic"])
        close_pivot = df.pivot(index="date", columns="tic", values="close").sort_index()

        returns = close_pivot.pct_change().dropna(how="all")
        if returns.empty:
            df["turbulence"] = 0.0
            return df

        cov = returns.cov(min_periods=1)
        mean_return = returns.mean().to_frame().T
        turbulence = (returns @ cov.values) @ mean_return.values.T
        turbulence = np.asarray(turbulence).reshape(-1)
        turbulence = pd.Series(turbulence, index=returns.index).fillna(0.0).clip(lower=0.0)

        turbulence_index = turbulence / (turbulence.iloc[0] + 1e-12)
        turbulence_index = turbulence_index.reindex(close_pivot.index).fillna(0.0)

        df["turbulence"] = df["date"].map(turbulence_index).fillna(0.0)
        return df

    # ------------------------------------------------------------------
    # array conversion
    # ------------------------------------------------------------------
    def df_to_array(
        self, df: pd.DataFrame, if_vix: bool
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Convert a feature frame into RL-ready numpy arrays.

        Parameters
        ----------
        df:
            Frame produced by :meth:`add_technical_indicator` and optionally
            :meth:`add_turbulence`.
        if_vix:
            Whether VIX columns are expected. Currently unused; retained for
            compatibility with the FinRL interface.

        Returns
        -------
        tuple[numpy.ndarray, numpy.ndarray, numpy.ndarray]
            ``(price_array, tech_array, turbulence_array)`` with technical
            ``NaN`` and ``inf`` values replaced by ``0``.
        """
        price_cols = ["open", "high", "low", "close", "volume"]
        price_array = df[price_cols].to_numpy(dtype=np.float64)

        indicator_cols = [col for col in self.tech_indicator_list if col in df.columns]
        tech_array = df[indicator_cols].to_numpy(dtype=np.float64) if indicator_cols else np.empty((len(df), 0))

        turbulence_array = df[["turbulence"]].to_numpy(dtype=np.float64) if "turbulence" in df.columns else np.zeros((len(df), 1))

        tech_array = np.nan_to_num(tech_array, nan=0.0, posinf=0.0, neginf=0.0)
        return price_array, tech_array, turbulence_array
