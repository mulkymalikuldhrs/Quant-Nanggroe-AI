"""QuantMuse fetcher bridge for QNA.

Thin wrappers around QuantMuse data fetchers with optional dependency gates.
Normalizes output to QNA OHLCV schema.
"""

from __future__ import annotations

from typing import Optional

import pandas as pd


class QuantMuseFetcherError(Exception):
    """Raised when QuantMuse fetcher cannot proceed."""


class QuantMuseBinanceFetcher:
    """Binance fetcher via QuantMuse adapter with fail-closed behavior."""

    @staticmethod
    def fetch_ohlcv(symbol: str, interval: str = "1d", start: Optional[str] = None, end: Optional[str] = None) -> pd.DataFrame:
        try:
            from quantmuse.data_service.fetchers.binance_fetcher import BinanceFetcher
        except Exception as exc:
            raise QuantMuseFetcherError(f"QuantMuse dependency unavailable: {exc}") from exc

        try:
            fetcher = BinanceFetcher()
            df = fetcher.fetch(symbol=symbol, interval=interval, start=start, end=end)
        except Exception as exc:
            raise QuantMuseFetcherError(f"Binance fetch failed: {exc}") from exc

        return QuantMuseBinanceFetcher._normalize(df)

    @staticmethod
    def _normalize(df: pd.DataFrame) -> pd.DataFrame:
        if df is None or df.empty:
            return pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "volume"])

        out = df.copy()
        rename_map = {
            "time": "timestamp",
            "date": "timestamp",
            "open": "open",
            "high": "high",
            "low": "low",
            "close": "close",
            "volume": "volume",
            "vol": "volume",
        }
        out.rename(columns={k: v for k, v in rename_map.items() if k in out.columns}, inplace=True)
        if "timestamp" not in out.columns:
            out.insert(0, "timestamp", pd.to_datetime(out.index))

        required = ["timestamp", "open", "high", "low", "close", "volume"]
        missing = [c for c in required if c not in out.columns]
        if missing:
            raise QuantMuseFetcherError(f"Normalized frame missing columns: {missing}")

        return out[required].reset_index(drop=True)


__all__ = ["QuantMuseBinanceFetcher", "QuantMuseFetcherError"]
