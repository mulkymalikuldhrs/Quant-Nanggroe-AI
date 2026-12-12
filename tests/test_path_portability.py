"""Tests for scripts/path_portability_gate.py.

The gate enforces one rule: no tracked code may pin an absolute machine path
(a drive letter or a UNC share). These tests build the offending strings at
runtime so the test module itself stays clean under the very gate it tests.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

_spec = importlib.util.spec_from_file_location(
    "path_portability_gate_under_test",
    REPO / "scripts" / "path_portability_gate.py",
)
gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gate)

# Built from chr() so no literal machine path appears in this source file.
BS = chr(92)
DRIVE_BAD = "D:" + BS + "repositories" + BS + "x"


def _write(root: Path, rel: str, body: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body, encoding="utf-8")


def _violations(root: Path, files: list[str]):
    return gate.find_violations(root, files)


def test_detects_drive_backslash_path(tmp_path: Path):
    _write(tmp_path, "sample.py", f'ROOT = r"{DRIVE_BAD}"\n')
    found = _violations(tmp_path, ["sample.py"])
    assert len(found) == 1
    path, line, literal = found[0]
    assert (path, line) == ("sample.py", 1)
    assert ("sample.py", 1) not in gate.ALLOW, "fixture must be unallowlisted"
    assert "repositories" in literal


def test_clean_file_is_not_flagged(tmp_path: Path):
    _write(tmp_path, "clean.py", "from pathlib import Path\n"
                                  "ROOT = Path(__file__).resolve().parents[1]\n")
    assert _violations(tmp_path, ["clean.py"]) == []


def test_repo_relative_pattern_is_not_flagged(tmp_path: Path):
    _write(tmp_path, "rel.py",
           "ROOT = Path(__file__).resolve().parents[1]\n"
           "DATA = ROOT / 'data' / 'x.csv'\n")
    assert _violations(tmp_path, ["rel.py"]) == []


def test_detects_forward_slash_drive_literal(tmp_path: Path):
    expected = "C:" + "/tmp"
    _write(tmp_path, "temp.py", 'TMP = "' + expected + '"\n')
    found = _violations(tmp_path, ["temp.py"])
    assert len(found) == 1
    assert found[0][2] == expected


def test_allowlist_suppresses_exactly_one_line(tmp_path: Path):
    _write(tmp_path, "a.py", f'ONE = r"{DRIVE_BAD}"\nTWO = r"{DRIVE_BAD}"\n')
    _write(tmp_path, "b.py", f'ONE = r"{DRIVE_BAD}"\n')

    saved = dict(gate.ALLOW)
    try:
        gate.ALLOW[("a.py", 1)] = "quoted historical example"
        found = _violations(tmp_path, ["a.py", "b.py"])
    finally:
        gate.ALLOW.clear()
        gate.ALLOW.update(saved)

    # Line 1 of a.py is suppressed; a.py line 2 and b.py line 1 still fail.
    assert found == [
        gate.Violation("a.py", 2, found[0][2]),
        gate.Violation("b.py", 1, found[1][2]),
    ]
    assert all("repositories" in v[2] for v in found)


def test_real_repo_scan_is_evaluable(capsys):
    """Run the gate against the real tree and report what it currently finds.

    Violations are NOT asserted to be zero here: a parallel cleanup may still
    be landing. What is asserted is that every reported location is real and
    tracked, so the list is actionable rather than noise.
    """
    violations = gate.scan(REPO)
    print(f"real-repo violations: {len(violations)}")
    for v in violations:
        print(f"  {v.path}:{v.line}: {v.literal}")
    tracked = set(gate.tracked_files(REPO))
    for v in violations:
        assert v.path in tracked
        assert v.line >= 1
        assert (REPO / v.path).is_file()
