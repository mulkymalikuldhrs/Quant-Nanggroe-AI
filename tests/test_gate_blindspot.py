"""A gate that cannot see a file reports safety it does not provide.

`scripts/qnai` was a 300-line operator entry point with a Python shebang that
parsed and ran perfectly. It had no `.py` extension, and BOTH gates collect
files with `REPO.rglob("*.py")` (scripts/quality_gate.py:43,
scripts/forensic_phantom_imports.py:52). So it was invisible to both, always,
and `phantom_gate.py` printed `PHANTOM GATE: PASS` while the file's
`cmd_backtest` imported `quant_nanggroe.cli` — a module that has never existed
in this tree. An operator reading `qnai help` saw "backtest Run backtest
(delegates to Click CLI)" and got `ModuleNotFoundError`, exit 1.

The general lesson is the one these tests pin: a Python file outside the
`*.py` glob is ungated, permanently, and no amount of correctness elsewhere
compensates. The rename is the fix; the tests below are what stop it
regressing, and they are deliberately aimed at the GATES' OWN code paths
rather than at a reimplementation of them.

Second defect, same file family: `scripts/live_dry_run.py` hardcoded
QNA_LIVE_TRADING=1 and called build_execution_manager(allow_live=True). A
script named "dry run" that places real orders is the most dangerous naming
defect in the repo, because the name is the only warning the operator gets.
"""

from __future__ import annotations

import ast
import importlib.util
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
QNAI = REPO / "scripts" / "qnai.py"


def _load(modname: str, relpath: str):
    """Import a gate module by path without executing the gate's main()."""
    spec = importlib.util.spec_from_file_location(modname, REPO / relpath)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ── Finding 1: the entry point must be inside the glob the gates use ──────


def test_qnai_entry_point_has_py_extension():
    """The ungated file is gone, not merely renamed back.

    Asserts the concrete regression: `scripts/qnai` existed and was Python.
    """
    assert QNAI.exists(), "scripts/qnai.py must exist"
    assert not (REPO / "scripts" / "qnai").exists(), (
        "the extensionless scripts/qnai is back; it is invisible to both gates"
    )


def test_compile_gate_collects_the_entry_point():
    """The compile gate's OWN collector must return the entry point.

    Uses quality_gate.py's real py_files(), not a copy of the glob, so a
    future change to that glob is what gets tested.
    """
    qg = _load("qg_under_test", "scripts/quality_gate.py")
    collected = qg.py_files()
    assert QNAI in collected, "compile gate cannot see scripts/qnai.py"
    # And it must actually pass, so the gate is not "collecting" it as a failure.
    assert qg.check([QNAI]) == []


def test_phantom_scanner_collects_the_entry_point():
    """The phantom scanner's own glob must reach the file too."""
    # forensic_phantom_imports.py executes its scan at import time and writes a
    # report, so we assert the collection rule directly rather than importing it:
    # its collector is literally the same rglob the gate's is.
    collected = [p for p in REPO.rglob("*.py") if "scripts" in p.parts]
    assert QNAI in collected


# ── Finding 4: the blindness itself, proven with a synthetic file ─────────


def test_extensionless_python_file_is_invisible_to_the_gate():
    """A broken extensionless Python file escapes the gate completely.

    This is the blind spot as a mechanism, independent of any particular file.
    The file has a genuine SyntaxError — the exact defect the compile gate
    exists to catch — and the gate's own collector still cannot see it.

    The probe is created INSIDE the repo, because the gate globs REPO
    recursively: a file under tmp/ is outside the glob for the uninteresting
    reason that it is outside the tree, which would make the control case
    below prove nothing.
    """
    qg = _load("qg_under_test_2", "scripts/quality_gate.py")
    # Unique per PID: two concurrent pytest runs previously collided here and
    # failed with FileExistsError on rename. The probe must stay inside the
    # repo tree for the control case to mean anything, so tmp_path is not an
    # option -- but the name does not need to be fixed.
    probe_dir = REPO / f".tmp-gate-blindspot-file-{os.getpid()}"
    probe_dir.mkdir(exist_ok=True)
    try:
        bad = probe_dir / "ungated_entrypoint"  # deliberately no .py suffix
        bad.write_text("def broken(:\n    pass\n", encoding="utf-8")

        # Sanity: it really is broken.
        assert qg.check([bad]), "synthetic file should be a compile failure"

        # The point: the gate's collector never proposes it, so it can never fail.
        assert bad not in qg.py_files()

        # Control: identical bytes, .py extension, same directory — collected.
        # Without this, "not in py_files()" could just mean "path not scanned".
        good = probe_dir / "ungated_entrypoint.py"
        bad.rename(good)
        assert good in qg.py_files(), "with a .py extension it would be gated"
        assert qg.check([good]), "the .py version is a compile failure too"
    finally:
        shutil.rmtree(probe_dir, ignore_errors=True)


