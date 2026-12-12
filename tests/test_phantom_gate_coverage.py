"""The phantom gate must SEE a first-party import that does not exist.

THE DEFECT THIS PINS
  `scripts/forensic_phantom_imports.py` used to end its resolution with
  `if top in THIRD_PARTY or top in LOCAL_ROOTS: continue`, and `LOCAL_ROOTS`
  contained "quant_nanggroe". So EVERY import whose top-level package is one
  of ours was exempted without ever checking that the submodule existed:
  `from quant_nanggroe.cli import backtest` reported a clean tree even though
  neither quant_nanggroe/cli.py nor quant_nanggroe/cli/ exists. That is the
  exact class of bug the gate exists to catch, and the gate was blind to it by
  construction.

WHY ONE TEST HERE IS NOT A tmp_path FIXTURE
  A synthetic fixture proves the predicate works. It does NOT prove the
  predicate is reachable in the real scanner, that the real module index is
  built from the real tree, or that the real gate surfaces the result - and an
  earlier agent's first attempt passed for exactly that reason: the assertion
  was true of the fixture and false of the repo. `test_real_repo_phantom_is_
  detected_by_the_real_scanner` therefore runs the actual scanner over the
  actual repository and demands that a phantom which is really there, really
  absent, and really reachable, is named.

STATIC ONLY
  Nothing here imports project code. `quant_nanggroe.api.app` opens a LIVE MT5
  session on this host; the scanner is pure AST for that reason and so are
  these tests. `test_scanner_and_gate_stay_static_only` enforces it.
"""
from __future__ import annotations

import ast
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCANNER_REL = "scripts/forensic_phantom_imports.py"
GATE_REL = "scripts/phantom_gate.py"
REPORT_REL = "scripts/phantom_import_report.json"

# A phantom the REAL scanner must find in the REAL repository, run against the
# real module index built from the real tree.
#
# HISTORY. This constant has been repointed twice, each time for the same
# reason: its subject was GENUINELY FIXED and the scanner correctly stopped
# reporting it.
#   1. `quant_nanggroe.pipeline.factory` — quant_nanggroe/pipeline/ was deleted.
#   2. `quant_nanggroe.engine.autonomous_self_loop` — archived in 340b0d6a and
#      the reference at api/routes/autonomous.py:42 was removed on 2026-10-01.
#
# As of 2026-10-02 the repository has ZERO first-party phantoms:
#   first_party_phantom == {}   and   baseline["phantom"] has no first-party names.
# So there is no longer a real defect here to point at, and no honest constant
# can name one.
#
# Deleting this test would be the wrong call: the value is not "this particular
# module is broken", it is that the scanner's first-party check is REACHABLE
# against the REAL tree and reports file:line evidence. That is precisely what
# the tmp_path fixtures cannot prove — an earlier agent's first attempt passed
# against a fixture while being false of the repo.
#
# So the phantom is PLANTED in a throwaway copy of the real repository. The tree
# is a real copy (every real file, so the real module index is the real one),
# with one extra file appended that imports a name that cannot exist. If the
# scanner's first-party branch ever regresses to the old `top in LOCAL_ROOTS`
# skip, this fails. Nothing is planted inside the actual repository.
REAL_PHANTOM = "quant_nanggroe.gate_coverage_canary"
REAL_PHANTOM_SITE = "quant_nanggroe/_gate_coverage_canary.py"

THIRD_PARTY_IN_THIRD_PARTY = "numpy"        # explicitly allowlisted as installed
THIRD_PARTY_BASELINED = "ccxt"              # absent, and pinned in the baseline


