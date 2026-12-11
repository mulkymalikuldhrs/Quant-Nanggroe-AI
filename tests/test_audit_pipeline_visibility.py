"""Tests for scripts/audit_pipeline_visibility.py.

The inventory is a visibility tool, so the failures that matter are the ones
that silently hide files or publish a report from an empty ledger. These tests
pin the traversal scope, the three-way git split, the syntax checker and the
"refuse to publish empty" guard.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def _module():
    import importlib.util
    import sys

    path = REPO / "scripts" / "audit_pipeline_visibility.py"
    spec = importlib.util.spec_from_file_location("audit_pipeline_visibility", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


A = _module()


def _row(**over):
    row = {
        "path": "quant_nanggroe/x.py",
        "scope": "source",
        "git": "untracked",
        "bytes": 10,
        "kind": "py",
        "pipeline_stage": "unknown",
        "module": "quant_nanggroe.x",
        "parse": "ok",
        "parse_detail": "",
        "exec_status": "STANDALONE",
        "in_pipeline": "none",
        "imported_by_count": 0,
        "imported_by": "",
        "reachability": "n/a",
        "wiring": "",
        "orphan": "",
        "verdict": "UNTRACKED",
    }
    row.update(over)
    return row


def test_walk_all_files_scopes_worktree_not_toolchain(tmp_path, monkeypatch):
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "api.log").write_text("x", encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "keep.py").write_text("x = 1\n", encoding="utf-8")
    for rel in (
        ".venv/lib/x.py",
        "dashboard/.next/bundle.js",
        "dashboard/node_modules/m/index.js",
        "node_modules/top/index.js",
        "pkg/__pycache__/m.pyc",
    ):
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x", encoding="utf-8")
    monkeypatch.setattr(A, "ROOT", tmp_path)

    found = A.walk_all_files()

    assert "logs/api.log" in found
    assert "src/keep.py" in found
    assert not any(
        part in rel
        for rel in found
        for part in (".venv/", ".next/", "node_modules/", "target/")
    )
    assert not any(rel.endswith(".pyc") for rel in found)


def test_git_files_returns_disjoint_sets():
    tracked, untracked, ignored = A.git_files()

    assert tracked and ignored
    assert not tracked & untracked
    assert not tracked & ignored
    assert not untracked & ignored


def test_parse_problem_classifies_syntax_errors(tmp_path, monkeypatch):
    (tmp_path / "ok.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "bad.py").write_text("def broken(:\n", encoding="utf-8")
    (tmp_path / "bad.json").write_text("{not json", encoding="utf-8")
    (tmp_path / "multi.yaml").write_text(
        "a: 1\n---\nb: !Sub '${AWS::Region}'\n", encoding="utf-8"
    )
    (tmp_path / "notes.md").write_text("# fine\n", encoding="utf-8")
    monkeypatch.setattr(A, "ROOT", tmp_path)

    assert A.parse_problem(Path("ok.py"), 10)[0] == "ok"
    assert A.parse_problem(Path("multi.yaml"), 40)[0] == "ok"
    assert A.parse_problem(Path("notes.md"), 10)[0] == "n/a"
    assert A.parse_problem(Path("bad.py"), 20)[0] == "ERROR"
    assert A.parse_problem(Path("bad.json"), 20)[0] == "ERROR"


def test_report_writes_ledger_and_refuses_empty(tmp_path):
    out = tmp_path / "report"
    A.report(out, [_row()], [], [], {"paths": {}})

    assert (out / "files.csv").exists()
    assert "UNTRACKED" in (out / "VISIBILITY.md").read_text(encoding="utf-8")
    summary = json.loads((out / "run.json").read_text(encoding="utf-8"))
    assert summary["files"] == 1
    assert summary["git"]["untracked"] == 1

    with pytest.raises(RuntimeError, match="inventory is empty"):
        A.report(tmp_path / "empty", [], [], [], {"paths": {}})


def test_load_dispositions_reads_reasons(tmp_path):
    path = tmp_path / "d.json"
    path.write_text(
        json.dumps({
            "orphans": {"a.py": "dynamic mount"},
            "log_categories": {"backend/api/x": "stale client"},
        }),
        encoding="utf-8",
    )

    files, logs = A.load_dispositions(path)

    assert files == {"a.py": "dynamic mount"}
    assert logs == {"backend/api/x": "stale client"}


def test_load_dispositions_absent_file_is_empty(tmp_path):
    files, logs = A.load_dispositions(tmp_path / "missing.json")

    assert files == {} and logs == {}


def test_load_dispositions_refuses_malformed_register(tmp_path):
    path = tmp_path / "d.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="unreadable"):
        A.load_dispositions(path)

    path.write_text(json.dumps({"orphans": {"a.py": "  "}}), encoding="utf-8")
    with pytest.raises(ValueError, match="non-empty reason"):
        A.load_dispositions(path)


def test_report_renders_dispositioned_orphan_with_reason(tmp_path):
    row = dict(_row(), orphan="EXPECTED_ORPHAN", verdict="EXPECTED_ORPHAN")
    out = tmp_path / "report"

    A.report(
        out, [row], [], [], {"paths": {}},
        {"quant_nanggroe/x.py": "mounted via importlib"},
        {},
    )

    text = (out / "VISIBILITY.md").read_text(encoding="utf-8")
    assert "Dispositioned orphans" in text
    assert "mounted via importlib" in text
