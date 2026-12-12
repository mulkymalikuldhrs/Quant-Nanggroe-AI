"""F-05: the OOS producer refuses a cache without a matching identity sidecar."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pandas as pd
import pytest

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build_oos_evidence_v2.py"


def _producer():
    spec = importlib.util.spec_from_file_location("oos_v2", _SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _csv(tmp_path: Path) -> Path:
    path = tmp_path / "bars.csv"
    pd.DataFrame({
        "date": pd.date_range("2026-01-01", periods=3, freq="h"),
        "open": [1.0, 1.1, 1.2], "high": [1.0, 1.1, 1.2],
        "low": [1.0, 1.1, 1.2], "close": [1.0, 1.1, 1.2],
    }).to_csv(path, index=False)
    return path


def test_absent_sidecar_is_refused(tmp_path):
    mod = _producer()
    with pytest.raises(SystemExit, match="no provenance sidecar"):
        mod.verify_provenance(_csv(tmp_path))


def test_mismatched_sha_is_refused(tmp_path):
    mod = _producer()
    path = _csv(tmp_path)
    mod.stamp_provenance(path)
    path.write_text(path.read_text() + "\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="sha256 mismatch"):
        mod.verify_provenance(path)


def test_matching_sidecar_is_accepted_but_inadmissible(tmp_path):
    mod = _producer()
    path = _csv(tmp_path)
    mod.stamp_provenance(path)
    provenance = mod.verify_provenance(path)
    assert provenance["admission_eligible"] is False
    assert provenance["venue_provenance"] == "UNVERIFIED"