def _run_scanner(root: Path) -> dict:
    """Run the real scanner over `root` and return its report.

    The scanner derives its repository root from its own location, so running
    a copy placed at `<root>/scripts/` makes it scan exactly that tree. The
    copy is byte-identical to the real script - no monkeypatching of the
    logic under test, which would defeat the purpose.
    """
    (root / "scripts").mkdir(parents=True, exist_ok=True)
    target = root / SCANNER_REL
    shutil.copyfile(REPO / SCANNER_REL, target)
    proc = subprocess.run(
        [sys.executable, str(target)],
        cwd=str(root), capture_output=True, text=True, timeout=300,
    )
    assert proc.returncode == 0, f"scanner failed: {proc.stderr[-2000:]}"
    report = root / REPORT_REL
    assert report.exists(), f"scanner wrote no report; stdout:\n{proc.stdout[-2000:]}"
    return json.loads(report.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def synthetic_tree(tmp_path_factory) -> dict:
    """A tiny tree exercising each resolution outcome, scanned by the real scanner.

    Fixture files live only under tmp_path. Writing them inside the repository
    would make the real gate scan them on every run and would leave phantom
    modules committed to the tree.
    """
    root = tmp_path_factory.mktemp("phantom_fixture_repo")
    pkg = root / "quant_nanggroe"
    (pkg / "engine").mkdir(parents=True)
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "engine" / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "engine" / "real_thing.py").write_text(
        "class Thing:\n    pass\n", encoding="utf-8"
    )
    (pkg / "consumer.py").write_text(
        # legitimate third-party, explicitly allowlisted as installed
        "import numpy\n"
        # legitimate third-party, genuinely absent but baselined as an env gap
        "import ccxt\n"
        # legitimate first-party SUBMODULE
        "from quant_nanggroe.engine.real_thing import Thing\n"
        # legitimate first-party SUBMODULE imported by name from a package
        "from quant_nanggroe.engine import real_thing\n"
        # THE DEFECT: first-party root, submodule that has never existed
        "from quant_nanggroe.cli import backtest\n"
        # first-party root where only the LEAF is missing
        "from quant_nanggroe.engine.missing_thing import X\n",
        encoding="utf-8",
    )
    return _run_scanner(root)


# ── the defect, caught ────────────────────────────────────────────────────

def test_phantom_first_party_submodule_is_detected(synthetic_tree):
    """`from quant_nanggroe.cli import backtest` must be reported.

    quant_nanggroe/ is ours and quant_nanggroe/cli does not exist. Under the
    old `top in LOCAL_ROOTS` skip this import was invisible.
    """
    fp = synthetic_tree["first_party_phantom"]
    assert "quant_nanggroe.cli" in fp, (
        "phantom first-party submodule not detected; "
        f"first_party_phantom={sorted(fp)}"
    )
    # Compare path and line separately, and normalise the separator: the
    # scanner emits native path separators, so a hard-coded "/" would pass on
    # Linux and fail on Windows for a reason that has nothing to do with the
    # behaviour under test.
    sites = {(s.rpartition(":")[0].replace("\\", "/"), s.rpartition(":")[2])
             for s in fp["quant_nanggroe.cli"]}
    assert sites == {("quant_nanggroe/consumer.py", "5")}, (
        f"phantom reported without its file:line evidence: {fp['quant_nanggroe.cli']}"
    )


def test_missing_leaf_under_real_package_is_detected(synthetic_tree):
    """A real parent package does not excuse a missing leaf.

    quant_nanggroe/engine/ exists, so the parent resolves; engine.missing_thing
    does not. Returning "resolved" from the parent is how a whole class of
    typo'd submodules stays invisible.
    """
    fp = synthetic_tree["first_party_phantom"]
    assert "quant_nanggroe.engine.missing_thing" in fp, (
        f"missing leaf under a real package not detected; got {sorted(fp)}"
    )


# ── the defect, not over-firing ──────────────────────────────────────────

def test_legitimate_first_party_submodule_is_not_flagged(synthetic_tree):
    """A real first-party submodule must stay clean.

    Without this, "fix" the hole by flagging every first-party import and the
    gate becomes noise that gets switched off - which is how a gate ends up
    reporting safety it does not provide.
    """
    fp = synthetic_tree["first_party_phantom"]
    assert "quant_nanggroe.engine.real_thing" not in fp
    assert not any(n.startswith("quant_nanggroe.engine") and n != "quant_nanggroe.engine.missing_thing"
                   for n in fp), f"flagged a real first-party submodule: {sorted(fp)}"
    phantom = synthetic_tree["phantom"]
    assert "quant_nanggroe.engine.real_thing" not in phantom
    # `from quant_nanggroe.engine import real_thing` names the package, which exists
    assert "quant_nanggroe.engine" not in phantom


# ── third-party exemptions survive ────────────────────────────────────────

def test_allowlisted_third_party_is_still_exempt(synthetic_tree):
    """numpy is a known installed dependency: never a phantom."""
    assert THIRD_PARTY_IN_THIRD_PARTY not in synthetic_tree["phantom"]
    assert THIRD_PARTY_IN_THIRD_PARTY not in synthetic_tree["first_party_phantom"]


def test_absent_third_party_is_reported_but_stays_baselined(synthetic_tree):
    """An absent third-party lib is an environment gap, not our broken code.

    It must be reported (so it can be installed) but never classified as
    first-party, and the committed baseline must keep it from failing builds.
    This is what stops the fix from turning 77 known-absent libraries red.
    """
    assert THIRD_PARTY_BASELINED in synthetic_tree["phantom"]
    assert THIRD_PARTY_BASELINED not in synthetic_tree["first_party_phantom"]
    baseline = json.loads(
        (REPO / "scripts/phantom_baseline.json").read_text(encoding="utf-8")
    )
    assert THIRD_PARTY_BASELINED in set(baseline["phantom"]), (
        "committed baseline lost a known-absent third-party name"
    )


