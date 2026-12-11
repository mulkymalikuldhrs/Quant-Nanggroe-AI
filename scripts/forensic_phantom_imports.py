"""FORENSIC — phantom module / import-graph audit (ungated, read-only).

Finds two classes the directive explicitly names:
  1. PHANTOM IMPORTS  - code imports a module that does not exist on disk
     (the `vector_manifold.py` / `grid_executor.py` class: referenced as if real)
  2. ORPHAN MODULES   - .py files no other file imports

Static AST resolution, not a grep, and never an import (importing reaches a
LIVE MT5 account - see FORENSIC_AUDIT_2026-09-28.md F-2).

Run: .venv/Scripts/python.exe scripts/forensic_phantom_imports.py
"""
from __future__ import annotations

import ast
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PKG = "quant_nanggroe"
sys.path.insert(0, str(REPO))

SKIP = {"__pycache__", "node_modules", ".git", ".next", ".venv", ".venv312",
        "archive", "graphify-out", ".pytest_cache", ".mypy_cache", "dist",
        "build", ".ruff_cache", "sessions", "docs", ".pytest_tmp", "scratchpad",  # untracked operator scratch (BOM-bearing PS files)
        ".tmp_pytest", "pytest-of-", ".tmp_freshclone", ".qna_basetemp"}

# third-party we know is installed; not "missing from our source tree"
# NOTE: stdlib MUST be included. Omitting it produced 3936 phantom "misses"
# that were all json/os/typing/datetime - a broken measurement that would have
# buried the real findings. sys.stdlib_module_names is authoritative.
THIRD_PARTY = set(sys.stdlib_module_names) | {
    "numpy", "pandas", "scipy", "sklearn", "matplotlib", "fastapi", "pydantic",
    "pydantic_settings", "uvicorn", "httpx", "requests", "aiohttp", "yaml",
    "sqlalchemy", "alembic", "jose", "jwt", "passlib", "bcrypt", "dotenv",
    "MetaTrader5", "networkx", "statsmodels", "torch", "joblib", "pytest",
    "pytest_asyncio", "websockets", "redis", "click", "typer", "psutil",
    "tqdm", "numpy_financial", "talib", "pandas_ta", "numba", "cryptography",
    "aiofiles", "starlette", "anyio", "orjson", "structlog", "prometheus_client",
    "opentelemetry", "apscheduler", "dateutil", "pytz", "tzdata", "bs4",
    "lxml", "markdown", "bleach", "anthropic", "openai", "litellm",
    "pandas_market_calendars", "_yaml",
    # Declared in pyproject.toml ([gui] + [dev] extras, PyQt6>=6.6) and
    # installed in .venv; gui/ is the only importer. Omitting it made the
    # gate report 3 phantom external dependencies that do exist.
    "PyQt6",
}
# Local top-level roots. This is a list of names to CHECK AGAINST, never a
# list of names to trust. It previously short-circuited resolution entirely
# (`if top in LOCAL_ROOTS: continue`), which made the scanner structurally
# blind to every first-party import: `from quant_nanggroe.cli import
# backtest` passed even though quant_nanggroe/cli.py and quant_nanggroe/cli/
# do not exist. A gate that cannot see a first-party import is worse than no
# gate, because it reports safety it does not provide.
#
# Names that are NOT first-party roots in this tree (core, api, agents, risk,
# exchange, portfolio, security, providers, hedge_fund, utils) are retained
# only so that a `import core` typo in a future layout change is still
# evaluated below; being listed here no longer buys an exemption. Measured
# 2026-10-01: no import anywhere in the tree uses one of those as a top-level
# name, so removing them is observationally equivalent today and strictly
# safer tomorrow.
LOCAL_ROOTS = {"quant_nanggroe", "scripts", "config", "database", "engine",
               "dashboard", "tests", "hermes"}


