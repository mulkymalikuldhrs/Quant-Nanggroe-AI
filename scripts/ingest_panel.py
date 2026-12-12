#!/usr/bin/env python
"""Build and verify a provenance-checked multi-asset daily close panel.

The panel exists so cross-sectional research has a real, reproducible input
instead of a synthetic second series. Every source must carry a
``*.provenance.json`` sidecar with a SHA-256 hash, a source, a timezone, a
timestamp convention, and a row count; the panel is the intersection of the
series' trading dates, so no date is filled or forward-filled.

Acceptance:
    .venv/Scripts/python.exe scripts/ingest_panel.py --verify

Negative controls live in ``tests/test_ingest_panel.py``: a changed source
hash, a synthetic sidecar, and a panel row that is not on the common calendar
must all be rejected.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PANEL_DIR = ROOT / "data" / "cached_ohlcv" / "panels"
PANEL_NAME = "multi_asset_daily_panel.csv"
MANIFEST_NAME = "multi_asset_daily_panel.manifest.json"
SCHEMA = "qna.panel.v1"
MIN_COMMON_DATES = 500
REQUIRED_SERIES_FIELDS = (
    "source",
    "venue",
    "timezone",
    "timestamp_convention",
    "schema_version",
    "ingested_at",
)


class PanelError(RuntimeError):
    """Raised when a panel cannot be built or verified."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _sidecar_for(path: Path) -> Path:
    return path.with_name(path.name + ".provenance.json")