# ── NON-VACUITY: the real repository, the real scanner ───────────────────

@pytest.fixture(scope="module")
def real_report() -> dict:
    """Run the ACTUAL scanner over the ACTUAL repository.

    This is the assertion that cannot be satisfied by a fixture. It proves the
    check is wired into the shipped scanner, the real module index is built
    from the real tree, and a phantom that really is in the tree is really
    found. The scanner is pure AST and opens no MT5 session.
    """
    proc = subprocess.run(
        [sys.executable, str(REPO / SCANNER_REL)],
        cwd=str(REPO), capture_output=True, text=True, timeout=900,
    )
    assert proc.returncode == 0, f"real scanner failed: {proc.stderr[-2000:]}"
    report = REPO / REPORT_REL
    assert report.exists(), f"real scanner wrote no report:\n{proc.stdout[-2000:]}"
    return json.loads(report.read_text(encoding="utf-8"))


def test_real_repo_phantom_is_detected_by_the_real_scanner(tmp_path_factory):
    """A phantom in a real copy of this repo is really reported, with a site.

    Runs the REAL scanner over a REAL copy of the tree, so the module index is
    the real one. See REAL_PHANTOM for why the phantom is planted rather than
    borrowed from the repo.
    """
    root = tmp_path_factory.mktemp("phantom_real_tree")
    shutil.copytree(
        REPO / "quant_nanggroe", root / "quant_nanggroe",
        ignore=shutil.ignore_patterns(
            "__pycache__", "*.pyc",
            "*.db", "*.db-wal", "*.db-shm", "*.db-journal",
        ),
    )

    canary = root / REAL_PHANTOM_SITE
    canary.parent.mkdir(parents=True, exist_ok=True)
    canary.write_text(
        "from quant_nanggroe.gate_coverage_canary import Missing\n",
        encoding="utf-8",
    )

    report = _run_scanner(root)
    fp = report["first_party_phantom"]
    assert REAL_PHANTOM in fp, (
        f"{REAL_PHANTOM} is not in the real scanner's first-party findings, so "
        f"the submodule check is not actually running against the real tree. "
        f"found={sorted(fp)[:20]}"
    )
    sites = fp[REAL_PHANTOM]
    assert sites, f"{REAL_PHANTOM} reported with no file:line evidence"
    # Native separators: the scanner emits "\\" on Windows, so normalise before
    # comparing against a "/"-spelled expectation.
    normalised = {s.rpartition(":")[0].replace("\\", "/") for s in sites}
    assert any(n.startswith(REAL_PHANTOM_SITE) for n in normalised), (
        f"expected a site in {REAL_PHANTOM_SITE}, got {sites}"
    )
    for site in sites:
        rel, _, line = site.rpartition(":")
        assert (root / rel).exists(), f"reported site does not exist: {site}"
        assert int(line) > 0, f"reported site has no line number: {site}"


def test_the_real_repository_has_no_first_party_phantoms(real_report):
    """The live tree is clean: `first_party_phantom` is empty.

    The inverse of the test above. Because the planted-phantom test can no
    longer tell us anything about the actual repository, this is what holds the
    real tree to the same standard -- if a new first-party broken reference
    appears, this fails and names it.
    """
    fp = real_report["first_party_phantom"]
    assert fp == {}, (
        "first-party phantom imports in the real repository: "
        f"{sorted(fp)} -- these are broken references in our own source that no "
        "pip install can fix. Fix the import or delete the dead module."
    )


def test_real_scanner_reports_its_first_party_findings_in_the_report(real_report):
    """The report shape the gate reads must actually be present.

    The gate fails closed when this key is missing; if the scanner stopped
    emitting it the gate would (correctly) go red, and this says why.
    """
    assert isinstance(real_report.get("first_party_phantom"), dict)
    assert isinstance(real_report.get("phantom"), dict)


# ── the gate consumes it, and stays red ──────────────────────────────────

