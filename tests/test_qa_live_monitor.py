"""Tests for scripts/qa_live_monitor.py.

The monitor's job is to tell an operator "this tick is clean" or "this tick has
an anomaly". The failures that matter are a missed 5xx/429 and a tail that
re-reads old lines (double counting) or misses appended ones.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def _module():
    path = REPO / "scripts" / "qa_live_monitor.py"
    spec = importlib.util.spec_from_file_location("qa_live_monitor", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _module()


def test_classify_line_separates_anomalies_from_refusals():
    assert M.classify_line('{"status": 200, "path": "/health"}') == "ok"
    assert M.classify_line('{"status": 404, "path": "/api/stale"}') == "ok"
    assert M.classify_line('{"status": 503, "path": "/api/portfolio"}') == "ok"
    assert M.classify_line('{"status": 429, "path": "/api/trading"}') == "anomaly"
    assert M.classify_line('{"status": 500, "path": "/api/x"}') == "anomaly"
    assert M.classify_line('{"status": 502, "path": "/api/x"}') == "anomaly"
    assert M.classify_line("Traceback (most recent call last):") == "anomaly"
    assert M.classify_line("plain startup banner") == "ignore"


def test_log_tail_reads_only_new_bytes(tmp_path, monkeypatch):
    root = tmp_path / "logs"
    log_dir = root / "api" / "market" / "OK"
    log_dir.mkdir(parents=True)
    log = log_dir / "day.log"
    log.write_text('{"status": 200}\n', encoding="utf-8")
    monkeypatch.setattr(M, "ROOT", tmp_path)

    tail = M.LogTail(roots=("logs",))
    first = tail.drain()
    assert (first["lines"], first["ok"]) == (1, 1)

    log.write_text(
        '{"status": 200}\nboot banner without a status\n{"status": 500}\n',
        encoding="utf-8",
    )
    second = tail.drain()
    assert (second["lines"], second["ok"], second["ignore"], second["anomaly"]) == (
        2, 0, 1, 1,
    )

    assert tail.drain()["lines"] == 0

    log.write_text('{"status": 200}\n', encoding="utf-8")  # truncation/rotation
    third = tail.drain()
    assert (third["lines"], third["ok"]) == (1, 1)


def test_probe_reports_unreachable_service_as_zero():
    status, _ms = M.probe("http://127.0.0.1:1/health", timeout=1.0)

    assert status == 0
