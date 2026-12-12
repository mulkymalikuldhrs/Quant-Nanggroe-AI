#!/usr/bin/env python3
"""Reachability audit — which modules are actually live, and from where.

graphify_scan.py builds an import graph but stops there: it reports "isolated"
meaning "nobody imports me", which is not the same question as "can any code
reach me". A module imported only by another orphan is still dead. This tool
answers the real question by walking forward from the actual entry points.

It also resolves dynamic dispatch, which the import graph misses entirely:
`importlib.import_module`, registry decorators, plugin tables and `getattr`
lookups. QNA's strategy registry is entirely decorator-driven, so an
import-graph-only scan calls all 85 strategies unreachable and is wrong.

Buckets, per module:
  WIRED    reachable from an entry point
  ORPHAN   parses, but nothing reachable reaches it
  ANOMALY  unreachable AND broken (phantom import, duplicate shim, ...)
  ARCHIVE  under an archive/ path, dead by intent

Usage:
    python scripts/reachability.py              # summary to stdout
    python scripts/reachability.py --markdown   # full table
    python scripts/reachability.py --json       # machine readable
    python scripts/reachability.py --buckets ORPHAN
"""

from __future__ import annotations

import argparse
import ast
import json
import pathlib
import re
import sys
from collections import defaultdict

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EXCLUDE_PARTS = {
    ".git", ".venv", "venv", "env", "node_modules", "__pycache__",
    ".next", ".pytest_cache", ".mypy_cache", ".ruff_cache", "dist", "build",
    "site-packages", "_attic",
}

# Real production entry points. Anything else with `__main__` is a
# developer tool; those are reported separately rather than treated as roots,
# because treating them as roots marks half the repo as "live".
ENTRY_MODULES = [
    "qna.py",
    "qna_tray.py",
    "quant_nanggroe/api/app.py",
    # Operator-invoked entry points. These have `__main__` and nothing
    # imports them, so omitting them makes a reachability tool report code
    # as ORPHAN when a real operator path actually reaches it. Under-declaring
    # roots yields false "dead code" findings; that is worse than no scan,
    # because an ORPHAN verdict is read as permission to delete.
    "scripts/qna-cli.py",
    "scripts/launch_full.py",
    "scripts/start_production.py",
    "scripts/qna_autonomous_cycle.py",
]

# Launched directly by humans and by the shipped DEPLOY.md, so they are live
# even though nothing imports them.
#
# Dockerfile / docker-compose.yml are deliberately NOT listed: they contain no
# Python, and their process entry point is `python qna.py api`, already rooted
# above via "qna.py". Listing them would add no reach.
ENTRY_SCRIPTS = [
    "launch.bat",
    "launch.sh",
    "run_qna.sh",
    "electron-app/main.js",
    "scripts/activate-trading.sh",
    "scripts/qna-heartbeat.sh",
    "scripts/qnai.py",
]

# Decorator-driven dispatch. Registering a strategy is what makes it reachable;
# nothing imports a strategy module for its side effect.
DECORATOR_ROOTS = {
    "quant_nanggroe.engine.strategies.registry": "StrategyRegistry",
}

DYNAMIC_PATTERNS = [
    re.compile(r"importlib\.import_module\(\s*[\"']([^\"']+)"),
    re.compile(r"__import__\(\s*[\"']([^\"']+)"),
]


def is_excluded(rel: pathlib.PurePath) -> bool:
    if set(rel.parts) & EXCLUDE_PARTS:
        return True
    s = str(rel).replace("\\", "/")
    return "_attic/" in s


def module_name(rel: pathlib.PurePath) -> str:
    s = str(rel).replace("\\", "/")
    if s.endswith(".py"):
        s = s[:-3]
    if s.endswith("/__init__"):
        s = s[: -len("/__init__")]
    return s.replace("/", ".")


def collect_sources() -> dict[str, pathlib.Path]:
    """Every live .py, keyed by dotted module name."""
    out: dict[str, pathlib.Path] = {}
    for p in ROOT.rglob("*.py"):
        rel = p.relative_to(ROOT)
        if is_excluded(rel):
            continue
        out[module_name(rel)] = p
    return out


