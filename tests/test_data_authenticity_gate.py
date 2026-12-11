"""Negative controls for the dataset provenance gate (blueprint §6)."""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_MODULE_PATH = ROOT / "scripts" / "data_authenticity_gate.py"
_spec = importlib.util.spec_from_file_location("data_authenticity_gate", _MODULE_PATH)
gate = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
sys.modules.setdefault("data_authenticity_gate", gate)
_spec.loader.exec_module(gate)

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


def record(**overrides):
    base = {
        "dataset_id": "xauusd-m15-mt5",
        "source": "MT5 export via MT5X",
        "venue": "Exness",
        "timezone": "Etc/UTC",
        "timestamp_convention": "open",
        "schema_version": "v1",
        "ingested_at": "2026-11-30T08:00:00Z",
        "is_synthetic": False,
        "checks": {"ohlc_invariants": True, "calendar": True, "gap_continuity": True},
    }
    base.update(overrides)
    return base


def test_complete_provenance_is_usable():
    verdict = gate.validate_dataset(record(), now=NOW)
    assert verdict.usable, verdict.reason_codes


def test_unattributed_dataset_refused():
    meta = record()
    meta.pop("source")
    verdict = gate.validate_dataset(meta, now=NOW)
    assert not verdict.usable
    assert any(code.startswith(gate.MISSING_FIELD) and "source" in code for code in verdict.reason_codes)


def test_blank_venue_refused():
    verdict = gate.validate_dataset(record(venue="   "), now=NOW)
    assert not verdict.usable
    assert any(code.startswith(gate.BLANK_FIELD) and "venue" in code for code in verdict.reason_codes)


def test_synthetic_data_refused():
    verdict = gate.validate_dataset(record(is_synthetic=True), now=NOW)
    assert not verdict.usable
    assert gate.SYNTHETIC_DECLARED in verdict.reason_codes


def test_missing_synthetic_declaration_refused():
    meta = record()
    meta.pop("is_synthetic")
    verdict = gate.validate_dataset(meta, now=NOW)
    assert not verdict.usable
    assert any(code.startswith(gate.MISSING_FIELD) and "is_synthetic" in code for code in verdict.reason_codes)


def test_unparseable_timezone_refused():
    verdict = gate.validate_dataset(record(timezone="Mars/Olympus"), now=NOW)
    assert not verdict.usable
    assert any(code.startswith(gate.INVALID_TIMEZONE) for code in verdict.reason_codes)


def test_future_ingestion_refused():
    verdict = gate.validate_dataset(record(ingested_at="2027-01-01T00:00:00Z"), now=NOW)
    assert not verdict.usable
    assert gate.FUTURE_INGESTED_AT in verdict.reason_codes


def test_failed_authenticity_check_refused():
    verdict = gate.validate_dataset(record(checks={"ohlc_invariants": True, "gap_continuity": False}), now=NOW)
    assert not verdict.usable
    assert any(code.startswith(gate.AUTHENTICITY_CHECK_FAILED) for code in verdict.reason_codes)


def test_no_checks_refused():
    verdict = gate.validate_dataset(record(checks={}), now=NOW)
    assert not verdict.usable
    assert gate.NO_AUTHENTICITY_CHECKS in verdict.reason_codes


def test_require_authentic_raises_with_verdict():
    with pytest.raises(gate.DataAuthenticityError) as excinfo:
        gate.require_authentic(record(is_synthetic=True), now=NOW)
    assert gate.SYNTHETIC_DECLARED in excinfo.value.verdict.reason_codes


def test_cli_exit_codes(tmp_path):
    good = tmp_path / "good.json"
    good.write_text(json.dumps(record()), encoding="utf-8")
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(record(is_synthetic=True)), encoding="utf-8")
    assert gate.main([str(good)]) == 0
    assert gate.main([str(bad)]) == 1
