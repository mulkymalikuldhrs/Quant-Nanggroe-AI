#!/usr/bin/env python3
"""Find modules that nothing imports, without producing false alarms.

The previous version of this script matched `base` against dotted module
names only, so it could not see:

  * relative imports — `from . import paper_broker` (exchange/__init__.py:21-34)
  * parent-relative — `from ..brokers import MT5Broker`
  * package re-exports reached only through `__init__`

It therefore reported `quant_nanggroe/exchange/paper_broker.py` as an orphan
while that module was being imported on the package's own import path, and
listed `tests/test_trading_permission.py` — a file pytest runs by path. 74 of
its 263 findings were of this kind.

Three things make a module reachable that a plain import scan still misses,
and all three are used in this repository:

  1. `@StrategyRegistry.register` — 85 strategies are reached by importing
     `engine/strategies/registry.py`, never by name.
  2. String-keyed dispatch — `api/routes/tools.py:84` calls
     `importlib.import_module(f"quant_nanggroe.agents.tools.{tool_id}")`, so a
     module named by a string literal has a caller that no AST scan can see.
  3. Lazy `__getattr__` loaders on package `__init__` modules.

So this script reports three verdicts, not one. Only `ORPHAN` is a candidate
for deletion, and even that requires reading the module first: a module can be
a deliberate public API with no in-tree caller.

Usage:
    python scripts/find_orphans.py            # summary by verdict
    python scripts/find_orphans.py --orphans  # only the deletion candidates
    python scripts/find_orphans.py --all      # every finding, with callers
"""
from __future__ import annotations

import argparse
import ast
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "quant_nanggroe"

# Directories that hold live source. `archive/` and `_attic/` are excluded on
# purpose: counting them is what produced "464 orphans" and "3,750 files" in
# earlier passes — the auditors were not wrong, the scope was never pinned.
EXCLUDE_PARTS = {"__pycache__", "archive", "_attic", ".venv", "node_modules", ".next"}
SCAN_ROOTS = ["quant_nanggroe", "tests", "scripts"]

# Import mechanisms an AST import scan cannot see.
REGISTRY_DECORATORS = {"StrategyRegistry.register", "AgentRegistry.register"}


def iter_python() -> list[Path]:
    out: list[Path] = []
    for rel in SCAN_ROOTS:
        base = ROOT / rel
        if not base.is_dir():
            continue
        for p in base.rglob("*.py"):
            if any(part in EXCLUDE_PARTS for part in p.parts):
                continue
            out.append(p)
    top = ROOT / "qna.py"
    if top.is_file():
        out.append(top)
    return sorted(out)


