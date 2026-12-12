"""Qlib dataset adapter for QNA.

Translates QNA bar/feature inputs into a schema Qlib-like handlers accept,
without requiring Qlib binary formats or Cython kernels.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np
import pandas as pd


class QlibDatasetError(Exception):
    """Raised when Qlib dataset adapter cannot proceed."""


class QlibDatasetAdapter:
    """Minimal dataset abstraction compatible with Qlib concepts.

    Does not import Qlib. Provides handler-like methods on QNA-native inputs.
    """

    @staticmethod
    def prepare(df: pd.DataFrame, time_col: str = "timestamp") -> pd.DataFrame:
        if df is None or df.empty:
            raise QlibDatasetError("Empty dataset")

        out = df.copy()
        if time_col not in out.columns:
            out.insert(0, time_col, pd.to_datetime(out.index))

        out[time_col] = pd.to_datetime(out[time_col])
        out.sort_values(time_col, inplace=True)
        out.reset_index(drop=True, inplace=True)
        return out

    @staticmethod
    def features(df: pd.DataFrame) -> Dict[str, Any]:
        """Return feature columns excluding timestamp and label-like cols."""
        if df is None or df.empty:
            return {}
        excluded = {"timestamp", "date", "time", "label"}
        return {col: df[col].astype(float).values for col in df.columns if col not in excluded}

    @staticmethod
    def sampler(features: Dict[str, Any], lookback: int = 30):
        """Yield rolling windows of feature arrays."""
        if not features:
            return
        arr = np.column_stack(list(features.values()))
        for i in range(lookback, len(arr) + 1):
            yield arr[i - lookback : i]


__all__ = ["QlibDatasetAdapter", "QlibDatasetError"]