def discover_series(root: Path = ROOT) -> list[Path]:
    """Return daily 5-year CSVs with a complete, non-synthetic sidecar.

    A sidecar that predates schema v1 (for example the BTC 5-year file, whose
    sidecar has no timezone/convention/is_synthetic fields) is excluded rather
    than having those fields inferred. The panel therefore contains only
    series whose provenance can be checked field by field.
    """
    cache = root / "data" / "cached_ohlcv"
    eligible: list[Path] = []
    for path in sorted(cache.glob("*_1d.tradeable.5y.csv")):
        sidecar = _sidecar_for(path)
        if not sidecar.is_file():
            continue
        try:
            payload = json.loads(sidecar.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(payload, dict):
            continue
        if payload.get("is_synthetic") is not False:
            continue
        if any(not payload.get(field) for field in REQUIRED_SERIES_FIELDS):
            continue
        eligible.append(path)
    return eligible


def symbol_for(path: Path) -> str:
    name = path.name
    marker = "_1d.tradeable.5y.csv"
    if not name.endswith(marker):
        raise PanelError(f"unexpected daily series name: {name}")
    symbol = name[: -len(marker)]
    if not symbol:
        raise PanelError(f"empty symbol in {name}")
    return symbol


def _load_sidecar(path: Path) -> dict[str, Any]:
    sidecar = _sidecar_for(path)
    if not sidecar.is_file():
        raise PanelError(f"missing provenance sidecar: {sidecar}")
    try:
        payload = json.loads(sidecar.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PanelError(f"unreadable provenance sidecar {sidecar}: {exc}") from exc
    if not isinstance(payload, dict):
        raise PanelError(f"provenance sidecar is not an object: {sidecar}")
    if payload.get("is_synthetic") is not False:
        raise PanelError(f"{sidecar}: is_synthetic must be false")
    missing = [field for field in REQUIRED_SERIES_FIELDS if not payload.get(field)]
    if missing:
        raise PanelError(f"{sidecar}: missing provenance fields {missing}")
    return payload


def load_series(path: Path) -> dict[str, Any]:
    """Validate one source CSV against its sidecar and return its dates/closes."""
    payload = _load_sidecar(path)
    if not path.is_file():
        raise PanelError(f"missing series file: {path}")
    actual_hash = sha256_file(path)
    recorded_hash = str(payload.get("sha256") or "")
    if not recorded_hash or actual_hash != recorded_hash:
        raise PanelError(
            f"{path.name}: sha256 mismatch (recorded={recorded_hash or 'none'}, "
            f"actual={actual_hash})"
        )

    frame = pd.read_csv(path)
    date_column = next(
        (name for name in ("date", "Date") if name in frame.columns), None
    )
    close_column = next(
        (name for name in ("close", "Close") if name in frame.columns), None
    )
    if date_column is None or close_column is None:
        raise PanelError(f"{path.name}: expected date/Date and close/Close columns")
    if frame[date_column].isna().any() or frame[close_column].isna().any():
        raise PanelError(f"{path.name}: NA values are not allowed")
    dates = pd.to_datetime(frame[date_column], utc=True).dt.date
    if dates.duplicated().any():
        raise PanelError(f"{path.name}: duplicate dates are not allowed")
    if not dates.is_monotonic_increasing:
        raise PanelError(f"{path.name}: dates are not sorted ascending")
    closes = pd.to_numeric(frame[close_column], errors="coerce")
    if closes.isna().any() or (closes <= 0).any():
        raise PanelError(f"{path.name}: close must be finite and positive")

    recorded_rows = payload.get("rows")
    if recorded_rows is not None and int(recorded_rows) != len(frame):
        raise PanelError(
            f"{path.name}: sidecar rows={recorded_rows} but CSV rows={len(frame)}"
        )
    start = dates.iloc[0].isoformat()
    end = dates.iloc[-1].isoformat()
    if payload.get("start") and str(payload["start"]) != start:
        raise PanelError(
            f"{path.name}: sidecar start={payload['start']} but CSV start={start}"
        )
    if payload.get("end") and str(payload["end"]) != end:
        raise PanelError(
            f"{path.name}: sidecar end={payload['end']} but CSV end={end}"
        )

    return {
        "symbol": symbol_for(path),
        "path": path,
        "sidecar": _sidecar_for(path),
        "sha256": actual_hash,
        "provenance": payload,
        "dates": list(dates),
        "closes": [float(value) for value in closes],
        "rows": len(frame),
        "start": start,
        "end": end,
    }


def _intersection_date_sets(series: list[dict[str, Any]]) -> list[Any]:
    common = set(series[0]["dates"])
    for item in series[1:]:
        common &= set(item["dates"])
    return sorted(common)


def build_panel(
    series_paths: list[Path] | None = None,
    panel_dir: Path = DEFAULT_PANEL_DIR,
    min_common_dates: int = MIN_COMMON_DATES,
    root: Path = ROOT,
) -> dict[str, Any]:
    """Build the common-calendar close panel and its manifest."""
    paths = series_paths if series_paths is not None else discover_series(root)
    if len(paths) < 2:
        raise PanelError(
            f"need at least two provenance-backed series, found {len(paths)}"
        )
    loaded = [load_series(path) for path in paths]
    common = _intersection_date_sets(loaded)
    if len(common) < min_common_dates:
        raise PanelError(
            f"common calendar has {len(common)} dates, need >= {min_common_dates}"
        )

    columns: dict[str, dict[Any, float]] = {}
    for item in loaded:
        columns[item["symbol"]] = dict(zip(item["dates"], item["closes"], strict=True))
    rows = []
    for date in common:
        row = {"date": date.isoformat()}
        for symbol, by_date in columns.items():
            row[symbol] = by_date[date]
        rows.append(row)
    panel = pd.DataFrame(rows).sort_values("date").reset_index(drop=True)
    if panel.isna().any().any():
        raise PanelError("internal error: panel contains NA")

    panel_dir.mkdir(parents=True, exist_ok=True)
    panel_path = panel_dir / PANEL_NAME
    panel.to_csv(panel_path, index=False, float_format="%.10g")
    panel_hash = sha256_file(panel_path)

    manifest = {
        "schema": SCHEMA,
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "panel": {
            "path": str(panel_path.relative_to(root)),
            "sha256": panel_hash,
            "rows": len(panel),
            "start": str(panel["date"].iloc[0]),
            "end": str(panel["date"].iloc[-1]),
        },
        "common_calendar": {
            "dates": len(common),
            "rule": "intersection of source dates; no fill, no forward-fill",
        },
        "series": [
            {
                "symbol": item["symbol"],
                "path": str(item["path"].relative_to(root)),
                "sidecar": str(item["sidecar"].relative_to(root)),
                "sha256": item["sha256"],
                "rows": item["rows"],
                "start": item["start"],
                "end": item["end"],
                "source": item["provenance"]["source"],
                "venue": item["provenance"]["venue"],
                "timezone": item["provenance"]["timezone"],
                "timestamp_convention": item["provenance"]["timestamp_convention"],
                "schema_version": item["provenance"]["schema_version"],
                "ingested_at": item["provenance"]["ingested_at"],
            }
            for item in loaded
        ],
    }
    manifest_path = panel_dir / MANIFEST_NAME
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def _panel_columns(series: list[dict[str, Any]]) -> list[str]:
    return ["date", *[item["symbol"] for item in series]]


def verify_panel(panel_dir: Path = DEFAULT_PANEL_DIR, root: Path = ROOT) -> list[str]:
    """Return every reason the panel does not match its recorded provenance."""
    problems: list[str] = []
    manifest_path = panel_dir / MANIFEST_NAME
    if not manifest_path.is_file():
        return [f"missing manifest: {manifest_path}; run --build first"]
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"unreadable manifest {manifest_path}: {exc}"]
    if manifest.get("schema") != SCHEMA:
        problems.append(
            f"manifest schema is {manifest.get('schema')!r}, expected {SCHEMA!r}"
        )

    series_entries = manifest.get("series")
    if not isinstance(series_entries, list) or len(series_entries) < 2:
        return problems + ["manifest must record at least two series"]
    loaded: list[dict[str, Any]] = []
    for entry in series_entries:
        try:
            rel = Path(str(entry.get("path")))
            path = (root / rel).resolve()
            if root.resolve() not in path.parents and path != root.resolve():
                problems.append(f"series path escapes repository: {rel}")
                continue
            item = load_series(path)
        except PanelError as exc:
            problems.append(f"{entry.get('symbol')}: {exc}")
            continue
        if item["symbol"] != entry.get("symbol"):
            problems.append(
                f"{path.name}: symbol={item['symbol']} but manifest={entry.get('symbol')}"
            )
        if item["sha256"] != entry.get("sha256"):
            problems.append(
                f"{item['symbol']}: sha256 mismatch (manifest={entry.get('sha256')}, "
                f"actual={item['sha256']})"
            )
        loaded.append(item)

    panel_entry = manifest.get("panel") or {}
    panel_path = root / str(panel_entry.get("path") or "")
    if not panel_path.is_file():
        return problems + [f"missing panel: {panel_path}"]
    actual_panel_hash = sha256_file(panel_path)
    if actual_panel_hash != panel_entry.get("sha256"):
        problems.append(
            f"panel sha256 mismatch (manifest={panel_entry.get('sha256')}, "
            f"actual={actual_panel_hash})"
        )
    try:
        frame = pd.read_csv(panel_path)
    except Exception as exc:  # pragma: no cover - malformed file
        return problems + [f"unreadable panel {panel_path}: {exc}"]

    expected_columns = _panel_columns(loaded)
    missing_columns = [name for name in expected_columns if name not in frame.columns]
    if missing_columns:
        problems.append(f"panel missing columns {missing_columns}")
    if "date" not in frame.columns:
        return problems + ["panel has no date column"]
    if frame["date"].duplicated().any():
        problems.append("panel has duplicate dates")
    if frame.isna().any().any():
        problems.append("panel has NA values")

    common = _intersection_date_sets(loaded) if len(loaded) >= 2 else []
    panel_dates = pd.to_datetime(frame["date"], utc=True).dt.date.tolist()
    if panel_dates != [date.isoformat() for date in common] and panel_dates != common:
        missing = sorted(set(common) - set(panel_dates))[:3]
        extra = sorted(set(panel_dates) - set(common))[:3]
        problems.append(
            f"panel dates are not the common calendar "
            f"(missing={missing}, extra={extra})"
        )
    if len(panel_dates) != int(panel_entry.get("rows", -1)):
        problems.append(
            f"panel rows={len(panel_dates)} but manifest rows={panel_entry.get('rows')}"
        )
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--build", action="store_true", help="build the panel from discovered series"
    )
    parser.add_argument(
        "--verify", action="store_true", help="verify the panel against its manifest"
    )
    parser.add_argument("--panel-dir", default=str(DEFAULT_PANEL_DIR))
    parser.add_argument("--min-common-dates", type=int, default=MIN_COMMON_DATES)
    args = parser.parse_args(argv)
    if not (args.build or args.verify):
        parser.error("choose --build or --verify")
    panel_dir = Path(args.panel_dir)

    try:
        if args.build:
            manifest = build_panel(panel_dir=panel_dir, min_common_dates=args.min_common_dates)
            print(
                f"BUILD PASS: {manifest['panel']['rows']} rows, "
                f"{len(manifest['series'])} series, "
                f"{manifest['panel']['start']}..{manifest['panel']['end']}, "
                f"sha256={manifest['panel']['sha256']}"
            )
        if args.verify:
            problems = verify_panel(panel_dir)
            if problems:
                print("VERIFY FAIL")
                for problem in problems:
                    print(f"  - {problem}")
                return 1
            print("VERIFY PASS: panel matches every recorded source hash and the common calendar")
    except PanelError as exc:
        print(f"PANEL FAIL: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