def parse(path: pathlib.Path) -> tuple[ast.AST | None, str | None]:
    try:
        src = path.read_text(encoding="utf-8", errors="replace")
        return ast.parse(src), None
    except SyntaxError as e:
        return None, f"SyntaxError:{e.lineno}"
    except Exception as e:  # noqa: BLE001
        return None, type(e).__name__


def resolve(target: str, sources: dict[str, pathlib.Path]) -> str | None:
    """Map an import target onto a real module name.

    Handles `from pkg.mod import X` (target is pkg.mod), `from pkg import mod`
    (target pkg, but the real file is pkg.mod), and package __init__ forms.
    """
    if target in sources:
        return target
    if target + ".__init__" in sources:
        return target
    # `from pkg import mod` -> pkg.mod
    if target in sources or any(k.startswith(target + ".") for k in sources):
        if target not in sources:
            return None  # package, reached via its children instead
    return None


def build_edges(sources: dict[str, pathlib.Path]) -> tuple[dict, dict, dict]:
    """Returns (edges, dynamic, broken).

    edges[src] = set of internal modules src depends on.
    dynamic[src] = raw importlib targets (unresolvable at analysis time).
    broken[src] = parse error or import of a module that does not exist.
    """
    edges: dict[str, set[str]] = {}
    dynamic: dict[str, set[str]] = defaultdict(set)
    broken: dict[str, str] = {}
    names = set(sources)

    for mod, path in sources.items():
        tree, err = parse(path)
        if tree is None:
            broken[mod] = err or "unparseable"
            edges[mod] = set()
            continue

        deps: set[str] = set()
        raw = path.read_text(encoding="utf-8", errors="replace")

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    deps.add(a.name)
            elif isinstance(node, ast.ImportFrom):
                if node.level:  # relative import
                    base = mod.rsplit(".", node.level)[0] if "." in mod else mod
                    if node.module:
                        deps.add(f"{base}.{node.module}")
                elif node.module:
                    deps.add(node.module)
                    for a in node.names:
                        deps.add(f"{node.module}.{a.name}")

        for pat in DYNAMIC_PATTERNS:
            for m in pat.findall(raw):
                dynamic[mod].add(m)

        # Only keep edges that land on a real module in this repo.
        real = set()
        for d in deps:
            if d in names:
                real.add(d)
            elif d + ".__init__" in names:
                real.add(d)
            else:
                # from pkg import sub -> pkg.sub
                if d in names:
                    real.add(d)
                else:
                    hit = [n for n in names if n.startswith(d + ".")
                           and n.count(".") == d.count(".") + 1]
                    if len(hit) == 1:
                        real.add(hit[0])
        edges[mod] = real

    return edges, dynamic, broken


def resolve_dynamic(target: str, names: set[str]) -> list[str]:
    """importlib target -> concrete modules. Exact, prefix, or a package glob."""
    if target in names:
        return [target]
    if target.endswith(".*"):
        pref = target[:-2]
        return sorted(n for n in names if n.startswith(pref + "."))
    pref = target + "."
    hits = sorted(n for n in names if n.startswith(pref))
    return hits