def _gate_main(monkeypatch, report: dict, baseline: dict, capsys) -> tuple[int, str]:
    """Drive phantom_gate.main() against a chosen report+baseline, statically."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "pg_cov_under_test", REPO / GATE_REL
    )
    assert spec and spec.loader
    pg = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pg)          # pure AST module; main() not run on import

    monkeypatch.setattr(pg, "run_scanner", lambda: report)
    monkeypatch.setattr(pg, "scan_project_phantoms", lambda: ([], []))
    monkeypatch.setattr(pg, "BASELINE", REPO / "scripts" / "_tmp_cov_baseline.json")
    pg.BASELINE.write_text(json.dumps(baseline), encoding="utf-8")
    try:
        code = pg.main([])
    finally:
        pg.BASELINE.unlink(missing_ok=True)
    return code, capsys.readouterr().out


def test_gate_fails_on_unbaselined_first_party_phantom(monkeypatch, capsys):
    """A first-party phantom absent from the baseline must turn the build red.

    This is the whole point of closing the hole: the defect must be able to
    fail the build, otherwise closing it changed nothing observable.
    """
    report = {
        "py_files": 10, "parse_failures": 0, "orphans": [],
        "phantom": {"quant_nanggroe.cli": ["a.py:1"]},
        "first_party_phantom": {"quant_nanggroe.cli": ["a.py:1"]},
    }
    code, out = _gate_main(monkeypatch, report, {"phantom": [], "project_phantom": []}, capsys)
    assert code == 1, f"gate passed on a first-party phantom:\n{out}"
    assert "quant_nanggroe.cli" in out, f"phantom not named in output:\n{out}"
    assert "a.py:1" in out, f"phantom reported without file:line evidence:\n{out}"


def test_gate_passes_when_first_party_phantom_is_baselined(monkeypatch, capsys):
    """Accepting a specific first-party name in the baseline stops it failing.

    The baseline-not-zero contract: a name someone has consciously accepted
    must not fail forever, or the gate gets disabled.
    """
    report = {
        "py_files": 10, "parse_failures": 0, "orphans": [],
        "phantom": {"quant_nanggroe.cli": ["a.py:1"]},
        "first_party_phantom": {"quant_nanggroe.cli": ["a.py:1"]},
    }
    baseline = {"phantom": ["quant_nanggroe.cli"], "project_phantom": []}
    code, out = _gate_main(monkeypatch, report, baseline, capsys)
    assert code == 0, f"gate failed on a baselined phantom:\n{out}"
    assert "PASS" in out


def test_gate_still_ignores_baselined_third_party_phantoms(monkeypatch, capsys):
    """The 77 known-absent third-party libraries must not turn the gate red."""
    report = {
        "py_files": 10, "parse_failures": 0, "orphans": [],
        "phantom": {"ccxt": ["a.py:1"], "langgraph.graph": ["b.py:2"]},
        "first_party_phantom": {},
    }
    baseline = {"phantom": ["ccxt", "langgraph.graph"], "project_phantom": []}
    code, out = _gate_main(monkeypatch, report, baseline, capsys)
    assert code == 0, f"gate failed on baselined third-party phantoms:\n{out}"
    assert "PASS" in out


def test_gate_fails_closed_when_first_party_key_is_missing(monkeypatch, capsys):
    """A scanner that stops emitting the key must NOT read as 'found nothing'.

    The rule that outranks every other: a `0` or a `PASS` has to mean
    "measured, and measured true". An absent key is an unevaluated check, and
    an unevaluated check blocks.
    """
    report = {
        "py_files": 10, "parse_failures": 0, "orphans": [],
        "phantom": {"ccxt": ["a.py:1"]},
    }
    baseline = {"phantom": ["ccxt"], "project_phantom": []}
    code, out = _gate_main(monkeypatch, report, baseline, capsys)
    assert code == 1, f"gate passed without evaluating first-party imports:\n{out}"
    assert "FAIL" in out


# ── the static-only constraint ───────────────────────────────────────────

def test_scanner_and_gate_stay_static_only():
    """Neither file may import project code, ever.

    Importing `quant_nanggroe.api.app` opens a LIVE MT5 session on this host.
    The gate's design constraint is that it is pure AST; a future "convenience"
    that reaches for importlib to resolve a first-party module would bind a
    live account to answer a lint question.
    """
    forbidden = {"import_module", "__import__", "exec", "eval", "spec_from_file_location"}
    for rel in (SCANNER_REL, GATE_REL):
        path = REPO / rel
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in forbidden, (
                    f"{rel} calls {node.func.id} - the gate must stay pure AST"
                )
            if isinstance(node, ast.Import):
                for a in node.names:
                    root = a.name.split(".")[0]
                    assert root not in {"importlib", "runpy", "imp"}, (
                        f"{rel} imports {a.name}"
                    )
            if isinstance(node, ast.ImportFrom) and node.module:
                root = node.module.split(".")[0]
                assert root not in {"importlib", "runpy", "imp", "quant_nanggroe"}, (
                    f"{rel} imports from {node.module}"
                )
