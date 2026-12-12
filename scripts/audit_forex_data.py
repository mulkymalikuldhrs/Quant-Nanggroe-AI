#!/usr/bin/env python3
"""Audit cached forex OHLCV files and write a machine-readable quality report."""

import json
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parent.parent
DATA_DIR = REPO / "data" / "cached_ohlcv"
OUT_DIR = REPO / "data" / "forex_evidence"
OUT_DIR.mkdir(parents=True, exist_ok=True)

PAIRS = ["EURUSD", "GBPUSD", "AUDUSD", "NZDUSD"]
TIMEFRAMES = [("1d", "5y"), ("1h", "730d")]


def audit_one(path: Path) -> dict:
    df = pd.read_csv(path, index_col=0, parse_dates=True)
    idx = pd.to_datetime(df.index, utc=True)
    df = df.set_index(idx)
    gaps = idx.to_series().diff().dt.total_seconds() / 3600
    rows = len(df)
    weekend = int((idx.dayofweek >= 5).sum())
    flat = int(((df["high"] - df["low"]) == 0).sum())
    zero_vol = int((df["volume"] == 0).sum())
    return {
        "file": path.name,
        "rows": rows,
        "start": str(idx[0]),
        "end": str(idx[-1]),
        "nan_rows": int(df[["open", "high", "low", "close", "volume"]].isna().any(axis=1).sum()),
        "duplicate_timestamps": int(idx.duplicated().sum()),
        "weekend_bars": weekend,
        "flat_bars": flat,
        "flat_bar_pct": round(flat / rows * 100, 3) if rows else None,
        "zero_volume_bars": zero_vol,
        "zero_volume_pct": round(zero_vol / rows * 100, 3) if rows else None,
        "max_gap_hours": float(gaps.max()) if rows > 1 else None,
        "median_gap_hours": float(gaps.median()) if rows > 1 else None,
        "gap_50h_bars": int((gaps >= 49).sum()),
    }


def main() -> None:
    report = {}
    for pair in PAIRS:
        for tf, span in TIMEFRAMES:
            path = DATA_DIR / f"{pair}_{tf}.tradeable.{span}.csv"
            if not path.exists() or path.stat().st_size == 0:
                report[f"{pair}_{tf}"] = {"file": str(path), "error": "missing_or_empty"}
                continue
            report[f"{pair}_{tf}"] = audit_one(path)
    out = OUT_DIR / "data_quality.json"
    out.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    print(f"\nWROTE {out}")


if __name__ == "__main__":
    main()