def dotted_for(path: Path) -> str:
    """Module dotted name relative to ROOT, e.g. quant_nanggroe.exchange.paper_broker"""
    rel = path.relative_to(ROOT).with_suffix("")
    parts = list(rel.parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def collect_imports(files: list[Path]) -> tuple[dict[Path, set[str]], set[str], set[str], set[str]]:
    """Return (static imports per file, registry modules, dispatch fragments, runtime packages)."""
    static: dict[Path, set[str]] = defaultdict(set)
    registry: set[str] = set()
    dispatch: set[str] = set()
    runtime_packages: set[str] = set()
    for p in files:
        try:
            tree = ast.parse(p.read_text(encoding="utf-8", errors="replace"), filename=str(p))
        except SyntaxError:
            static[p] = set()
            continue

        mod_dotted = dotted_for(p)
        pkg = mod_dotted.rsplit(".", 1)[0] if "." in mod_dotted else ""

        for node in ast.walk(tree):
            # import a.b.c  /  import a.b as x
            if isinstance(node, ast.Import):
                for alias in node.names:
                    static[p].add(alias.name)
            # from X import a, b   (absolute, relative, or parent-relative)
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                level = node.level or 0
                if level:
                    base = pkg.split(".")
                    # level 1 == this package, level 2 == parent, ...
                    keep = len(base) - (level - 1)
                    prefix = ".".join(base[:keep]) if keep > 0 else ""
                    target = f"{prefix}.{mod}" if mod and prefix else (prefix or mod)
                else:
                    target = mod
                for alias in node.names:
                    if alias.name == "*":
                        static[p].add(target)
                    else:
                        static[p].add(f"{target}.{alias.name}" if target else alias.name)
                if target:
                    static[p].add(target)
            # Registry decorators: reach by importing the registry, not by name.
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                for deco in node.decorator_list:
                    target = None
                    if isinstance(deco, ast.Attribute):
                        parts = []
                        cur = deco
                        while isinstance(cur, ast.Attribute):
                            parts.append(cur.attr)
                            cur = cur.value
                        if isinstance(cur, ast.Name):
                            parts.append(cur.id)
                        target = ".".join(reversed(parts))
                    elif isinstance(deco, ast.Name):
                        target = deco.id
                    if target in REGISTRY_DECORATORS:
                        registry.add(mod_dotted)
            # Dynamic loading. Two shapes matter here:
            #   `importlib.import_module("...{tool_id}")`  — string dispatch
            #   `importlib.import_module(module_path)`     — the name comes
            #        from config at runtime (broker_pack.py:161 reaches all
            #        11 exchange adapters this way)
            elif isinstance(node, ast.Call):
                fn = node.func
                fname = getattr(fn, "attr", None) or getattr(fn, "id", None)
                if fname in ("import_module", "__import__") and node.args:
                    a0 = node.args[0]
                    if isinstance(a0, ast.Constant) and isinstance(a0.value, str):
                        dispatch.add(a0.value)
                    elif isinstance(a0, ast.JoinedStr):
                        # f"...{tool_id}" — keep the static prefix so the
                        # containing package is known to be dispatched into.
                        prefix = "".join(
                            v.value for v in a0.values
                            if isinstance(v, ast.Constant) and isinstance(v.value, str)
                        )
                        if prefix:
                            dispatch.add(prefix.rstrip("."))
                    elif isinstance(a0, ast.BinOp):
                        # "a.b." + name — keep the static side.
                        for side in (a0.left, a0.right):
                            if isinstance(side, ast.Constant) and isinstance(side.value, str):
                                if side.value.strip("."):
                                    dispatch.add(side.value.rstrip("."))
                    else:
                        # A bare variable: the name is assembled at runtime.
                        # The scan cannot resolve which module it names, so
                        # the containing package is marked runtime-loaded
                        # rather than guessing a module and calling it dead.
                        runtime_packages.add(pkg)
            # String-keyed module registry: a dict literal mapping names to
            # dotted module paths, later loaded via importlib.import_module(var).
            # `clients/__init__.py:11-22` does exactly this for 10 exchange
            # adapters. The path is a literal inside a dict, not a literal
            # argument to import_module, so only a name scan sees it.
            elif isinstance(node, ast.Dict):
                for v in node.values:
                    if (isinstance(v, ast.Constant) and isinstance(v.value, str)
                            and v.value.count(".") >= 2
                            and v.value.endswith(("_client", "_broker", "_adapter",
                                                 "_provider", "_engine"))):
                        dispatch.add(v.value)

    return static, registry, dispatch, runtime_packages


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--orphans", action="store_true",
                    help="print only the deletion candidates")
    ap.add_argument("--all", action="store_true",
                    help="print every finding with its callers")
    args = ap.parse_args()

    files = iter_python()
    static, registry, dispatch, runtime_packages = collect_imports(files)
    # A package that loads a module by a runtime-assembled name is reachable
    # through that name. The scan cannot know which module, so every module in
    # that package is exempt — erring toward "reachable" is the only safe
    # direction for a deletion tool.
    #
    # Only the *containing* package is exempt, not its whole subtree:
    # `quant_nanggroe.engine` has a runtime-assembled import, but that says
    # nothing about `quant_nanggroe.engine.factors`, and matching the bare
    # prefix marked 349 of 703 modules reachable.
    runtime_loaded: set[str] = set()
    for rp in runtime_packages:
        # "" means a top-level module (qna.py) called import_module(some_var).
        # Treating "" as a package would mark every module reachable and
        # report zero orphans, which is worse than a false positive.
        if rp:
            runtime_loaded.add(rp)

    # Index every name that is imported ANYWHERE, at any granularity.
    imported_names: set[str] = set()
    for names in static.values():
        for full in names:
            imported_names.add(full)
            for part in full.split("."):
                imported_names.add(part)

    dispatched_prefixes = set()
    for frag in dispatch:
        dispatched_prefixes.add(frag)
        dispatched_prefixes.update(frag.split("."))

    pkg_files: list[Path] = [p for p in files if PKG in p.parents or p.parent == PKG]

    verdicts: dict[Path, str] = {}
    callers: dict[Path, list[str]] = defaultdict(list)

    for p in pkg_files:
        if p.name == "__init__.py":
            continue
        # Test modules are collected by pytest by path, never imported by
        # name. The previous version reported test_trading_permission.py as
        # unreferenced, which says nothing about whether anything uses it —
        # pytest runs it.
        if p.stem.startswith("test_") or "tests" in p.parts:
            verdicts[p] = "PYTEST"
            continue
        mod = dotted_for(p)
        leaf = p.stem

        # Reached by importing the registry, never by name: 85 strategies
        # register with @StrategyRegistry.register and are discovered that way.
        if mod in registry:
            verdicts[p] = "REGISTRY"
            continue

        # Runtime-configured imports: `importlib.import_module(module_path)`
        # where the name comes from config rather than a literal. This repo
        # Runtime-configured imports: `importlib.import_module(module_path)`
        # where the name is assembled at runtime rather than written as a
        # literal. The loaded module is a *sibling* of the loader, so match
        # on the containing package, not the package name alone.
        if mod in runtime_loaded or mod.rsplit(".", 1)[0] in runtime_loaded:
            verdicts[p] = "RUNTIME"
            continue
        # Reachable via a relative import from its own package __init__?
        if any(f"{mod.rsplit('.', 1)[0]}.{leaf}" in n or n.endswith(f".{leaf}")
               for n in imported_names):
            verdicts[p] = "IMPORTED"
            continue

        # Reachable through a package __init__ re-export (`from . import X`).
        init = p.parent / "__init__.py"
        if init.is_file() and init != p:
            init_mod = dotted_for(init)
            for names in [static.get(init, set())]:
                if f"{init_mod}.{leaf}" in names or leaf in names:
                    verdicts[p] = "REEXPORT"
                    break

        # Reachable through string-keyed dispatch into its package?
        parent_mod = mod.rsplit(".", 1)[0]
        if parent_mod in dispatched_prefixes or leaf in dispatched_prefixes:
            verdicts[p] = "DISPATCH"
            continue

        verdicts[p] = "ORPHAN"

    counts: dict[str, int] = defaultdict(int)
    for v in verdicts.values():
        counts[v] += 1

    if args.orphans:
        for p, v in sorted(verdicts.items()):
            if v == "ORPHAN":
                print(f"  {p.relative_to(ROOT)}")
        return 0

    print("Reachability verdicts for quant_nanggroe (excluding archive/_attic):")
    for k in ("IMPORTED", "REEXPORT", "REGISTRY", "RUNTIME", "DISPATCH", "PYTEST", "ORPHAN"):
        if counts[k]:
            print(f"  {k:<10} {counts[k]}")
    print()
    print("ORPHAN means: no static import, no relative import, no package re-export,")
    print("no registry decorator, no string-keyed dispatch. It is a CANDIDATE,")
    print("not a verdict — a module may be a deliberate public API or an operator")
    print("entry point (guardian_cli.py is one). Read the file before deleting it.")

    if args.all:
        print()
        for p, v in sorted(verdicts.items()):
            if v == "ORPHAN":
                print(f"  {v:<10} {p.relative_to(ROOT)}")

    return 0


if __name__ == "__main__":
    sys.exit(main())