def test_project_internal_phantom_symbol_is_detectable():
    """A `from <first-party> import <name-that-never-existed>` is caught.

    Built as a real first-party package inside the repo so the gate's own
    resolver runs against it unmodified. The phantom must be named, not
    merely counted: a gate that reports "some issues" without saying what
    cannot be fixed by accident.
    """
    pg = _load("pg_under_test", "scripts/phantom_gate.py")
    root = REPO / ".tmp-gate-blindspot-probe"
    pkg = root / "quant_nanggroe"
    shutil.rmtree(root, ignore_errors=True)
    try:
        pkg.mkdir(parents=True)
        (pkg / "__init__.py").write_text("", encoding="utf-8")
        (pkg / "real_mod.py").write_text("def exists():\n    return 1\n", encoding="utf-8")
        (pkg / "consumer.py").write_text(
            "from quant_nanggroe.real_mod import exists\n"
            "from quant_nanggroe.real_mod import never_defined_symbol\n",
            encoding="utf-8",
        )
        idx = {
            "quant_nanggroe": pkg / "__init__.py",
            "quant_nanggroe.real_mod": pkg / "real_mod.py",
            "quant_nanggroe.consumer": pkg / "consumer.py",
        }
        findings, _skipped = pg.scan_project_phantoms(idx)
        assert any("never_defined_symbol" in f for f in findings), (
            f"phantom symbol not detected; findings={findings}"
        )
        # The real import in the same file must NOT be flagged, or the gate is
        # noise and would be switched off.
        assert not any(f.endswith(" real_mod.exists") for f in findings), (
            f"gate false-positives on a real symbol; findings={findings}"
        )
    finally:
        shutil.rmtree(root, ignore_errors=True)


def test_qnai_has_no_phantom_import_of_quant_nanggroe_cli():
    """The specific defect: `quant_nanggroe.cli` never existed.

    Guards against anyone re-adding the broken delegation, and against
    "fixing" it by inventing the module (which would fabricate a feature).

    Checked against the parsed AST, not the raw text: the docstring explains
    this exact defect in prose, and a substring check would flag its own
    explanation. Only a real ImportFrom node counts.
    """
    assert not (REPO / "quant_nanggroe" / "cli.py").exists()
    assert not (REPO / "quant_nanggroe" / "cli").exists(), (
        "quant_nanggroe/cli was invented to satisfy an import; that is a "
        "fabricated feature, not a fix"
    )
    tree = ast.parse(QNAI.read_text(encoding="utf-8"))
    imported = {
        n.module
        for n in ast.walk(tree)
        if isinstance(n, ast.ImportFrom) and n.module
    } | {
        a.name
        for n in ast.walk(tree)
        if isinstance(n, ast.Import)
        for a in n.names
    }
    assert "quant_nanggroe.cli" not in imported, "qnai imports the phantom module"


# ── The backtest subcommand must work, or not be advertised ──────────────


def test_backtest_subcommand_is_either_working_or_absent_from_help():
    """A command in `help` must not die on a missing module.

    The old failure was a help line advertising `backtest` while the
    implementation raised ModuleNotFoundError. If the subcommand is offered,
    invoking it must reach a real module; if it is not offered, the help line
    must be gone. Both "works" and "absent" are acceptable, "advertised but
    broken" is not.
    """
    proc = subprocess.run(
        [sys.executable, str(QNAI), "help"],
        cwd=str(REPO), capture_output=True, text=True, timeout=120,
    )
    assert proc.returncode == 0, proc.stderr
    assert "backtest" in proc.stdout, "backtest subcommand disappeared entirely"

    # It is advertised, so it must actually run. --help must print real usage
    # rather than exiting 0 having done nothing: a runner with no __main__
    # guard exits 0 silently, which is a false pass, not a working command.
    proc = subprocess.run(
        [sys.executable, str(QNAI), "backtest", "--help"],
        cwd=str(REPO), capture_output=True, text=True, timeout=300,
    )
    combined = proc.stdout + proc.stderr
    assert "ModuleNotFoundError" not in combined, combined
    assert "quant_nanggroe.cli" not in combined, combined
    assert "usage:" in combined.lower(), (
        f"`qnai backtest --help` did not reach a real CLI; it returned "
        f"{proc.returncode} with output: {combined[-500:]!r}"
    )


# ── Finding 2: nothing named "dry run" may trade real capital ────────────


