"""LAYER 0 — Runtime Viability Gate (forensic-code-audit).

Runs the checks that decide whether the repo is alive at all, before any
architectural opinion is formed:

  L0.1  PYTHONPATH pollution        — is the interpreter we use the one we mean?
  L0.2  compile every source file   — SyntaxError / IndentationError
  L0.3  import every module        — ImportError, missing deps, circular imports
  L0.4  entrypoint resolution      — does the real app import?
  L0.5  route registration         — wired vs orphaned routers (binary)

Run:  .venv/Scripts/python.exe scripts/forensic_layer0.py
Exit: 0 if all hard gates pass, 1 otherwise. Always prints the raw numbers.
"""
from __future__ import annotations

import ast
import importlib
import json
import os
import py_compile
import subprocess
import sys
import traceback
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PKG = "quant_nanggroe"
sys.path.insert(0, str(REPO))

SKIP_DIRS = {"__pycache__", "node_modules", ".git", ".next", ".venv",
             ".venv312", "archive", "graphify-out", ".pytest_cache",
             ".mypy_cache", "dist", "build", ".ruff_cache",
             # Archived/attic trees are full copies of the codebase (including a
             # misspelled "quant_naggroe" tree). Counting them as live inflated
             # every inventory number in this report.
             "_attic", ".audit-memory"}


def banner(t: str) -> None:
    print(f"\n{'=' * 72}\n{t}\n{'=' * 72}")


# ── L0.1 PYTHONPATH pollution ────────────────────────────────────────────────
banner("L0.1  PYTHONPATH / interpreter check")
print(f"  executable : {sys.executable}")
print(f"  in .venv?  : {'.venv' in sys.executable}")
polluted = os.environ.get("PYTHONPATH", "")
print(f"  PYTHONPATH : {polluted!r}  {'<-- POLLUTED' if polluted else '(clean)'}")
print(f"  prefix     : {sys.prefix}")
for bad in ("pandas", "numpy"):
    try:
        m = importlib.import_module(bad)
        loc = getattr(m, "__file__", "?") or "?"
        print(f"  {bad:8s} -> {loc[:70]}")
    except Exception as exc:  # noqa: BLE001
        print(f"  {bad:8s} -> IMPORT FAILED: {type(exc).__name__}: {exc}")

# ── inventory ───────────────────────────────────────────────────────────────
banner("L0.2  File inventory")
all_py, failed_parse = [], []
for p in sorted(REPO.rglob("*.py")):
    rel = p.relative_to(REPO)
    if any(part in SKIP_DIRS for part in rel.parts):
        continue
    all_py.append(p)

pkg_py = [p for p in all_py if p.relative_to(REPO).parts[0] == PKG]
print(f"  total .py (excl. deps/archive) : {len(all_py)}")
print(f"  under {PKG}/{' ' * (len(PKG) - len(PKG))}             : {len(pkg_py)}")

for p in all_py:
    # NOTE: do NOT use py_compile.compile(..., cfile=os.devnull). On Windows
    # os.devnull == "nul", a reserved device name, so every single file raised
    # FileExistsError and the sweep reported 1446 failures = the total file
    # count. That is a tooling artefact, not a syntax error. ast.parse writes
    # no bytecode, is portable, and answers the only question asked here:
    # does this file parse?
    try:
        # compile(), not ast.parse(). ast.parse does NOT enforce `from __future__`
        # import placement, so a file with `import ast` before
        # `from __future__ import annotations` parses clean and then fails at real
        # import time. That gap was found the hard way: the sweep reported
        # "compile failures: 0" while coder.py could not be imported at all.
        # compile() with dont_inherit catches every syntax error the interpreter
        # would actually raise, without writing bytecode.
        src = p.read_text(encoding="utf-8", errors="replace")
        ast.parse(src, filename=str(p))
        compile(src, str(p), "exec", dont_inherit=True, optimize=0)
    except SyntaxError as exc:
        failed_parse.append((p.relative_to(REPO), f"SyntaxError: {exc}"))
    except Exception as exc:  # noqa: BLE001
        failed_parse.append((p.relative_to(REPO), f"{type(exc).__name__}: {exc}"))
print(f"  compile failures               : {len(failed_parse)}")
for rel, err in failed_parse[:15]:
    print(f"     FAIL {rel}\n          {err[:100]}")

