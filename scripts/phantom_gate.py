"""PHANTOM-IMPORT GATE — fail-closed on NEW phantom modules.

P0 requires a second gate beside the compile gate, using
`scripts/forensic_phantom_imports.py`. This wraps that scanner so the result is
enforceable in a hook instead of merely readable.

WHY A BASELINE AND NOT "ZERO PHANTOMS"
  A gate that demands zero phantoms today would be red from the first commit
  and would be deleted within a week. 67 third-party modules are genuinely
  absent from this venv (langchain_*, plotly, xgboost, ccxt, alpaca, solana,
  reportlab, ...) and triaging all of them is not a pre-commit-sized job.
  So the gate pins TODAY's set and fails on any ADDITION. Removing a phantom
  is a win and lowers the bar automatically.

  This is the same trap the compile gate had to escape: a red gate gets
  disabled, and a disabled gate is worse than no gate because it reports
  safety it does not provide.

DESIGN CONSTRAINTS
  * STATIC ONLY. This must never import project code: importing
    `quant_nanggroe.api.app` opens a LIVE MT5 session
    (see FORENSIC_AUDIT_2026-09-28.md F-2). The scanner it wraps is pure AST
    - zero importlib/exec/subprocess - and this gate adds none.
  * FAIL CLOSED. Unknown state (scanner missing, unreadable report, malformed
    JSON) exits non-zero. A gate that cannot evaluate must not pass.

Run: .venv/Scripts/python.exe scripts/phantom_gate.py [--write-baseline]
Exit: 0 = no new phantoms, 1 = regression or unevaluable.
"""
from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCANNER = REPO / "scripts" / "forensic_phantom_imports.py"
REPORT = REPO / "scripts" / "phantom_import_report.json"
BASELINE = REPO / "scripts" / "phantom_baseline.json"


def _fail(msg: str) -> int:
    print(f"PHANTOM GATE: FAIL - {msg}")
    return 1


def run_scanner() -> dict:
    if not SCANNER.exists():
        raise FileNotFoundError(f"scanner missing: {SCANNER}")
    # Never let a crash be read as a clean tree.
    proc = subprocess.run(
        [sys.executable, str(SCANNER)],
        cwd=str(REPO), capture_output=True, text=True, timeout=900,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"scanner exited {proc.returncode}: {proc.stderr[-400:]}")
    if not REPORT.exists():
        raise FileNotFoundError(f"scanner produced no report: {REPORT}")
    return json.loads(REPORT.read_text(encoding="utf-8"))


PKG = "quant_nanggroe"
SKIP = {"__pycache__", "node_modules", ".git", ".next", ".venv", ".venv312",
        "archive", "graphify-out", ".pytest_cache", ".mypy_cache", "dist",
        "build", ".ruff_cache", "sessions", "docs", ".tmp-ll-venv",
        ".pytest_tmp", ".tmp_freshclone", ".qna_basetemp", "scratchpad"}


def _module_index() -> dict[str, Path]:
    """Dotted module name -> file, for every project .py file."""
    idx: dict[str, Path] = {}
    for p in sorted(REPO.rglob("*.py")):
        rel = p.relative_to(REPO)
        if any(part in SKIP for part in rel.parts):
            continue
        parts = list(rel.parts)
        if parts[-1] == "__init__.py":
            parts = parts[:-1]
        else:
            parts[-1] = parts[-1][:-3]
        idx[".".join(parts)] = p
    return idx


def _exported_names(path: Path) -> tuple[set[str], bool] | None:
    """Names a module binds at its top level, plus whether it is unresolvable.

    Returns None when the name set cannot be determined statically, because a
    `from X import *` or a PEP 562 `__getattr__` can supply any attribute at
    runtime. Callers MUST treat None as "cannot evaluate" and skip, never as
    "no names" - guessing zero names there would turn every re-export into a
    phantom and the gate would be switched off within a week.

    Still pure AST: nothing is imported, so no MT5 session can be opened.
    """
    try:
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
    except SyntaxError:
        return None

    names: set[str] = set()
    dynamic = False
    for node in ast.walk(tree):
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            names.add(node.name)
            if node.name == "__getattr__":
                dynamic = True
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
        elif isinstance(node, ast.arg):
            names.add(node.arg)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            names.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for a in node.names:
                if a.name == "*":
                    dynamic = True
                names.add(a.asname or a.name.split(".")[0])
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == "__all__":
                    try:
                        for v in ast.literal_eval(node.value):
                            if isinstance(v, str):
                                names.add(v)
                    except Exception:
                        # A computed __all__ is not statically knowable, but the
                        # module still binds whatever it binds; keep the AST set.
                        pass
    return names, dynamic


