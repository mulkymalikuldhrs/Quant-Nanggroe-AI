"""Header-tolerant OHLCV CSV reader.

The cache under `data/cached_ohlcv/` is not uniform: BTC exports use `date`,
Yahoo-derived forex exports use `Date` or `Datetime`. Parsing a hardcoded
`date` column silently dropped every non-BTC file, and a hardcoded
``parse_dates=["date"]`` raised on the rest.

This module is the single place that resolves the timestamp column. It never
guesses: an unresolvable header raises ``ValueError`` so a caller fails closed
instead of reading a frame with a stale index.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

# First present column wins. Lower-cased comparison, so `Date` matches `date`.
_DATE_COLUMNS = ("date", "datetime", "time", "timestamp")

_REQUIRED_OHLCV = ("open", "high", "low", "close", "volume")


def read_ohlcv_csv(
    path: str | Path,
    *,
    require_single_instrument: bool = False,
    require_ohlcv_columns: bool = False,
) -> pd.DataFrame:
    """Read an OHLCV CSV with a normalised, timezone-naive `date` column.

    The returned frame keeps the parsed timestamps as a *column* named
    ``date`` (naive UTC), matching every existing caller's expectation. The
    index is untouched; callers that want a DatetimeIndex call
    ``set_index("date")`` themselves.

    Raises:
        ValueError: no recognised timestamp column, duplicate instruments
            when ``require_single_instrument`` is set, or (with
            ``require_ohlcv_columns``) missing price columns.
    """
    csv_path = Path(path)
    raw = pd.read_csv(csv_path)
    raw.columns = [str(c).strip().lower() for c in raw.columns]

    date_col = next((c for c in _DATE_COLUMNS if c in raw.columns), None)
    if date_col is None:
        raise ValueError(
            f"{csv_path.name}: no date column in {list(raw.columns)}; "
            f"expected one of {list(_DATE_COLUMNS)}"
        )

    if require_single_instrument and "symbol" in raw.columns:
        symbols = raw["symbol"].dropna().astype(str).str.strip().unique()
        if len(symbols) > 1:
            raise ValueError(
                f"{csv_path.name}: {len(symbols)} instruments in one cache file "
                f"({sorted(symbols)[:5]}); split the file or pass one symbol"
            )

    # utc=True collapses mixed-offset hourly exports; dropping the tz keeps
    # the naive-UTC values the pipeline has always consumed.
    parsed = pd.to_datetime(raw[date_col], utc=True, errors="coerce")
    raw[date_col] = parsed.dt.tz_localize(None)
    df = raw.dropna(subset=[date_col]).copy()
    if date_col != "date":
        df = df.rename(columns={date_col: "date"})

    if require_ohlcv_columns:
        missing = [c for c in _REQUIRED_OHLCV if c not in df.columns]
        if missing:
            raise ValueError(f"{csv_path.name}: missing OHLCV columns {missing}")

    return df