# ── L0.3 import every module in the package ─────────────────────────────────
banner("L0.3  Import sweep (real package import, NOT by-path)")
banner_note = ("NOTE: importlib.util.spec_from_file_location is deliberately NOT used. "
               "It bypasses relative imports and yields plausible-but-wrong results.")
print(banner_note)

modules = []
for p in pkg_py:
    rel = p.relative_to(REPO)
    if rel.name == "__init__.py":
        mod = ".".join(rel.parts[:-1])
    else:
        mod = ".".join(rel.parts)[:-3]
    if mod:
        modules.append(mod)

ok, fail = [], {}
for m in modules:
    try:
        importlib.import_module(m)
        ok.append(m)
    except BaseException as exc:  # noqa: BLE001
        fail[m] = f"{type(exc).__name__}: {exc}"

print(f"  modules attempted : {len(modules)}")
print(f"  imported OK       : {len(ok)}")
print(f"  import FAILED     : {len(fail)}")
print("\n  --- every failure (grouped by cause) ---")
buckets: dict[str, list[str]] = {}
for m, e in fail.items():
    buckets.setdefault(e.split(":")[0], []).append(f"{m}  ->  {e[:90]}")
for cause, mods in sorted(buckets.items(), key=lambda kv: -len(kv[1])):
    print(f"\n  [{cause}] x{len(mods)}")
    for x in mods[:8]:
        print(f"      {x}")
    if len(mods) > 8:
        print(f"      ... and {len(mods) - 8} more")

# ── L0.4 entrypoints ────────────────────────────────────────────────────────
banner("L0.4  Entrypoint resolution")
for cand in ("quant_nanggroe/api/app.py", "quant_nanggroe/main.py",
             "scripts/qna-paper-daemon.py"):
    p = REPO / cand
    print(f"  {'EXISTS ' if p.exists() else 'ABSENT '} {cand}")
try:
    app_mod = importlib.import_module(f"{PKG}.api.app")
    app = getattr(app_mod, "app", None)
    print(f"\n  {PKG}.api.app imported OK")
    print(f"  app object       : {type(app).__module__}.{type(app).__name__}")
    routes = getattr(app, "routes", [])
    print(f"  registered routes: {len(routes)}")
    methods = {}
    for r in routes:
        for m in getattr(r, "methods", []) or []:
            methods[m] = methods.get(m, 0) + 1
    print(f"  by method        : {methods}")
except Exception:  # noqa: BLE001
    print(f"\n  {PKG}.api.app IMPORT FAILED:")
    traceback.print_exc(limit=4)

# ── L0.5 routers wired vs orphaned ──────────────────────────────────────────
banner("L0.5  Router registration (wired vs DEAD)")
app_py = REPO / PKG / "api" / "app.py"
if app_py.exists():
    src = app_py.read_text(encoding="utf-8", errors="replace")
    import re
    wired = set(re.findall(r"include_router\(\s*([A-Za-z_][\w.]*)", src))
    print(f"  include_router() calls in app.py : {len(wired)}")
    for w in sorted(wired):
        print(f"      {w}")
    routes_dir = REPO / PKG / "api" / "routes"
    if routes_dir.is_dir():
        rfiles = {p.stem for p in routes_dir.glob("*.py") if p.stem != "__init__"}
        wired_stems = {w.split(".")[-1] for w in wired}
        orphan = sorted(rfiles - wired_stems)
        print(f"\n  route FILES on disk : {len(rfiles)}")
        print(f"  wired               : {len(rfiles) - len(orphan)}")
        print(f"  ORPHANED (dead)     : {len(orphan)}")
        for o in orphan:
            print(f"      DEAD {o}.py")
    else:
        print("  (no api/routes dir)")

# ── verdict ─────────────────────────────────────────────────────────────────
banner("VERDICT")
hard_ok = not failed_parse
print(f"  compile            : {'PASS' if not failed_parse else 'FAIL'} ({len(failed_parse)} failures)")
print(f"  import             : {len(ok)} ok / {len(fail)} failed")
print(f"  L0 verdict         : {'PASS' if hard_ok else 'FAIL'}")
sys.exit(0 if hard_ok else 1)