def scan_project_phantoms(idx: dict[str, Path] | None = None) -> tuple[list[str], list[str]]:
    """Find `from <first-party module> import <name>` where <name> does not exist.

    The scanner this gate wraps resolves MODULE names only, so it is structurally
    blind to this whole class. That blind spot is not hypothetical:
    `engine/agentic/autonomous.py` imported `get_hf_signal` from
    `agents/hedge_fund_bridge.py`, a symbol that never existed in that module.
    The result was a permanent silent degradation - the subsystem could never
    load, only a log line said so, and every health surface still read healthy.

    Returns (findings, skipped) where each finding is
    "relpath:line module.name" and each skipped entry names an import that
    could not be evaluated statically.
    """
    if idx is None:
        idx = _module_index()

    findings: list[str] = []
    skipped: list[str] = []
    resolved: dict[str, tuple[set[str], bool] | None] = {}

    for mod, path in sorted(idx.items()):
        if mod != PKG and not mod.startswith(PKG + "."):
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            continue                      # compile gate's job, not ours
        rel = path.relative_to(REPO).as_posix()

        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom):
                continue
            if node.level or not node.module:
                continue                  # relative import: not this check
            if node.module != PKG and not node.module.startswith(PKG + "."):
                continue                  # third-party/stdlib: the wrapped scanner's job
            if node.module not in idx:
                # The module itself does not exist. That IS a phantom, and as
                # of 2026-10-01 the wrapped scanner detects it (it used to
                # skip first-party roots wholesale, so this comment's claim
                # that it was "already covered upstream" was false - the gap
                # is fixed in scripts/forensic_phantom_imports.py). We still
                # skip here: this function scans SYMBOLS within real
                # modules, and reporting the missing module as a missing
                # symbol would double-count the same defect.
                continue

            if node.module not in resolved:
                resolved[node.module] = _exported_names(idx[node.module])
            names, dynamic = resolved[node.module] or (set(), False)
            if resolved[node.module] is None or dynamic:
                skipped.append(f"{rel}:{node.lineno} {node.module} (dynamic re-export)")
                continue

            for a in node.names:
                if a.name == "*":
                    continue
                # `from pkg import sub` imports the SUBMODULE, not an attribute
                # of __init__. Legal, and it resolves to a real file on disk.
                if f"{node.module}.{a.name}" in idx:
                    continue
                if a.name not in names:
                    findings.append(f"{rel}:{node.lineno} {node.module}.{a.name}")
    return findings, skipped

