"""Cache loader must accept every date header spelling the cache actually uses.

`data/cached_ohlcv/` mixes `date` (BTC exports), `Date` (daily forex) and
`Datetime` (hourly forex). The loader used to hardcode `parse_dates=["date"]`,
so eight of thirteen files were skipped with
`Missing column provided to 'parse_dates': 'date'`.
"""

from __future__ import annotations

import pandas as pd
import pytest

from scripts import walkforward_runner as wfr


def _write_csv(path, header: str, n: int = 3, mixed_tz: bool = False) -> None:
    rows = []
    for i in range(n):
        if mixed_tz and i % 2:
            stamp = f"2026-01-0{i + 1}T00:00:00+01:00"
        else:
            stamp = f"2026-01-0{i + 1}T00:00:00+00:00"
        rows.append(f"{stamp},1.0,1.1,0.9,1.05,100")
    path.write_text(
        f"{header},open,high,low,close,volume\n" + "\n".join(rows) + "\n",
        encoding="utf-8",
    )


def test_every_header_spelling_loads(tmp_path, monkeypatch):
    monkeypatch.setattr(wfr, "CACHE_DIR", tmp_path)
    _write_csv(tmp_path / "BTC-USD_1d.csv", "date", n=2)
    _write_csv(tmp_path / "EURUSD_1d.csv", "Date", n=4)
    _write_csv(tmp_path / "GBPUSD_1h.csv", "Datetime", n=6)

    frame = wfr._load_market_data()

    assert frame is not None
    assert len(frame) == 6, "largest usable cache must win"
    assert list(frame.columns) == ["open", "high", "low", "close", "volume"]
    assert frame.index.name == "time"
    assert isinstance(frame.index, pd.DatetimeIndex)
    assert frame.index.tz is None


def test_mixed_offsets_are_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(wfr, "CACHE_DIR", tmp_path)
    _write_csv(tmp_path / "EURUSD_1h.csv", "Datetime", n=4, mixed_tz=True)

    frame = wfr._load_market_data()

    assert frame is not None
    assert len(frame) == 4
    assert frame.index.tz is None


def test_undated_cache_fails_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(wfr, "CACHE_DIR", tmp_path)
    (tmp_path / "junk.csv").write_text(
        "when,open,high,low,close,volume\n2026-01-01,1,1,1,1,10\n",
        encoding="utf-8",
    )

    assert wfr._load_market_data() is None


def test_missing_directory_fails_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(wfr, "CACHE_DIR", tmp_path / "absent")

    assert wfr._load_market_data() is None