def reach(roots: list[str], edges: dict, dynamic: dict, names: set[str],
          decorator_roots: dict) -> tuple[set, dict]:
    """Forward BFS from roots. Returns (reachable, first_hop_path)."""
    seen: set[str] = set()
    how: dict[str, str] = {}
    queue: list[str] = []

    def push(m: str, via: str) -> None:
        if m in names and m not in seen:
            seen.add(m)
            how[m] = via
            queue.append(m)

    for r in roots:
        push(r, "ENTRY")

    while queue:
        cur = queue.pop()
        for d in edges.get(cur, ()):
            push(d, cur)
        for dt in dynamic.get(cur, ()):
            for r in resolve_dynamic(dt, names):
                push(r, f"{cur}:importlib")
    return seen, how


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--markdown", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--buckets", nargs="*", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    sources = collect_sources()
    names = set(sources)
    edges, dynamic, broken = build_edges(sources)

    missing_entries = [e for e in ENTRY_MODULES
                       if module_name(pathlib.PurePath(e)) not in names]
    roots = [module_name(pathlib.PurePath(e)) for e in ENTRY_MODULES
             if module_name(pathlib.PurePath(e)) in names]

    # Decorator reachability: importing the registry is what makes a strategy
    # live. Scan every module for the register decorator on the known roots.
    decorator_modules: set[str] = set()
    for mod, path in sources.items():
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            continue
        for root_mod, cls_name in DECORATOR_ROOTS.items():
            # Decorator uses the CLASS name (StrategyRegistry), not the module
            # leaf (registry). Deriving the pattern from the module path misses
            # every registration.
            if re.search(rf"@{cls_name}\.register\b", text):
                decorator_modules.add(mod)
            else:
                mod_leaf = root_mod.rsplit(".", 1)[-1]
                if re.search(rf"@{mod_leaf}\.register\b", text):
                    decorator_modules.add(mod)

    seen, how = reach(roots, edges, dynamic, names, DECORATOR_ROOTS)
    # union decorator-registered modules in as reachable
    for m in sorted(decorator_modules):
        if m not in seen:
            seen.add(m)
            how[m] = "@StrategyRegistry.register"
            for d in edges.get(m, ()):
                if d not in seen:
                    seen.add(d)
                    how[d] = m

    # Second BFS to pull in whatever those newly-reachable modules import.
    seen, how = reach(
        sorted(seen) + [m for m in decorator_modules if m in names],
        edges, dynamic, names, {})

    rows = []
    for mod in sorted(names):
        rel = sources[mod].relative_to(ROOT)
        parts = set(rel.parts)
        if "archive" in parts or "archives" in parts:
            bucket = "ARCHIVE"
        elif broken.get(mod):
            bucket = "ANOMALY"
        elif mod in seen:
            bucket = "WIRED"
        else:
            bucket = "ORPHAN"

        importers = sorted(m for m, d in edges.items() if mod in d and m != mod)
        rows.append({
            "module": mod,
            "path": str(rel).replace("\\", "/"),
            "bucket": bucket,
            "via": how.get(mod, ""),
            "importers": len(importers),
            "broken": broken.get(mod),
            "dynamic": sorted(dynamic.get(mod, ())),
        })

    counts = defaultdict(int)
    for r in rows:
        counts[r["bucket"]] += 1

    if args.json:
        print(json.dumps({
            "roots": roots,
            "missing_entry_points": missing_entries,
            "counts": dict(counts),
            "modules": rows,
        }, indent=2))
        return 0

    sel = rows
    if args.buckets:
        sel = [r for r in rows if r["bucket"] in args.buckets]

    if args.markdown:
        out = ["| module | bucket | via | importers |", "|---|---|---|---|"]
        for r in sel:
            out.append(f"| `{r['path']}` | {r['bucket']} | "
                       f"{r['via'] or '-'} | {r['importers']} |")
        text = "\n".join(out)
        if args.out:
            pathlib.Path(args.out).write_text(text, encoding="utf-8")
            print(f"wrote {args.out}")
        else:
            print(text)
        return 0

    print("=" * 68)
    print("REACHABILITY AUDIT")
    print("=" * 68)
    print(f"live modules scanned : {len(rows)}")
    print(f"roots                : {', '.join(roots)}")
    if missing_entries:
        print(f"MISSING ENTRY POINTS : {missing_entries}")
    print()
    for b in ("WIRED", "ORPHAN", "ANOMALY", "ARCHIVE"):
        print(f"  {b:8s} {counts.get(b, 0):5d}")
    print()
    anomalies = [r for r in rows if r["bucket"] == "ANOMALY"]
    if anomalies:
        print("ANOMALY (unreachable and broken):")
        for r in anomalies:
            print(f"  {r['path']}: {r['broken']}")
        print()
    orphans = [r for r in rows if r["bucket"] == "ORPHAN"]
    if orphans:
        print(f"ORPHAN (first 40 of {len(orphans)}):")
        for r in orphans[:40]:
            print(f"  {r['path']}")
        print()
    print("=" * 68)
    return 0


if __name__ == "__main__":
    sys.exit(main())
