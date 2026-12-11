"""Tests for readiness_score.py baseline mechanism (T10.7)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "readiness_score.py"
PYTHON = sys.executable


def _run(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [PYTHON, str(SCRIPT)] + args,
        cwd=str(cwd or REPO),
        capture_output=True,
        text=True,
    )


def _parse_json_output(output: str) -> dict:
    """Extract JSON from mixed table+JSON output."""
    for line in output.splitlines():
        line = line.strip()
        if line.startswith("{"):
            return json.loads(line)
    # If --json flag used, entire output is JSON
    return json.loads(output.strip())


def test_save_baseline_creates_file(tmp_path: Path):
    """--save-baseline writes a valid JSON baseline file."""
    baseline_path = tmp_path / "baseline.json"
    result = _run(["--save-baseline", str(baseline_path)])
    assert result.returncode == 0
    assert baseline_path.exists()

    # Validate it's proper JSON with expected keys
    data = json.loads(baseline_path.read_text())
    assert "score" in data
    assert "verdict" in data
    assert "hard_gates_ok" in data
    assert "criteria" in data
    assert isinstance(data["criteria"], list)
    assert len(data["criteria"]) > 0


def test_compare_against_same_baseline_exits_zero(tmp_path: Path):
    """Comparing against identical baseline exits 0 (no regression)."""
    baseline_path = tmp_path / "baseline.json"
    _run(["--save-baseline", str(baseline_path)])

    result = _run(["--compare", str(baseline_path)])
    assert result.returncode == 0
    assert "Verdict REGRESSED: False" in result.stdout
    assert "Score delta:" in result.stdout


def test_compare_regression_exits_nonzero(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """If baseline has GO and current would be NO-GO, exit non-zero."""
    # Create a fake baseline with GO verdict
    baseline = {
        "score": 100.0,
        "verdict": "CAPITAL: GO",
        "hard_gates_ok": True,
        "missing_evidence": [],
        "criteria": [
            {"criterion": "oos_profit_factor>=1.30 (net basis)", "weight": 20.0, "points": 20.0, "gate": True, "detail": "ok"},
            {"criterion": "oos_trades>=200 (net basis)", "weight": 15.0, "points": 15.0, "gate": True, "detail": "ok"},
            {"criterion": "admitted strategy clears OOS bar", "weight": 20.0, "points": 20.0, "gate": True, "detail": "ok"},
            {"criterion": "no open capital-blocking gap", "weight": 20.0, "points": 20.0, "gate": True, "detail": "ok"},
            {"criterion": "TRUTH.md capital verdict", "weight": 10.0, "points": 10.0, "gate": True, "detail": "ok"},
        ],
    }
    baseline_path = tmp_path / "baseline.json"
    baseline_path.write_text(json.dumps(baseline))

    # Current repo state is NO-GO (real repo has NO-GO)
    result = _run(["--compare", str(baseline_path)])
    assert result.returncode == 1
    assert "Verdict REGRESSED: True" in result.stdout


def test_no_flags_output_unchanged(tmp_path: Path):
    """Running with no flags produces identical output to before (table + trailing JSON)."""
    result = _run([])
    # Should have table output
    assert "oos_profit_factor" in result.stdout or "CAPITAL:" in result.stdout
    # Should have trailing JSON
    assert result.stdout.strip().endswith("}")
    # Exit code based on verdict (current repo is NO-GO)
    assert result.returncode in (0, 1)


def test_compare_missing_baseline_exits_2():
    """--compare with non-existent baseline exits 2."""
    result = _run(["--compare", "nonexistent.json"])
    assert result.returncode == 2
    assert "ERROR: baseline not found" in result.stdout


def test_baseline_default_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Default baseline path is data/readiness_baseline.json relative to --root."""
    # Change to tmp_path as root
    data_dir = tmp_path / "data"
    data_dir.mkdir()

    # Save with default (no path given) - but we need to pass --root
    result = _run(["--root", str(tmp_path), "--save-baseline", ""])
    # Should use default path
    default_baseline = data_dir / "readiness_baseline.json"
    assert default_baseline.exists()


def test_compare_shows_per_criterion_deltas(tmp_path: Path):
    """Delta report shows per-criterion changes."""
    baseline_path = tmp_path / "baseline.json"
    _run(["--save-baseline", str(baseline_path)])

    result = _run(["--compare", str(baseline_path)])
    assert result.returncode == 0
    # Should show per-criterion deltas
    assert "Per-criterion deltas:" in result.stdout
    assert "UNCHANGED" in result.stdout or "unchanged" in result.stdout.lower()


def test_diff_alias_uses_default_baseline(tmp_path: Path):
    """--diff compares against <root>/data/readiness_baseline.json."""
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    saved = _run(["--root", str(tmp_path), "--save-baseline", ""])
    assert saved.returncode == 0
    assert (data_dir / "readiness_baseline.json").exists()

    result = _run(["--root", str(tmp_path), "--diff"])
    assert result.returncode == 0
    assert "READINESS DELTA REPORT" in result.stdout
    assert "Verdict REGRESSED: False" in result.stdout


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))