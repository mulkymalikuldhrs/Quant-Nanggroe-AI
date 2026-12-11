r"""The phantom scanner must survive a file that vanishes mid-scan.

`scripts/forensic_phantom_imports.py` collects paths with `rglob`, then reads
them in a second loop. When the tree it scans is a live copy of a working
tree that something else is mutating — an editor, a sync tool, a concurrent
test cleaning up its own tmp dir — a collected file can disappear between the
two steps.

That produced a real flake: `tests/test_phantom_gate_coverage.py::
test_real_repo_phantom_is_detected_by_the_real_scanner` failed under
full-suite load with

    FileNotFoundError: ... phantom_real_tree0\quant_nanggroe\engine\
                        evolution\weight_updater.py

and the assertion `scanner failed: ...` — i.e. the test reported a broken
repository when the tree had no broken import in it at all. The scanner caught
only `SyntaxError`, so an unreadable file killed the entire scan.

Two properties, and the second is the one that is easy to get wrong:

  1. The scanner must not crash on an unreadable file.
  2. The unreadable file must be REPORTED, not silently skipped. Skipping it
     shrinks the scanned set and still prints PASS — a gate that quietly
     stops reading part of the tree. The gate already fails closed on
     `parse_failures` (phantom_gate.py:214); this pins that the count is
     actually incremented.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCANNER_REL = "scripts/forensic_phantom_imports.py"
REPORT_REL = "scripts/phantom_import_report.json"

# The scanner's collection loop is this exact statement; injecting just after
# it puts the delete at the precise collect/read seam this file is about.
COLLECT_SITE = "for p in py_files:\n"

VICTIM = "vanishing.py"


def _build_tree(root: Path) -> Path:
    """A minimal tree where one file will be deleted between collect and read."""
    pkg = root / "quant_nanggroe"
    (pkg / "engine").mkdir(parents=True)
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "engine" / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "engine" / "real_thing.py").write_text("class T: pass\n", encoding="utf-8")
    (pkg / "engine" / VICTIM).write_text("class Vanishing: pass\n", encoding="utf-8")
    (pkg / "consumer.py").write_text(
        "from quant_nanggroe.engine.vanishing import Vanishing\n", encoding="utf-8"
    )

    (root / "scripts").mkdir(parents=True, exist_ok=True)
    target = root / SCANNER_REL
    shutil.copyfile(REPO / SCANNER_REL, target)

    src = target.read_text(encoding="utf-8")
    assert COLLECT_SITE in src, (
        f"scanner no longer has the collection loop {COLLECT_SITE!r}; this "
        "test cannot inject the race and must be updated to the new shape"
    )
    inject = (
        COLLECT_SITE
        + f"    if p.name == '{VICTIM}':\n"
        + "        p.unlink()\n"
    )
    target.write_text(src.replace(COLLECT_SITE, inject, 1), encoding="utf-8")
    return target


def _run(root: Path, target: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(target)],
        cwd=str(root), capture_output=True, text=True, timeout=300,
    )


def test_a_vanished_file_does_not_crash_the_scan(tmp_path):
    """A file collected but no longer readable must not kill the scan."""
    root = tmp_path / "vanish"
    root.mkdir()
    target = _build_tree(root)

    proc = _run(root, target)

    assert proc.returncode == 0, (
        "the scanner aborted on a file that vanished between collection and "
        "read. This is the flake: it reports a non-zero exit for a tree with "
        "no broken import in it.\nstderr:\n"
        f"{proc.stderr[-2000:]}"
    )


def test_a_vanished_file_is_reported_as_unreadable(tmp_path):
    """It must be COUNTED, not silently skipped.

    Skipping it would shrink the scanned file set and still print PASS — the
    gate would be reading less of the tree while reporting the same verdict.
    """
    root = tmp_path / "vanish_report"
    root.mkdir()
    target = _build_tree(root)

    proc = _run(root, target)
    assert proc.returncode == 0, proc.stderr[-2000:]

    report = json.loads((root / REPORT_REL).read_text(encoding="utf-8"))
    failures = report.get("parse_failures", [])
    assert failures, (
        "the vanished file was NOT reported as unreadable — coverage silently "
        "shrank while the scan reported success"
    )
    named = [rel for rel, _ in failures]
    assert any(VICTIM in rel for rel in named), (
        f"the vanished file is not named in parse_failures: {failures}"
    )
    reason = next(err for rel, err in failures if VICTIM in rel)
    assert "FileNotFoundError" in reason or "vanish" in reason.lower(), (
        f"unreadable reason does not say the file vanished: {reason!r}"
    )


def test_an_unreadable_file_keeps_the_gate_fail_closed(tmp_path):
    """The gate must refuse to PASS when the scan could not read everything.

    Driven end to end. An earlier version planted a report file with a
    `parse_failures` entry — but `run_scanner()` always re-runs the scanner and
    overwrites the report, so the planted value was never read and the gate
    legitimately passed over a tree it HAD fully scanned. The test was wrong,
    not the gate.

    So the unreadable file is produced for real: the same collect/read race,
    injected into the scanner the gate itself invokes. That is the only way to
    reach the gate's `parse_failures` branch from outside.
    """
    root = tmp_path / "gate_tree"
    root.mkdir()
    scripts = root / "scripts"
    scripts.mkdir()
    (scripts / "phantom_gate.py").write_text(
        (REPO / "scripts" / "phantom_gate.py").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    # A real package tree, so the scanner has something to walk.
    pkg = root / "quant_nanggroe"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "real_thing.py").write_text("class T: pass\n", encoding="utf-8")
    (pkg / VICTIM).write_text("class Vanishing: pass\n", encoding="utf-8")
    # Inject the race into the scanner the gate will run.
    scanner = (REPO / SCANNER_REL).read_text(encoding="utf-8")
    assert COLLECT_SITE in scanner, (
        f"scanner no longer has {COLLECT_SITE!r}; update the injection point"
    )
    scanner = scanner.replace(
        COLLECT_SITE,
        COLLECT_SITE
        + f"    if p.name == '{VICTIM}':\n"
        + "        p.unlink()\n",
        1,
    )
    (scripts / "forensic_phantom_imports.py").write_text(scanner, encoding="utf-8")
    (scripts / "phantom_baseline.json").write_text(
        json.dumps({"phantom": [], "project_phantom": []}), encoding="utf-8"
    )

    proc = subprocess.run(
        [sys.executable, str(scripts / "phantom_gate.py")],
        cwd=str(root), capture_output=True, text=True, timeout=300,
    )
    out = proc.stdout + proc.stderr
    assert proc.returncode == 1, (
        "the gate PASSED while a file in the tree was unreadable — it "
        "reported a verdict over a tree it did not fully read\n" + out
    )
    assert "parse" in out.lower(), (
        f"the gate failed without saying a file was unparsed:\n{out}"
    )
    assert "PASS" not in out, f"the gate printed PASS while failing:\n{out}"