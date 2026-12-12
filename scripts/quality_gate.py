"""Fast quality gate: compile check. No imports, no MT5, no side effects.

WHY THIS EXISTS
On 2026-09-28 an import regression killed 49 modules and survived 53 commits
because nothing checked that the tree could be loaded. Nothing checked it
because the only tool that did, scripts/forensic_layer0.py, was reporting
1446 false compile failures (Windows `cfile=os.devnull` -> `nul` is a reserved
device name) and was therefore not trusted. It has since been fixed.

But L0 takes ~4 minutes and imports the whole package, which OPENS A LIVE MT5
SESSION as a side effect. It cannot run in CI, and it is far too slow for a
pre-commit hook. This gate is the cheap half: it answers "does every file
parse and compile?" in seconds, with no execution and therefore no side
effects. That is the check that would have caught the `from __future__` misplace
in agents/coder.py immediately.

The expensive half (can these modules actually be IMPORTED?) stays
scripts/forensic_layer0.py and must be run manually before merge.

Exit codes: 0 clean, 1 failures found, 2 bad usage.
"""
from __future__ import annotations

import argparse
import ast
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

SKIP_DIRS = {
    "__pycache__", "node_modules", ".git", ".next", ".venv", ".venv312",
    "archive", "graphify-out", ".pytest_cache", ".pytest_temp", ".mypy_cache",
    "dist", "build", ".ruff_cache",
    # Archived trees hold full duplicate codebases (including a misspelled
    # "quant_nanggroe" tree) and must never be counted as live code.
    "_attic", ".audit-memory",
    # `scratchpad/` is an explicitly untracked, disposable operator scratch
    # area (AGENTS.md §9: preserve it, never treat it as shipped code). Files
    # there are routinely written by Windows PowerShell, which prefixes a
    # UTF-8 BOM and makes every one of them fail compile — a property of the
    # scratch workflow, not a regression in the tree this gate exists to
    # protect. Same disposition as `archive/` and `_attic/`.
    "scratchpad",
}

# Prefix-pruned trees. pytest writes its basetemp under `$TEMP`, which on this
# host is `<repo>/.tmp_pytest`, and every run leaves `pytest-of-<user>` trees
# behind. Those hold synthetic modules that are deliberately malformed
# (test_health_probe_degrades_*), so a compile gate that reads them fails on
# its own test fixtures. The same canary trees were already pruned from the
# phantom scanner for the same reason.
SKIP_PREFIXES = (".tmp_", "pytest-of-")


def py_files() -> list[Path]:
    # os.walk with in-place SKIP_DIRS pruning, not Path.rglob: rglob scans the
    # whole tree (incl .venv/node_modules) and post-filters, and on this host
    # its internal glob scandir can stall (2026-10-19 hang reproduced in
    # test_gate_blindspot). Pruned walk visits ~1.5k dirs instead of ~13k.
    #
    # `.pytest_temp` is pruned by name above: pytest writes synthetic modules
    # (deliberately malformed ones, in test_health_probe_degrades) there, and a
    # compile gate that trips over a test's own fixture is noise, not a signal.
    out = []
    for dirpath, dirnames, filenames in os.walk(REPO):
        dirnames[:] = [
            d for d in dirnames
            if d not in SKIP_DIRS and not d.startswith(SKIP_PREFIXES)
        ]
        out.extend(Path(dirpath, f) for f in filenames if f.endswith(".py"))
    return sorted(out)


def check(files: list[Path]) -> list[tuple[Path, str]]:
    """compile(), not ast.parse().

    ast.parse does NOT enforce `from __future__` import placement. A file with
    `import ast` before `from __future__ import annotations` parses clean and
    then fails at real import time. compile() rejects exactly what the
    interpreter would reject, and still writes no bytecode.
    """
    failures: list[tuple[Path, str]] = []
    for p in files:
        try:
            src = p.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            failures.append((p, f"unreadable: {exc}"))
            continue
        try:
            ast.parse(src, filename=str(p))
            compile(src, str(p), "exec", dont_inherit=True, optimize=0)
        except SyntaxError as exc:
            failures.append((p, f"SyntaxError: {exc.msg} (line {exc.lineno})"))
        except Exception as exc:  # noqa: BLE001
            failures.append((p, f"{type(exc).__name__}: {exc}"))
    return failures


def run_permission_evidence_gate() -> tuple[bool, str]:
    """Run the sibling permission-evidence gate in its own process.

    Kept as a subprocess so a crash in one gate is a FAIL for that gate, not a
    traceback that hides the compile result. The child prints its own one-line
    verdict plus any violations, which is what this returns.
    """
    gate = REPO / "scripts" / "permission_evidence_gate.py"
    proc = subprocess.run(
        [sys.executable, str(gate)],
        cwd=str(REPO), capture_output=True, text=True, timeout=300,
    )
    return proc.returncode == 0, (proc.stdout + proc.stderr).strip()


def run_portability_gate() -> tuple[bool, str]:
    """Run the sibling path-portability gate in its own process.

    Kept as a subprocess so a crash in one gate is a FAIL for that gate, not a
    traceback that hides the compile result. The child prints its own one-line
    verdict plus any violations, which is what this returns.
    """
    gate = REPO / "scripts" / "path_portability_gate.py"
    proc = subprocess.run(
        [sys.executable, str(gate)],
        cwd=str(REPO), capture_output=True, text=True, timeout=300,
    )
    return proc.returncode == 0, (proc.stdout + proc.stderr).strip()
def run_order_send_gate() -> tuple[bool, str]:
    """Run the sibling order-send path gate in its own process."""
    gate = REPO / "scripts" / "order_send_gate.py"
    proc = subprocess.run(
        [sys.executable, str(gate)],
        cwd=str(REPO), capture_output=True, text=True, timeout=300,
    )
    return proc.returncode == 0, (proc.stdout + proc.stderr).strip()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--quiet", action="store_true", help="only print on failure")
    ap.add_argument("--max-report", type=int, default=25)
    args = ap.parse_args()

    files = py_files()
    failures = check(files)
    portability_ok, portability_out = run_portability_gate()
    permission_ok, permission_out = run_permission_evidence_gate()
    order_send_ok, order_send_out = run_order_send_gate()

    if not failures:
        if not args.quiet:
            print(f"COMPILE GATE: PASS - {len(files)} files, 0 failures")
    else:
        print(f"COMPILE GATE: FAIL - {len(failures)} of {len(files)} files", file=sys.stderr)
        for p, msg in failures[:args.max_report]:
            print(f"  {p.relative_to(REPO).as_posix()}: {msg}", file=sys.stderr)
        if len(failures) > args.max_report:
            print(f"  ... and {len(failures) - args.max_report} more", file=sys.stderr)

    if portability_ok:
        if not args.quiet:
            print(portability_out)
    else:
        print(portability_out, file=sys.stderr)

    if permission_ok:
        if not args.quiet:
            print(permission_out)
    else:
        print(permission_out, file=sys.stderr)

    if order_send_ok:
        if not args.quiet:
            print(order_send_out)
    else:
        print(order_send_out, file=sys.stderr)

    if failures:
        print("\nA file that does not compile cannot be imported. Fix before pushing.", file=sys.stderr)
        return 1
    if not portability_ok:
        return 1
    if not permission_ok:
        return 1
    if not order_send_ok:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
