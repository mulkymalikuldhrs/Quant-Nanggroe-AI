"""Tests for scripts/readiness_score.py — evidence-only capital verdict."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "readiness_score.py"

PERMISSION = "data/trading_permission.json"
GAPS = "docs/GAPS.md"
TRUTH = "TRUTH.md"
PLAN = "plan/qna_plan.json"
KILL_SWITCH = "quant_nanggroe/engine/risk/kill_switch.py"
CIRCUIT = "quant_nanggroe/engine/core/circuit_breaker.py"

GOOD_ENTRY = {
    "oos_profit_factor": 1.5,
    "oos_trades": 450,
    "oos_profit_factor_basis": "net",
    "evidence_schema": "v2",
}


def _write(root: Path, rel: str, text: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def _build(root: Path, *, entry: dict | None = None) -> None:
    """Lay down a complete evidence tree. Every hard gate satisfiable."""
    perm = {
        "version": 1,
        "measured": {"journal_trades": 900},
        "promotion_criteria": {
            "min_oos_profit_factor": 1.3,
            "min_oos_trades": 200,
        },
        "strategies": {} if entry is None else {"s1": entry},
    }
    _write(root, PERMISSION, json.dumps(perm))
    _write(root, GAPS, "# Gaps\n\nNo open gap blocks capital.\n")
    _write(root, TRUTH, "# TRUTH\n\nCapital verdict: GO.\n")
    _write(root, PLAN, json.dumps({
        "tasks": [{"id": "T1", "status": "done", "done_evidence": ["TRUTH.md"]}],
    }))
    _write(root, KILL_SWITCH, "class KillSwitch: pass\n")
    _write(root, CIRCUIT, "class CircuitBreaker: pass\n")
    _write(root, "tests/test_kill_switch_a.py", "def test_a(): pass\n")
    _write(root, "tests/test_entrypoint_kill_switch.py", "def test_b(): pass\n")


def _run(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root)],
        capture_output=True,
        text=True,
    )


def _score(root: Path) -> tuple[str, dict]:
    result = _run(root)
    out = result.stdout
    verdict = "GO" if "CAPITAL: GO" in out else "NO-GO"
    payload = json.loads(out[out.index("{"):out.rindex("}") + 1])
    return verdict, payload


def test_empty_evidence_is_no_go(tmp_path):
    """No artifacts at all: zero points, no gate can pass, NO-GO."""
    result = _run(tmp_path)
    assert result.returncode == 1
    assert "CAPITAL: NO-GO" in result.stdout
    payload = json.loads(
        result.stdout[result.stdout.index("{"):result.stdout.rindex("}") + 1]
    )
    assert payload["score"] == 0
    assert payload["hard_gates_ok"] is False
    # Missing evidence must be named, not silently scored as a pass.
    assert any(PERMISSION in m for m in payload["missing_evidence"])


def test_all_hard_gates_met_is_go(tmp_path):
    """Complete evidence and every hard gate satisfied -> GO."""
    _build(tmp_path, entry=GOOD_ENTRY)
    result = _run(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "CAPITAL: GO" in result.stdout
    payload = json.loads(
        result.stdout[result.stdout.index("{"):result.stdout.rindex("}") + 1]
    )
    assert payload["hard_gates_ok"] is True
    assert payload["score"] > 0
    hard = [c for c in payload["criteria"] if c["hard"]]
    assert all(c["gate"] is True for c in hard)


@pytest.mark.parametrize(
    "mutate",
    [
        pytest.param(lambda r: r["strategies"]["s1"].update(oos_profit_factor=1.29),
                     id="profit_factor_below_floor"),
        pytest.param(lambda r: r["strategies"]["s1"].update(oos_trades=199),
                     id="trades_below_floor"),
        pytest.param(lambda r: r["strategies"]["s1"].update(oos_profit_factor_basis="gross"),
                     id="basis_not_net"),
    ],
)
def test_one_failing_hard_gate_forces_no_go(tmp_path, mutate):
    """Perfect soft criteria cannot rescue a single failed hard gate."""
    _build(tmp_path, entry=dict(GOOD_ENTRY))
    perm_path = tmp_path / PERMISSION
    perm = json.loads(perm_path.read_text(encoding="utf-8"))
    mutate(perm)
    perm_path.write_text(json.dumps(perm), encoding="utf-8")

    result = _run(tmp_path)
    assert result.returncode == 1
    assert "CAPITAL: NO-GO" in result.stdout
    payload = json.loads(
        result.stdout[result.stdout.index("{"):result.stdout.rindex("}") + 1]
    )
    assert payload["hard_gates_ok"] is False
    # Soft criteria still earned their points -- the score is not the gate.
    soft = [c for c in payload["criteria"] if not c["hard"]]
    assert sum(c["points"] for c in soft) > 0


def test_open_capital_gap_in_gaps_md_forces_no_go(tmp_path):
    _build(tmp_path, entry=GOOD_ENTRY)
    _write(tmp_path, GAPS, "# Gaps\n\nCAPITAL: deployment blocked on custody review.\n")
    result = _run(tmp_path)
    assert result.returncode == 1
    assert "CAPITAL: NO-GO" in result.stdout


def test_json_output_has_command_per_point(tmp_path):
    """Every scored row carries the command that produced it."""
    _build(tmp_path, entry=GOOD_ENTRY)
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(tmp_path), "--json"],
        capture_output=True, text=True,
    )
    payload = json.loads(result.stdout)
    assert payload["criteria"]
    assert all(c["cmd"] for c in payload["criteria"])
    assert all(c["weight"] > 0 for c in payload["criteria"])


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))