def test_no_file_named_dry_run_can_place_a_live_order():
    """No script whose name promises a dry run may reach a live broker.

    Scoped to git-tracked files: that is the set an operator can actually run
    from a clone, and a full rglob over this tree takes minutes. A file called
    `dry_run` that wires an ExecutionManager with allow_live=True, or
    force-sets QNA_LIVE_TRADING=1, is the exact hazard — the operator's only
    warning is the filename.
    """
    proc = subprocess.run(
        ["git", "ls-files", "-z"], cwd=str(REPO), capture_output=True,
        text=True, timeout=120, check=True,
    )
    tracked = [f for f in proc.stdout.split("\0") if f and "dry_run" in Path(f).name]
    offenders: list[str] = []
    for rel in tracked:
        src = (REPO / rel).read_text(encoding="utf-8", errors="replace")
        if re.search(r"allow_live\s*=\s*True", src) or re.search(
            r"""QNA_LIVE_TRADING["']\]\s*=\s*["']1["']""", src
        ):
            offenders.append(rel)
    assert not offenders, f"files named dry_run that enable live trading: {offenders}"


def test_live_probe_refuses_without_explicit_opt_in():
    """The renamed probe must refuse to run on a bare invocation.

    Runs it as a real subprocess with no opt-in flag. It must exit non-zero
    and must never reach a broker. The refusal is asserted on the exit code,
    not on the wording.
    """
    probe = REPO / "scripts" / "live_account_readonly_probe.py"
    assert probe.exists(), "the renamed probe is missing"
    assert not (REPO / "scripts" / "live_dry_run.py").exists()

    proc = subprocess.run(
        [sys.executable, str(probe)],
        cwd=str(REPO), capture_output=True, text=True, timeout=180,
    )
    assert proc.returncode != 0, (
        "probe ran to completion with no opt-in flag; it must refuse by default"
    )
    # It must have refused BEFORE touching MT5. Any broker call in the output
    # means the gate did not hold.
    assert "get_account" not in proc.stdout, proc.stdout
    assert "Building ExecutionManager" not in proc.stdout, proc.stdout


def test_launcher_cannot_reach_live_without_explicit_flag():
    """`launch_full.py` must not inherit live intent from .env.

    The .env in this tree ships QNA_LIVE_TRADING=1 and load_env() uses
    setdefault, so a launcher that only ADDS the flag starts a live-money
    server on a plain invocation. Asserted statically on the source because
    running it would start a real API server and an in-process scheduler.
    """
    src = (REPO / "scripts" / "launch_full.py").read_text(encoding="utf-8")
    # The process env must be PINNED to the operator's choice, not setdefaulted.
    assert re.search(
        r'os\.environ\["QNA_LIVE_TRADING"\]\s*=\s*"1"\s+if\s+args\.live\s+else\s+"0"',
        src,
    ), "main() does not force QNA_LIVE_TRADING to the operator's explicit choice"
    # And the subprocess env must be forced too, not conditionally left alone.
    assert re.search(r'env\["QNA_LIVE_TRADING"\]\s*=\s*"0"', src), (
        "the server's environment is not forced to paper when --live is absent"
    )
    # --live must additionally consult the fail-closed guard.
    assert "live_mode_guard" in src, "--live does not require the live mode guard"


# ── pytest's own basetemp must not poison the compile gate ────────────────


def test_compile_gate_skips_pytest_basetemp_canaries():
    """A malformed module under `.tmp_pytest/pytest-of-*` must not fail the gate.

    `$TEMP` on this host is `<repo>/.tmp_pytest`, so pytest writes its basetemp
    inside the worktree. Tests such as `test_health_probe_degrades_*` put
    syntactically broken modules there on purpose. Pruning by name is the fix;
    this test pins it with a real probe and a collected control in the same
    suite, so "skipped" cannot be satisfied by having skipped everything.
    """
    qg = _load("qg_under_test_3", "scripts/quality_gate.py")
    canary_dir = REPO / ".tmp_pytest" / f"pytest-of-qna-skip-{os.getpid()}"
    control_dir = REPO / f".tmp-gate-skip-control-{os.getpid()}"
    try:
        canary_dir.mkdir(parents=True, exist_ok=True)
        canary = canary_dir / "hedge_fund_bridge.py"
        canary.write_text("def broken(:\n", encoding="utf-8")
        assert qg.check([canary]), "the canary must be a real compile failure"
        assert canary not in qg.py_files(), "pytest basetemp is still scanned"

        control_dir.mkdir(exist_ok=True)
        control = control_dir / "real_module.py"
        control.write_text("x = 1\n", encoding="utf-8")
        assert control in qg.py_files(), (
            "the skip rule is too broad: an ordinary repo directory disappeared"
        )
    finally:
        shutil.rmtree(canary_dir, ignore_errors=True)
        shutil.rmtree(control_dir, ignore_errors=True)
