"""Data processors and feature engineering utilities for the QNA pipeline.

Public surface
--------------
* :class:`DataProcessor` — abstract interface backed by concrete data sources.
* :func:`data_split` — chronological train/validation/test splitter.
* :class:`GroupByScaler` — sklearn-compatible scaler that fits/transforms per group.
* :class:`FeatureEngineer` — technical indicator enrichment and frame cleanup.

Provenance
----------
Ported from ``E:\\FinRL\\finrl\\meta\\preprocessor\\preprocessors.py``.
"""

from __future__ import annotations

from quant_nanggroe.engine.data.processors.base import DataProcessor
from quant_nanggroe.engine.data.processors.features import (
    FeatureEngineer,
    GroupByScaler,
    data_split,
)

__all__ = [
    "DataProcessor",
    "FeatureEngineer",
    "GroupByScaler",
    "data_split",
]
