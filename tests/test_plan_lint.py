"""Negative controls for plan_lint fail-closed rules."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("plan_lint", ROOT / "plan" / "plan_lint.py")
assert _spec and _spec.loader
plan_lint = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(plan_lint)


def _task(tid: str = "T.1", status: str = "done", deps: list[str] | None = None) -> dict:
    return {
        "id": tid,
        "wave": "W0",
        "pod": "P1",
        "title": tid,
        "status": status,
        "deps": deps or [],
        "write_scope": ["evidence.md"],
        "context": ["evidence.md"],
        "checklist": [
            ["make", "test -f evidence.md", "exists"],
            ["check", "test -s evidence.md", "non-empty"],
        ],
        "acceptance": [["test -s evidence.md", "exit 0"]],
        "negative_control": "test_missing",
        "owner": "OMP",
        "priority": 1,
        "inputs": ["evidence.md"],
        "updated_at": "2026-11-25",
        "done_evidence": ["evidence.md"],
        "completed_at": "2026-11-25",
    }


def _plan(tasks: list[dict], wave: dict | None = None) -> dict:
    domains = [{"id": d, "name": d, "weight": 1, "tasks": []} for d in plan_lint.MONEY_DOMAINS]
    domains[0]["tasks"] = [t["id"] for t in tasks]
    return {
        "meta": {},
        "tasks": tasks,
        "waves": [wave or {
            "id": "W0",
            "status": "pending",
            "gate": {"command": "python scripts/quality_gate.py", "expected": "exit 0", "evidence": []},
            "tasks": [t["id"] for t in tasks],
        }],
        "domains": domains,
    }


def _run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, plan: dict) -> int:
    (tmp_path / "evidence.md").write_text("evidence\n", encoding="utf-8")
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan), encoding="utf-8")
    monkeypatch.setattr(plan_lint, "PLAN", path)
    monkeypatch.setattr(plan_lint, "REPO", tmp_path)
    return plan_lint.main()


def test_valid_plan_passes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert _run(tmp_path, monkeypatch, _plan([_task()])) == 0


def test_external_rust_evidence_warns_when_sibling_absent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("QNA_RUST_ROOT", str(tmp_path / "absent_rust"))
    task = _task()
    task["done_evidence"] = ["qna_rust/COVERAGE.csv"]
    assert _run(tmp_path, monkeypatch, _plan([task])) == 0


def test_done_with_blocked_dep_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    a = _task("T.1", "blocked")
    a["blocked_reason"] = "missing data"
    b = _task("T.2", "done", ["T.1"])
    assert _run(tmp_path, monkeypatch, _plan([a, b])) == 1


def test_prose_evidence_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    task = _task()
    task["done_evidence"] = ["all tests passed"]
    assert _run(tmp_path, monkeypatch, _plan([task])) == 1


def test_missing_completed_at_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    task = _task()
    task.pop("completed_at")
    assert _run(tmp_path, monkeypatch, _plan([task])) == 1


def test_wave_done_with_pending_task_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    wave = {
        "id": "W0",
        "status": "done",
        "gate": {"command": "python scripts/quality_gate.py", "expected": "exit 0", "evidence": ["evidence.md"]},
        "tasks": ["T.1"],
    }
    assert _run(tmp_path, monkeypatch, _plan([_task("T.1", "pending")], wave)) == 1


def test_fail_open_gate_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    wave = {
        "id": "W0",
        "status": "pending",
        "gate": {"command": "python scripts/quality_gate.py || true", "expected": "exit 0", "evidence": []},
        "tasks": ["T.1"],
    }
    assert _run(tmp_path, monkeypatch, _plan([_task("T.1", "pending")], wave)) == 1


def test_bare_plan_lint_gate_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    wave = {
        "id": "W0",
        "status": "pending",
        "gate": {"command": "python plan/plan_lint.py", "expected": "exit 0", "evidence": []},
        "tasks": ["T.1"],
    }
    assert _run(tmp_path, monkeypatch, _plan([_task("T.1", "pending")], wave)) == 1


def test_q_wave_alias_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    wave = {
        "id": "Q0",
        "status": "pending",
        "gate": {"command": "python scripts/verify_q_gate.py Q0", "expected": "exit 0", "evidence": [], "negative_control": "x"},
        "tasks": ["T.1"],
    }
    assert _run(tmp_path, monkeypatch, _plan([_task("T.1", "pending")], wave)) == 1


def test_blocked_without_reason_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    task = _task("T.1", "blocked")
    assert _run(tmp_path, monkeypatch, _plan([task])) == 1


def test_ready_with_blocked_dep_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    a = _task("T.1", "blocked")
    a["blocked_reason"] = "missing"
    b = _task("T.2", "ready", ["T.1"])
    assert _run(tmp_path, monkeypatch, _plan([a, b])) == 1
