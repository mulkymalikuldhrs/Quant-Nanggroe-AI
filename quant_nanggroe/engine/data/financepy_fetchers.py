
from __future__ import annotations

from typing import Any

from quant_nanggroe.engine.data import FinancePyFetcherError

_QNA_OHLCV_COLUMNS = ("timestamp", "open", "high", "low", "close", "volume")


def normalize_ohlcv(raw: Any) -> list[dict[str, Any]]:
    """Normalize an arbitrary market data payload into QNA's OHLCV schema.

    Accepted inputs:
    - list[dict] with keys matching OHLCV columns case-insensitively
    - list[tuple/list] in OHLCV order
    - dict with an `ohlcv` or `data` key containing one of the above

    Returns a list of dicts. Raises FinancePyFetcherError on empty or invalid data.
    """
    payload = raw
    if isinstance(raw, dict):
        payload = raw.get("ohlcv") or raw.get("data") or raw.get("candles") or raw.get("bars")
    if payload is None:
        raise FinancePyFetcherError("Market data payload is empty or missing OHLCV data.")

    records: list[Any] = list(payload)
    if not records:
        raise FinancePyFetcherError("Market data payload is empty.")

    normalized: list[dict[str, Any]] = []
    for idx, row in enumerate(records):
        if isinstance(row, dict):
            lower = {str(k).lower(): v for k, v in row.items()}
            normalized.append({
                "timestamp": lower.get("timestamp") or lower.get("time") or lower.get("date"),
                "open": lower.get("open"),
                "high": lower.get("high"),
                "low": lower.get("low"),
                "close": lower.get("close"),
                "volume": lower.get("volume"),
            })
        elif isinstance(row, (list, tuple)) and len(row) >= 6:
            normalized.append({
                "timestamp": row[0],
                "open": row[1],
                "high": row[2],
                "low": row[3],
                "close": row[4],
                "volume": row[5],
            })
        else:
            raise FinancePyFetcherError(f"Unsupported OHLCV row at index {idx}: {row!r}")

    for record in normalized:
        for column in _QNA_OHLCV_COLUMNS:
            if column not in record or record[column] is None:
                raise FinancePyFetcherError(f"Missing required OHLCV field: {column}")

    return normalized


def to_financepy_market_data(ohlcv_row: dict[str, Any]) -> dict[str, float]:
    """Convert a normalized QNA OHLCV row into FinancePy-ready market inputs."""
    return {
        "spot": float(ohlcv_row["close"]),
        "high": float(ohlcv_row["high"]),
        "low": float(ohlcv_row["low"]),
        "volume": float(ohlcv_row["volume"]),
    }