def main(argv: list[str]) -> int:
    try:
        report = run_scanner()
    except Exception as exc:                      # fail closed, always
        return _fail(f"cannot evaluate ({type(exc).__name__}: {exc})")

    phantom = report.get("phantom")
    if not isinstance(phantom, dict):
        return _fail("report has no 'phantom' mapping - scanner output changed shape")

    parse_failures = report.get("parse_failures", 0)
    if parse_failures:
        # A file that will not parse is a real compile defect; the compile gate
        # should have caught it, so surface it here rather than let it pass.
        return _fail(f"{parse_failures} file(s) failed to parse")

    fp_map = report.get("first_party_phantom")
    if not isinstance(fp_map, dict):
        return _fail("report has no 'first_party_phantom' mapping - "
                     "scanner output changed shape")

    if "--write-baseline" in argv:
        proj_findings, proj_skipped = scan_project_phantoms()
        # A re-baseline must never quietly absorb a FIRST-PARTY phantom. The
        # whole point of the baseline is that a new broken reference in our
        # own source turns the build red; a routine `--write-baseline` is not
        # a decision to accept that breakage. Third-party names are baselined
        # as before (they are environment gaps, not defects in our code).
        prior = {}
        if BASELINE.exists():
            try:
                prior = json.loads(BASELINE.read_text(encoding="utf-8"))
            except Exception:
                prior = {}
        carried = sorted((set(phantom) - set(fp_map)) | set(prior.get("phantom", [])))
        BASELINE.write_text(
            json.dumps({"phantom": carried,
                        "orphans": len(report.get("orphans", [])),
                        "project_phantom": sorted(proj_findings)},
                       indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(f"PHANTOM GATE: baseline written - {len(carried)} phantom module name(s), "
              f"{len(report.get('orphans', []))} orphan(s), "
              f"{len(proj_findings)} project phantom symbol(s)")
        if fp_map:
            print(f"  NOT baselined - {len(fp_map)} FIRST-PARTY phantom(s) deliberately "
                  f"excluded from the baseline; the gate stays RED until each is fixed "
                  f"or individually accepted:")
            for name in sorted(fp_map):
                for site in fp_map[name]:
                    print(f"    ! {name}   at {site}")
        return 0

    if not BASELINE.exists():
        return _fail(f"no baseline at {BASELINE.name} - run with --write-baseline and commit it")

    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    known = set(baseline.get("phantom", []))
    found = set(phantom)
    new = sorted(found - known)

    print(f"PHANTOM GATE: {len(found)} phantom module name(s) across "
          f"{report.get('py_files', '?')} file(s); {len(report.get('orphans', []))} orphan(s)")
    print(f"  baseline = {len(known)}  |  new = {len(new)}  |  resolved since baseline = {len(known - found)}")

    # Do NOT return here. Both checks must run on every invocation: an early
    # return on the module check means the symbol check below is silently
    # skipped whenever an unrelated module phantom exists. That is the exact
    # fail-silent shape this gate exists to prevent - the symbol check would
    # report nothing and look like a clean run.
    new_modules = new

    # ── First-party phantom SYMBOLS ────────────────────────────────────
    # The wrapped scanner resolves module names only, so it is structurally
    # blind to `from <first-party module> import <name-that-never-existed>`.
    # That is not hypothetical: autonomous.py imported `get_hf_signal`, which
    # never existed, and the resulting dead subsystem announced itself in a log
    # line nobody read. Same baseline contract: fail on additions only.
    try:
        proj_findings, proj_skipped = scan_project_phantoms()
    except Exception as exc:
        return _fail(f"cannot evaluate project phantoms ({type(exc).__name__}: {exc})")


    # ── First-party phantom MODULES ──────────────────────────────────────
    # Reported separately from the third-party bucket because the fix is
    # different: a missing pip package is an environment gap, while
    # `from quant_nanggroe.cli import backtest` is a broken reference in our
    # own source that no amount of `pip install` will ever fix. Until
    # 2026-10-01 the wrapped scanner exempted every first-party root without
    # checking that the submodule existed, so this class was invisible and
    # the gate reported a clean tree for modules that had never existed.
    fp = report.get("first_party_phantom")
    if not isinstance(fp, dict):
        # Fail closed: a scanner that stopped emitting this key must not be
        # read as "checked, found nothing".
        return _fail("report has no 'first_party_phantom' mapping - "
                     "scanner output changed shape")
    # First-party phantoms NOT accepted into the baseline. This is the set
    # that must turn the build red; it is deliberately baseline-relative
    # rather than "everything the scanner found", so an individually
    # accepted first-party name stops failing once someone records it.
    fp_new = sorted(set(fp) - set(known))

    proj_new = sorted(set(proj_findings) - set(baseline.get("project_phantom", [])))

    print(f"  first-party symbol scan: {len(proj_findings)} phantom symbol import(s), "
          f"{len(proj_skipped)} unevaluable (dynamic re-export)")

    print(f"  first-party MODULE scan: {len(fp)} phantom first-party module name(s), "
          f"{len(fp_new)} not accepted in the baseline")

    # The first-party names are also members of `new_modules`. Print them in
    # the annotated block below and drop them from the generic list, so one
    # defect is never reported as two.
    generic_new = [n for n in new_modules if n not in set(fp_new)]

    if generic_new:
        print("  NEW phantom import(s) - these reference modules that do not exist:")
        for name in generic_new:
            print(f"    + {name}")

    if fp_new:
        print("  NEW FIRST-PARTY phantom MODULE(s) - imports of OUR OWN modules that "
              "do not exist on disk. Not a missing pip package: these are broken "
              "references in our source and no install fixes them.")
        for name in fp_new:
            for site in fp[name]:
                print(f"    + {name}")
                print(f"        at {site}")

    if proj_new:
        print("  NEW project-internal phantom symbol(s) - `from <first-party module> "
              "import <name>` where <name> is not defined in that module:")
        for name in proj_new:
            print(f"    + {name}")
    if new_modules or proj_new or fp_new:
        return 1

    print("PHANTOM GATE: PASS - no new phantom imports")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
