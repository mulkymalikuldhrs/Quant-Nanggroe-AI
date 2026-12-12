"""X-R2 negative controls: the panel must reject tampering and synthetic data."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "scripts" / "ingest_panel.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("ingest_panel", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


ingest_panel = _load_module()
PanelError = ingest_panel.PanelError


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_series(
    root: Path,
    symbol: str,
    dates: list[str],
    *,
    synthetic: bool = False,
    include_sidecar: bool = True,
) -> Path:
    cache = root / "data" / "cached_ohlcv"
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / f"{symbol}_1d.tradeable.5y.csv"
    frame = pd.DataFrame(
        {
            "Date": dates,
            "open": [1.0 + i * 0.01 for i in range(len(dates))],
            "high": [1.1 + i * 0.01 for i in range(len(dates))],
            "low": [0.9 + i * 0.01 for i in range(len(dates))],
            "close": [1.0 + i * 0.02 for i in range(len(dates))],
            "volume": [0 for _ in dates],
        }
    )
    frame.to_csv(path, index=False)
    if include_sidecar:
        sidecar = path.with_name(path.name + ".provenance.json")
        sidecar.write_text(
            json.dumps(
                {
                    "dataset_id": f"{symbol}_1d_5y",
                    "source": "test",
                    "venue": "test",
                    "timezone": "UTC",
                    "timestamp_convention": "close",
                    "schema_version": "v1",
                    "ingested_at": "2026-12-07T00:00:00Z",
                    "is_synthetic": synthetic,
                    "rows": len(dates),
                    "start": dates[0],
                    "end": dates[-1],
                    "sha256": _sha(path),
                }
            ),
            encoding="utf-8",
        )
    return path


def _fixture(root: Path) -> list[Path]:
    dates = ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"]
    return [
        _write_series(root, "AAA", dates),
        _write_series(root, "BBB", dates),
    ]


def test_build_and_verify_real_shape(tmp_path: Path):
    series = _fixture(tmp_path)
    manifest = ingest_panel.build_panel(
        series_paths=series,
        panel_dir=tmp_path / "panels",
        min_common_dates=3,
        root=tmp_path,
    )
    assert manifest["panel"]["rows"] == 4
    assert [entry["symbol"] for entry in manifest["series"]] == ["AAA", "BBB"]
    assert ingest_panel.verify_panel(tmp_path / "panels", root=tmp_path) == []


def test_verify_rejects_a_changed_source_hash(tmp_path: Path):
    series = _fixture(tmp_path)
    ingest_panel.build_panel(
        series_paths=series,
        panel_dir=tmp_path / "panels",
        min_common_dates=3,
        root=tmp_path,
    )
    with series[0].open("a", encoding="utf-8") as handle:
        handle.write("\n")
    problems = ingest_panel.verify_panel(tmp_path / "panels", root=tmp_path)
    assert any("sha256 mismatch" in problem for problem in problems)


def test_build_rejects_a_synthetic_sidecar(tmp_path: Path):
    dates = ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"]
    synthetic = _write_series(tmp_path, "CCC", dates, synthetic=True)
    real = _write_series(tmp_path, "AAA", dates)
    with pytest.raises(PanelError, match="is_synthetic must be false"):
        ingest_panel.build_panel(
            series_paths=[synthetic, real],
            panel_dir=tmp_path / "panels",
            min_common_dates=3,
            root=tmp_path,
        )


def test_verify_rejects_a_panel_row_outside_the_common_calendar(tmp_path: Path):
    series = _fixture(tmp_path)
    ingest_panel.build_panel(
        series_paths=series,
        panel_dir=tmp_path / "panels",
        min_common_dates=3,
        root=tmp_path,
    )
    panel_path = tmp_path / "panels" / ingest_panel.PANEL_NAME
    frame = pd.read_csv(panel_path)
    extra = {"date": "2024-01-05", "AAA": 2.0, "BBB": 3.0}
    frame = pd.concat([frame, pd.DataFrame([extra])], ignore_index=True)
    frame.to_csv(panel_path, index=False)
    problems = ingest_panel.verify_panel(tmp_path / "panels", root=tmp_path)
    assert any("common calendar" in problem for problem in problems)


def test_verify_rejects_a_gap_in_one_source(tmp_path: Path):
    series = _fixture(tmp_path)
    ingest_panel.build_panel(
        series_paths=series,
        panel_dir=tmp_path / "panels",
        min_common_dates=3,
        root=tmp_path,
    )
    # Remove a date from one source and refresh only its sidecar hash. The
    # panel still carries the old common calendar, so verification must fail.
    frame = pd.read_csv(series[0])
    frame = frame[frame["Date"] != "2024-01-03"]
    frame.to_csv(series[0], index=False)
    sidecar = series[0].with_name(series[0].name + ".provenance.json")
    payload = json.loads(sidecar.read_text(encoding="utf-8"))
    payload["rows"] = len(frame)
    payload["sha256"] = _sha(series[0])
    sidecar.write_text(json.dumps(payload), encoding="utf-8")
    problems = ingest_panel.verify_panel(tmp_path / "panels", root=tmp_path)
    assert any("common calendar" in problem for problem in problems)


def test_build_rejects_duplicate_dates(tmp_path: Path):
    dates = ["2024-01-01", "2024-01-02", "2024-01-02", "2024-01-04"]
    duplicate = _write_series(tmp_path, "DDD", dates)
    real = _write_series(tmp_path, "AAA", dates)
    with pytest.raises(PanelError, match="duplicate dates"):
        ingest_panel.build_panel(
            series_paths=[duplicate, real],
            panel_dir=tmp_path / "panels",
            min_common_dates=3,
            root=tmp_path,
        )