def _is_local_root(top: str) -> bool:
    """True when `top` names something this repository actually provides.

    Measured against the filesystem rather than a hard-coded list, because
    exempting a root that does not exist is the same blindness wearing a
    different hat: `from engine.risk import manager` must be judged on
    whether engine/risk.py exists, not on whether the string "engine" once
    appeared in a list. A directory counts as importable even without an
    __init__.py because PEP 420 namespace packages are real and importable.
    """
    return (REPO / top).is_dir() or top in top_level


def _resolves(n: str) -> bool:
    """Statically decide whether dotted name `n` is backed by a real file.

    Fail CLOSED: anything not positively proven to exist is NOT resolved.
    The caller treats `False` as a phantom, so an unevaluable import blocks
    rather than passes.
    """
    if n in mod_index:
        return True
    # `from pkg import sub` binds a submodule; a package directory with an
    # __init__.py, or any namespace-package directory, is a real target.
    if (REPO / Path(*n.split("."))).is_dir():
        return True
    # A parent may exist while the leaf does not - that is precisely the case
    # this function exists to catch, so it returns False, not True.
    return any(m.startswith(n + ".") for m in mod_index)


py_files: list[Path] = []
for p in sorted(REPO.rglob("*.py")):
    rel = p.relative_to(REPO)
    if any(part in SKIP for part in rel.parts):
        continue
    py_files.append(p)

# map: module dotted name -> file
mod_index: dict[str, Path] = {}
for p in py_files:
    rel = p.relative_to(REPO)
    parts = list(rel.parts)
    if parts[-1] == "__init__.py":
        parts = parts[:-1]
    else:
        parts[-1] = parts[-1][:-3]
    mod_index[".".join(parts)] = p

# top-level modules available for a bare `import x`
top_level = {m.split(".")[0] for m in mod_index}

imported_by: dict[str, set[str]] = defaultdict(set)
phantom: list[tuple[str, int, str, str]] = []   # file, line, module, kind
parse_fail: list[tuple[str, str]] = []
# Phantoms rooted in code THIS repo owns. Same class of defect, different
# owner: a missing pip package is an environment gap, a missing first-party
# submodule is a broken reference in our own source. Reported separately so
# the distinction is never lost, and both still gate.
first_party_phantom: dict[str, list[str]] = defaultdict(list)


for p in py_files:
    rel = str(p.relative_to(REPO))
    try:
        src = p.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        # The file vanished between collection (rglob) and read. That happens
        # when the tree is a live copy of a working tree that something else is
        # mutating -- an editor, a sync tool, a concurrent test cleaning up its
        # own tmp dir. It is NOT a parse failure and it is NOT a phantom.
        #
        # This used to propagate and kill the whole scan with an unhandled
        # traceback, so the gate exited non-zero on a tree that has no broken
        # import in it at all. A file we cannot read is a file we cannot judge:
        # it is counted as unread so the caller can decide, not silently
        # treated as clean.
        parse_fail.append((rel, "FileNotFoundError: vanished during scan"))
        continue
    except OSError as e:
        parse_fail.append((rel, f"{type(e).__name__}: {e}"))
        continue
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        parse_fail.append((rel, f"{e}"))
        continue
    me = ".".join(list(p.relative_to(REPO).parts)[:-1]) + "." + p.stem
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:  # relative import - resolve within package
                pkg = me.rsplit(".", 1)[0]
                base = pkg
                for _ in range(node.level - 1):
                    base = base.rsplit(".", 1)[0]
                names = [f"{base}.{node.module}" if node.module else base]
            elif node.module:
                names = [node.module]
                # `from pkg import sub` imports pkg.sub; without recording it
                # the submodule looks orphaned. Only names backed by a real
                # file/dir are added, so `from pkg import symbol` stays out.
                for alias in node.names:
                    sub = f"{node.module}.{alias.name}"
                    if sub in mod_index or (REPO / Path(*sub.split("."))).is_dir():
                        names.append(sub)
        for n in names:
            if not n:
                continue
            imported_by[n].add(rel)
            top = n.split(".")[0]

            # 1. It is a file in the tree. Nothing further to prove.
            if n in mod_index:
                continue

            # 2. Third-party. Genuinely-absent dependencies (langchain_*,
            #    plotly, ccxt, ...) are not our defect and are pinned by the
            #    gate's baseline instead. Checked before the local-root test
            #    because THIRD_PARTY is an allowlist of names we do not ship.
            if top in THIRD_PARTY:
                continue

            # 3. It resolves to a real submodule of a real package.
            if _resolves(n):
                continue

            # 4. Reached only when the name is NOT backed by any file. Every
            #    one of these is a phantom; there is no path from here to
            #    "exempt". This is the hole that was closed: the previous
            #    `top in LOCAL_ROOTS` test sat HERE and skipped the case,
            #    which is how `from quant_nanggroe.cli import backtest`
            #    reported a clean tree for a module that never existed.
            site = f"{rel}:{getattr(node, 'lineno', 0)}"
            phantom.append((rel, getattr(node, "lineno", 0), n, "import"))
            if _is_local_root(top) or top in LOCAL_ROOTS:
                first_party_phantom[n].append(site)

