"""Self-evaluation cadence wiring in AutonomousPipeline.run().

engine.analytics.self_eval.record() had no production caller, so /self-eval
always reported "missing". `_run_self_eval()` now refreshes the persisted
record on a staleness gate. These tests pin the wiring contract:

* missing state -> record() runs and writes the state file;
* fresh state -> skipped, nothing rewritten;
* corrupt state -> fail closed: reported as unreadable, never overwritten;
* staleness gate honors QNA_SELF_EVAL_INTERVAL_S.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from quant_nanggroe.engine.agentic.autonomous import AutonomousPipeline
from quant_nanggroe.engine.analytics import self_eval as self_eval_engine
from quant_nanggroe.engine.analytics.self_eval import SCHEMA_VERSION


def _write_state(path: Path, generated_at: str | None, content: dict | None = None) -> None:
    payload = content or {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at,
        "window_days": 30,
        "min_samples": 10,
        "required_samples": 10,
        "drift_margin": 0.0,
        "baseline_source": "none",
        "state": "insufficient_data",
        "reason": "seeded for test",
        "window": {"days": 30, "start": None, "end": None},
        "inputs": {"rows_received": 0, "rows_used": 0, "rows_skipped_unmeasured": 0,
                   "rows_skipped_unstamped": 0, "rows_skipped_out_of_window": 0,
                   "journal_db": None, "journal_total_trades": None},
        "strategies": {}, "flagged": [], "blocked": [], "insufficient": [], "proposals": [],
    }
    path.write_text(json.dumps(payload), encoding="utf-8")


def _pipeline() -> AutonomousPipeline:
    return object.__new__(AutonomousPipeline)


def test_runs_when_state_missing(tmp_path, monkeypatch):
    path = tmp_path / "self_eval_state.json"
    assert not path.exists()
    monkeypatch.setattr("quant_nanggroe.engine.analytics.self_eval.DEFAULT_STATE_PATH", path)

    result = _pipeline()._run_self_eval()

    assert result["ran"] is True, result
    assert path.exists()
    state = json.loads(path.read_text(encoding="utf-8"))
    assert state["schema_version"] == SCHEMA_VERSION
    assert state["inputs"]["journal_db"] is not None


def test_skips_when_state_fresh(tmp_path, monkeypatch):
    path = tmp_path / "self_eval_state.json"
    now = datetime.now(timezone.utc).isoformat()
    _write_state(path, now)
    before = path.read_bytes()
    monkeypatch.setattr("quant_nanggroe.engine.analytics.self_eval.DEFAULT_STATE_PATH", path)

    result = _pipeline()._run_self_eval()

    assert result["ran"] is False, result
    assert result["reason"] == "record is fresh"
    assert path.read_bytes() == before  # nothing rewritten


def test_runs_when_state_stale(tmp_path, monkeypatch):
    path = tmp_path / "self_eval_state.json"
    old = (datetime.now(timezone.utc) - timedelta(days=8)).isoformat()
    _write_state(path, old)
    monkeypatch.setattr("quant_nanggroe.engine.analytics.self_eval.DEFAULT_STATE_PATH", path)

    result = _pipeline()._run_self_eval()

    assert result["ran"] is True, result
    assert path.exists()


def test_corrupt_state_fail_closed(tmp_path, monkeypatch):
    path = tmp_path / "self_eval_state.json"
    path.write_text("{ not valid json", encoding="utf-8")
    before = path.read_bytes()
    monkeypatch.setattr("quant_nanggroe.engine.analytics.self_eval.DEFAULT_STATE_PATH", path)

    result = _pipeline()._run_self_eval()

    assert result["ran"] is False, result
    assert "unreadable" in result["reason"]
    assert path.read_bytes() == before  # never overwritten with fresh baselines


def test_api_payload_serves_record_after_run(tmp_path, monkeypatch):
    path = tmp_path / "self_eval_state.json"
    monkeypatch.setattr("quant_nanggroe.engine.analytics.self_eval.DEFAULT_STATE_PATH", path)

    _pipeline()._run_self_eval()

    payload = self_eval_engine.api_payload(path, now=datetime.now(timezone.utc))
    assert payload["error"] is None
    assert "usable" in payload
    assert "state" in payload
