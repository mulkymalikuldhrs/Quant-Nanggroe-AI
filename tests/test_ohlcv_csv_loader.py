"""Shared cache reader: one timestamp rule, refusals instead of guesses."""

from __future__ import annotations

import pandas as pd
import pytest

from quant_nanggroe.engine.data.csv_loader import read_ohlcv_csv


def _write(path, header: str, extra: str = "") -> None:
    path.write_text(
        f"{header},open,high,low,close,volume{extra}\n"
        "2026-01-01T00:00:00+00:00,1,2,0.5,1.5,10\n"
        "2026-01-02T00:00:00+00:00,1,2,0.5,1.6,11\n",
        encoding="utf-8",
    )


@pytest.mark.parametrize("header", ["date", "Date", "DATETIME", "timestamp"])
def test_every_header_spelling_is_normalised(tmp_path, header):
    path = tmp_path / "cache.csv"
    _write(path, header)

    df = read_ohlcv_csv(path)

    assert list(df.columns)[0] == "date"
    assert pd.api.types.is_datetime64_any_dtype(df["date"])
    assert len(df) == 2


def test_mixed_offsets_collapse_to_naive_utc(tmp_path):
    path = tmp_path / "mixed.csv"
    path.write_text(
        "Datetime,open,high,low,close,volume\n"
        "2026-01-01T00:00:00+00:00,1,2,0.5,1,10\n"
        "2026-01-01T01:00:00+01:00,1,2,0.5,1,10\n",
        encoding="utf-8",
    )

    df = read_ohlcv_csv(path)

    assert df["date"].dt.tz is None
    # +01:00 is hoisted to UTC, not dropped.
    assert str(df["date"].iloc[1]) == "2026-01-01 00:00:00"


def test_undated_file_raises_instead_of_reading_stale_index(tmp_path):
    path = tmp_path / "junk.csv"
    path.write_text("when,open,high,low,close,volume\n2026-01-01,1,1,1,1,10\n")

    with pytest.raises(ValueError, match="no date column"):
        read_ohlcv_csv(path)


def test_multi_instrument_file_is_refused_when_required(tmp_path):
    path = tmp_path / "panel.csv"
    path.write_text(
        "date,symbol,open,high,low,close,volume\n"
        "2026-01-01,BTC,1,2,0.5,1,10\n"
        "2026-01-01,ETH,1,2,0.5,1,10\n",
    )

    with pytest.raises(ValueError, match="2 instruments"):
        read_ohlcv_csv(path, require_single_instrument=True)

    # Without the requirement the frame still loads; the refusal is opt-in.
    assert len(read_ohlcv_csv(path)) == 2


def test_missing_price_columns_are_refused_when_required(tmp_path):
    path = tmp_path / "prices.csv"
    path.write_text("date,open,close\n2026-01-01,1,2\n")

    with pytest.raises(ValueError, match="missing OHLCV columns"):
        read_ohlcv_csv(path, require_ohlcv_columns=True)