print("=" * 74)
print("FORENSIC — phantom imports & orphan modules (static, no import executed)")
print("=" * 74)
print(f"\n  .py files scanned : {len(py_files)}")
print(f"  parse failures    : {len(parse_fail)}")
for rel, e in parse_fail[:5]:
    print(f"      {rel}: {e[:80]}")

print("\n[1] PHANTOM IMPORTS — module does not exist in tree and is not a known dep")
print(f"    count: {len(phantom)}")
buckets: dict[str, list[str]] = defaultdict(list)
for rel, ln, n, kind in phantom:
    buckets[n].append(f"{rel}:{ln}")
for n, sites in sorted(buckets.items(), key=lambda kv: -len(kv[1])):
    print(f"  MISSING  {n}   x{len(sites)}")
    for s in sites[:5]:
        print(f"           {s}")
    if len(sites) > 5:
        print(f"           ... +{len(sites) - 5} more")

print("\n[1b] PHANTOM FIRST-PARTY IMPORTS — OUR modules referenced but absent")
print(f"     count: {len(first_party_phantom)} name(s), "
      f"{sum(len(v) for v in first_party_phantom.values())} site(s)")
for n, sites in sorted(first_party_phantom.items(), key=lambda kv: -len(kv[1])):
    print(f"  MISSING-FIRST-PARTY  {n}   x{len(sites)}")
    for s in sites[:5]:
        print(f"           {s}")
    if len(sites) > 5:
        print(f"           ... +{len(sites) - 5} more")

print("\n[2] ORPHAN MODULES — zero importers anywhere in the tree")
roots = [p for p in py_files
         if p.relative_to(REPO).parts[0] == PKG and p.stem != "__init__"]
orphans = []
for p in roots:
    rel = str(p.relative_to(REPO))
    mod = ".".join(list(p.relative_to(REPO).parts)[:-1]) + "." + p.stem
    if not imported_by.get(mod):
        orphans.append(rel)
print(f"  package modules        : {len(roots)}")
print(f"  zero external importers: {len(orphans)}  ({100*len(orphans)//max(1,len(roots))}%)")
for o in sorted(orphans)[:25]:
    print(f"      ORPHAN  {o}")
if len(orphans) > 25:
    print(f"      ... +{len(orphans) - 25} more")

out = REPO / "scripts" / "phantom_import_report.json"
out.write_text(json.dumps({
    "py_files": len(py_files),
    "parse_failures": [list(x) for x in parse_fail],
    "phantom": {k: v for k, v in buckets.items()},
    "first_party_phantom": {k: sorted(v) for k, v in first_party_phantom.items()},
    "orphans": sorted(orphans),
}, indent=1), encoding="utf-8")
print(f"\n  report written: {out.relative_to(REPO)}")
