"""Abstract data processor interface for the QNA data pipeline.

This module defines the contract that concrete data processors must satisfy.
It is intentionally backend-agnostic: no YahooFinance, Alpaca, or WRDS
dependency is introduced here.

Provenance
----------
Ported from ``E:\\FinRL\\finrl\\meta\\data_processor.py``, class ``DataProcessor``
(``data_processor.py:13``).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

__all__ = ["DataProcessor"]


class DataProcessor:
    """Minimal interface shared by all concrete data source processors.

    Implementations are responsible for pulling raw price data, cleaning it,
    and enriching it with indicators or auxiliary series before handing the
    frame to :class:`quant_nanggroe.engine.data.processors.features.FeatureEngineer`.
    """

    def __init__(self, tech_indicator: list[str] | None = None) -> None:
        """Initialize the processor.

        Parameters
        ----------
        tech_indicator:
            Optional list of indicator column names expected in downstream
            feature engineering. Defaults to ``None``.
        """
        self.tech_indicator_list = tech_indicator

    def download_data(
        self,
        ticker_list: list[str],
        start_date: str,
        end_date: str,
        time_interval: str,
    ) -> pd.DataFrame:
        """Fetch OHLCV data for ``ticker_list`` over the requested window.

        Parameters
        ----------
        ticker_list:
            Symbols to download.
        start_date:
            ISO-8601 start date inclusive.
        end_date:
            ISO-8601 end date inclusive.
        time_interval:
            Bar frequency, e.g. ``"1D"``.

        Returns
        -------
        pandas.DataFrame
            Frame with at least ``["date", "tic", "open", "high", "low", "close", "volume"]``.

        Raises
        ------
        NotImplementedError
            Subclasses must implement this method.
        """
        raise NotImplementedError

    def clean_data(self, df: pd.DataFrame) -> pd.DataFrame:
        """Clean and normalise downloaded data.

        Parameters
        ----------
        df:
            Raw data returned by :meth:`download_data`.

        Returns
        -------
        pandas.DataFrame
            Cleaned data ready for enrichment.

        Raises
        ------
        NotImplementedError
            Subclasses must implement this method.
        """
        raise NotImplementedError

    def add_technical_indicator(
        self, df: pd.DataFrame, tech_indicator_list: list[str]
    ) -> pd.DataFrame:
        """Attach technical indicators to ``df``.

        Parameters
        ----------
        df:
            Cleaned price frame.
        tech_indicator_list:
            Indicator names to append.

        Returns
        -------
        pandas.DataFrame
            Frame with indicator columns added.

        Raises
        ------
        NotImplementedError
            Subclasses must implement this method.
        """
        raise NotImplementedError

    def add_turbulence(self, df: pd.DataFrame) -> pd.DataFrame:
        """Append market turbulence index.

        Parameters
        ----------
        df:
            Frame enriched with indicators.

        Returns
        -------
        pandas.DataFrame
            Frame with a ``"turbulence"`` column added.

        Raises
        ------
        NotImplementedError
            Subclasses must implement this method.
        """
        raise NotImplementedError

    def df_to_array(
        self, df: pd.DataFrame, if_vix: bool
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Convert a DataFrame to numpy arrays for the RL environment.

        Parameters
        ----------
        df:
            Final feature frame.
        if_vix:
            Whether VIX columns are present.

        Returns
        -------
        tuple[numpy.ndarray, numpy.ndarray, numpy.ndarray]
            ``(price_array, tech_array, turbulence_array)`` with technical
            ``NaN``/``inf`` values zeroed.

        Raises
        ------
        NotImplementedError
            Subclasses must implement this method.
        """
        raise NotImplementedError
