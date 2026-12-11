"""W13 gate command: `run_wf_validation.py --check-evidence` must refuse bad evidence."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import run_wf_validation as rwv  # noqa: E402


def _write_evidence(root: Path, name: str, payload: dict) -> None:
    d = root / "data" / "oos_evidence"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.json").write_text(json.dumps(payload), encoding="utf-8")


def _good_payload() -> dict:
    folds = [
        {
            "index": i,
            "test": {"oos_pf_net": 1.2, "oos_trades": 50, "bars": 100},
        }
        for i in range(3)
    ]
    return {
        "schema": "qna.oos_evidence.v2",
        "execution_model": {"entry_convention": "next_bar_open"},
        "data_source": {
            "sha256": "0" * 64,
            "venue_provenance": "TEST",
            "authenticity_verdict": "CLEAN",
            "admission_eligible": True,
        },
        "folds": folds,
        "aggregate": {
            "oos_pf_net": 1.2,
            "oos_trades": 150,
            "oos_gross_profit": 1800.0,
            "oos_gross_loss": 1500.0,
            "is_pf_net": 1.1,
            "walk_forward_efficiency": 1.09,
        },
        "admission_decision": "GATE_FAILED",
    }


def test_good_evidence_passes(tmp_path, monkeypatch):
    monkeypatch.setattr(rwv, "ROOT", tmp_path)
    _write_evidence(tmp_path, "ok", _good_payload())
    assert rwv.check_evidence() == 0


def test_no_evidence_refuses(tmp_path, monkeypatch):
    monkeypatch.setattr(rwv, "ROOT", tmp_path)
    assert rwv.check_evidence() == 1


def test_missing_folds_refuses(tmp_path, monkeypatch):
    monkeypatch.setattr(rwv, "ROOT", tmp_path)
    payload = _good_payload()
    payload["folds"] = []
    _write_evidence(tmp_path, "flat", payload)
    assert rwv.check_evidence() == 1


def test_non_finite_fold_pf_refuses(tmp_path, monkeypatch):
    monkeypatch.setattr(rwv, "ROOT", tmp_path)
    payload = _good_payload()
    payload["folds"][0]["test"]["oos_pf_net"] = "nan"
    _write_evidence(tmp_path, "nan", payload)
    assert rwv.check_evidence() == 1


def test_wrong_schema_refuses(tmp_path, monkeypatch):
    monkeypatch.setattr(rwv, "ROOT", tmp_path)
    payload = _good_payload()
    payload["schema"] = "v1"
    _write_evidence(tmp_path, "v1", payload)
    assert rwv.check_evidence() == 1
