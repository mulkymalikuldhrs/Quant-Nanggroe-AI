"""Measure which backend modules are actually reachable from an entrypoint.

Read-only. Walks the import graph from the real entrypoints and reports
what is reachable vs orphaned. Used to produce the phase-A wiring map;
it asserts nothing and edits nothing.
"""
from __future__ import annotations

import ast
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = "quant_nanggroe"


def module_name(path: Path) -> str:
    rel = path.relative_to(ROOT).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def collect_sources() -> dict[str, Path]:
    out: dict[str, Path] = {}
    # rglob, not glob: the package is deeply nested, and a shallow
    # pattern silently reported only the handful of top-level modules.
    for base in (ROOT, ROOT / "quant_nanggroe"):
        for p in base.rglob("*.py"):
            if "__pycache__" in p.parts or ".git" in p.parts:
                continue
            out[module_name(p)] = p
    return out


def imports_of(path: Path) -> set[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
    except (SyntaxError, ValueError):
        return set()
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                found.add(a.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level:  # relative import
                base = module_name(path).split(".")
                anchor = base if (ROOT / Path(*base) / "__init__.py").exists() else base[:-1]
                keep = len(anchor) - (node.level - 1)
                prefix = ".".join(anchor[:max(keep, 0)])
                target = f"{prefix}.{node.module}" if node.module else prefix
            elif node.module:
                target = node.module
            else:
                continue

            found.add(target)

            # `from pkg import (a, b)` ALSO references pkg.a and pkg.b when
            # those are submodules. Without this, every route module looked
            # like an orphan even though app.py mounts it: the import block
            # is `from ...routes import (tools, trading, ws, ...)`, and only
            # the package name itself was recorded.
            for alias in node.names:
                if alias.name != "*":
                    found.add(f"{target}.{alias.name}")
    return found



def main() -> None:
    sources = collect_sources()
    importers: dict[str, set[str]] = defaultdict(set)
    parsed: dict[str, set[str]] = {}

    for mod, path in sources.items():
        imps = imports_of(path)
        parsed[mod] = imps
        for target in imps:
            importers[target].add(mod)

    # A module is "first-party" if it lives under the package.
    first_party = {m for m in sources if m == PKG or m.startswith(PKG + ".")}
    # Resolve an import target to the nearest first-party module that exists.
    def resolve(name: str) -> str | None:
        if name in first_party:
            return name
        cur = name
        while "." in cur:
            cur = cur.rsplit(".", 1)[0]
            if cur in first_party:
                return cur
        return None

    referenced: set[str] = set()
    for mod, imps in parsed.items():
        for imp in imps:
            r = resolve(imp)
            if r and r != mod:
                referenced.add(r)

    # Entry points: the CLI, the daemon, and the API app factory.
    entry_candidates = ["qna", "quant_nanggroe.api.app", "quant_nanggroe.live_engine"]
    reachable: set[str] = set()
    stack = [e for e in entry_candidates if e in sources]
    while stack:
        cur = stack.pop()
        if cur in reachable:
            continue
        reachable.add(cur)
        for imp in parsed.get(cur, ()):
            r = resolve(imp)
            if r and r not in reachable:
                stack.append(r)

    orphans = sorted(first_party - referenced)
    off_pipeline = sorted(first_party & referenced - reachable)

    print(f"first-party modules: {len(first_party)}")
    print(f"referenced by someone: {len(first_party & referenced)}")
    print(f"reachable from entrypoints: {len(reachable & first_party)}")
    print(f"ORPHANS (never imported anywhere): {len(orphans)}")
    print(f"IMPORTED BUT OFF-PIPELINE (reachable set excludes): {len(off_pipeline)}")
    print()
    print("=== ORPHANS ===")
    for o in orphans:
        print(" ", o)
    print()
    print("=== IMPORTED BUT NOT REACHABLE FROM qna/api.app/live_engine ===")
    for o in off_pipeline:
        print(f"  {o}  <- importers: {sorted(importers.get(resolve(o) or o, []))[:4]}")

    (ROOT / "scripts" / "_wiring_map.json").write_text(
        json.dumps(
            {
                "first_party": len(first_party),
                "orphans": orphans,
                "off_pipeline": off_pipeline,
            },
            indent=1,
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()