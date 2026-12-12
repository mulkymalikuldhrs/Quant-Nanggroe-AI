"""Observed OHLCV must never carry fabricated volume.

F-05: `fetch_real_ohlcv.py` used to write random volume into the observed
`cached_ohlcv/` tree when CoinGecko returned no volume. The bytes then looked
like market data downstream. These tests pin the refusal and the provenance
sidecar that makes the remaining observed data identifiable.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pandas as pd

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "fetch_real_ohlcv.py"
_spec = importlib.util.spec_from_file_location("fetch_real_ohlcv", _SCRIPT)
_mod = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(_mod)


def test_missing_volume_refuses_observed_series(monkeypatch):
    ohlc = [[1_700_000_000_000 + i * 86_400_000, 100.0, 101.0, 99.0, 100.5] for i in range(40)]

    def fake_fetch(url: str, *args, **kwargs):
        if "/ohlc" in url:
            return ohlc
        return None  # market_chart volume unavailable

    monkeypatch.setattr(_mod, "fetch_json", fake_fetch)
    assert _mod.fetch_coingecko_ohlcv("BTC", "bitcoin", days=40) is None


def test_observed_sidecar_records_hash_and_refuses_admission(tmp_path, monkeypatch):
    monkeypatch.setattr(_mod, "_CACHE_DIR", str(tmp_path / "cached"))
    monkeypatch.setattr(_mod, "_SYNTHETIC_DIR", str(tmp_path / "synthetic"))
    idx = pd.date_range("2024-01-01", periods=5, freq="D")
    df = pd.DataFrame(
        {
            "open": [100, 101, 102, 103, 104],
            "high": [101, 102, 103, 104, 105],
            "low": [99, 100, 101, 102, 103],
            "close": [100.5, 101.5, 102.5, 103.5, 104.5],
            "volume": [10, 11, 12, 13, 14],
        },
        index=idx,
    )

    path = Path(_mod.save_csv("BTC", df))
    sidecar = path.with_name("BTC.provenance.json")
    meta = json.loads(sidecar.read_text(encoding="utf-8"))

    assert meta["source"] == "coingecko"
    assert meta["venue_provenance"] == "aggregator:coingecko"
    assert meta["admission_eligible"] is False
    assert meta["rows"] == 5
    assert meta["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()


def test_synthetic_sidecar_stays_synthetic(tmp_path, monkeypatch):
    monkeypatch.setattr(_mod, "_CACHE_DIR", str(tmp_path / "cached"))
    monkeypatch.setattr(_mod, "_SYNTHETIC_DIR", str(tmp_path / "synthetic"))
    df = _mod.generate_garch_ohlcv(5)

    path = Path(_mod.save_csv("BTC", df, synthetic=True))
    meta = json.loads(path.with_name("BTC.provenance.json").read_text(encoding="utf-8"))

    assert meta["source"] == "synthetic"
    assert "admission_eligible" not in meta
    assert "NOT market data" in meta["warning"]
