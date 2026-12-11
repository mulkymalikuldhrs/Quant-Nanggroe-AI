"""Negative controls for the fail-closed Q-gate checker."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("verify_q_gate", ROOT / "scripts" / "verify_q_gate.py")
assert _spec and _spec.loader
verify_q_gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(verify_q_gate)


def _artifact(text: str = "## Gate evidence\n- Gate: Q0\n- Result: PASS\n") -> str:
    return text


def _plan(root: Path, status: str = "done", evidence: list[str] | None = None,
          gate_id: str = "Q0") -> Path:
    plan = {
        "waves": [
            {
                "id": "Q0",
                "tasks": ["Q0.1"],
                "gate": {"id": gate_id, "command": "python scripts/verify_q_gate.py Q0", "expected": "exit 0", "evidence": ["evidence.md"]},
            }
        ],
        "tasks": [
            {
                "id": "Q0.1",
                "wave": "Q0",
                "status": status,
                "done_evidence": evidence if evidence is not None else ["artifact.md"],
                "blocked_reason": "not yet" if status == "deferred" else None,
            }
        ],
    }
    path = root / "plan.json"
    path.write_text(json.dumps(plan), encoding="utf-8")
    return path


def _run(root: Path, plan: Path, *args: str) -> int:
    return verify_q_gate.main([args[0], "--plan", str(plan), "--root", str(root), *args[1:]])


def _write(root: Path, name: str, text: str) -> None:
    (root / name).write_text(text, encoding="utf-8")


def test_valid_fixture_passes(tmp_path: Path) -> None:
    _write(tmp_path, "artifact.md", _artifact())
    _write(tmp_path, "evidence.md", "gate evidence\n")
    plan = _plan(tmp_path)
    assert _run(tmp_path, plan, "Q0") == 0


def test_empty_artifact_fails(tmp_path: Path) -> None:
    _write(tmp_path, "artifact.md", "")
    _write(tmp_path, "evidence.md", "gate evidence\n")
    plan = _plan(tmp_path)
    assert _run(tmp_path, plan, "Q0") == 1


def test_missing_artifact_fails(tmp_path: Path) -> None:
    _write(tmp_path, "evidence.md", "gate evidence\n")
    plan = _plan(tmp_path)
    assert _run(tmp_path, plan, "Q0") == 1


def test_missing_evidence_block_fails(tmp_path: Path) -> None:
    _write(tmp_path, "artifact.md", "# Artifact\n\nNo block here.\n")
    _write(tmp_path, "evidence.md", "gate evidence\n")
    plan = _plan(tmp_path)
    assert _run(tmp_path, plan, "Q0") == 1


def test_placeholder_fails(tmp_path: Path) -> None:
    _write(tmp_path, "artifact.md", _artifact("## Gate evidence\n- Gate: Q0\n- Result: PASS\nTODO\n"))
    _write(tmp_path, "evidence.md", "gate evidence\n")
    plan = _plan(tmp_path)
    assert _run(tmp_path, plan, "Q0") == 1


def test_deferred_without_reason_fails(tmp_path: Path) -> None:
    _write(tmp_path, "artifact.md", _artifact())
    _write(tmp_path, "evidence.md", "gate evidence\n")
    plan = _plan(tmp_path, status="deferred", evidence=[])
    data = json.loads(plan.read_text(encoding="utf-8"))
    data["tasks"][0]["blocked_reason"] = ""
    plan.write_text(json.dumps(data), encoding="utf-8")
    assert _run(tmp_path, plan, "Q0") == 1


def test_gate_requires_done_status(tmp_path: Path) -> None:
    _write(tmp_path, "artifact.md", _artifact())
    _write(tmp_path, "evidence.md", "gate evidence\n")
    plan = _plan(tmp_path, status="review")
    assert _run(tmp_path, plan, "Q0") == 1


def test_task_check_allows_review_with_valid_artifact(tmp_path: Path) -> None:
    _write(tmp_path, "artifact.md", _artifact())
    _write(tmp_path, "evidence.md", "gate evidence\n")
    plan = _plan(tmp_path, status="review")
    assert _run(tmp_path, plan, "Q0", "--task", "Q0.1") == 0


def test_gate_evidence_missing_fails(tmp_path: Path) -> None:
    _write(tmp_path, "artifact.md", _artifact())
    plan = _plan(tmp_path)
    assert _run(tmp_path, plan, "Q0") == 1


def test_gate_block_in_one_of_several_files_suffices(tmp_path: Path) -> None:
    """A PASS summary lives in the report; code files need not carry prose.

    Requiring the block in every listed file forced a `## Gate evidence` block
    into source modules like `plan/plan_lint.py`, which is why the W waves were
    never checkable. Existence/emptiness/placeholder checks still apply to all.
    """
    _write(tmp_path, "artifact.md", "## Gate evidence\n- Gate: Q0\n- Result: PASS\n")
    _write(tmp_path, "code.py", "def f():\n    return 1\n")
    _write(tmp_path, "evidence.md", "gate evidence\n")
    plan = _plan(tmp_path, evidence=["code.py", "artifact.md"])
    assert _run(tmp_path, plan, "Q0") == 0


def test_no_file_with_block_still_fails(tmp_path: Path) -> None:
    _write(tmp_path, "artifact.md", "# report without a block\n")
    _write(tmp_path, "code.py", "def f():\n    return 1\n")
    _write(tmp_path, "evidence.md", "gate evidence\n")
    plan = _plan(tmp_path, evidence=["code.py", "artifact.md"])
    assert _run(tmp_path, plan, "Q0") == 1


def test_gate_id_resolves_to_wave(tmp_path: Path) -> None:
    """`G0` must resolve the same wave as `Q0`-style ids do via gate.id."""
    _write(tmp_path, "artifact.md", "## Gate evidence\n- Gate: G0\n- Result: PASS\n")
    _write(tmp_path, "evidence.md", "gate evidence\n")
    plan = _plan(tmp_path, evidence=["artifact.md"], gate_id="G0")
    (tmp_path / "plan.json").write_text(
        json.dumps(json.loads(plan.read_text(encoding="utf-8"))), encoding="utf-8")
    assert _run(tmp_path, plan, "G0") == 0
