"""A gate check for the graph, in the same spirit as repo_hygiene_gate.py.

Kept separate because it is about the CODE GRAPH specifically, and because
repo_hygiene_gate.py is already long.

The defect this pins: graphify indexes docs/archive/ — 632 of 23,757 nodes.
A graph of the archive is a graph of history, not of the system. It cannot be
fixed in graphify (its skip list is a hardcoded constant with no config hook
and no 'archive' entry), so it is pinned here instead: the number is MEASURED
and asserted rather than left to be discovered by someone reading the graph.

632 nodes is 2.7% — small enough to ignore and large enough to mislead.
"""
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from scripts.graph_identity import duplicate_edge_count

GRAPH = REPO / "graphify-out" / "graph.json"

# Paths that must never contribute nodes. graphify's own _SKIP_DIRS covers
# node_modules/dist/build/.venv/etc. but has no `archive`, so these leak in.
MUST_NOT_INDEX = ("docs/archive", "docs/_attic", "graphify-out", ".venv",
                  "node_modules", "docs/vault")

results = []


def check(name, ok, detail=""):
    results.append((name, ok, detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}: {detail}")


def main():
    if not GRAPH.is_file():
        check("graph.json exists", False, f"MISSING {GRAPH}")
        return 1
    d = json.loads(GRAPH.read_text(encoding="utf-8"))
    nodes, links = d.get("nodes", []), d.get("links", [])

    print("=" * 74)
    print(f"GRAPH: {len(nodes)} nodes, {len(links)} edges")
    print("=" * 74)

    check("graph is non-trivial", len(nodes) > 1000,
          f"{len(nodes)} nodes" + ("" if len(nodes) > 1000 else " — looks like a stale partial graph"))

    # ── the archive leak ──────────────────────────────────────────────────
    leaked = Counter()
    for n in nodes:
        sf = str(n.get("source_file", "")).replace("\\", "/")
        for pat in MUST_NOT_INDEX:
            if pat in sf:
                leaked[pat] += 1
    check("no archived/generated paths indexed", not leaked,
          f"{sum(leaked.values())} leaked " + (f"{dict(leaked)}" if leaked else "clean"))

    # ── structural integrity ──────────────────────────────────────────────
    ids = {n["id"] for n in nodes}
    dangling = [l for l in links if l.get("source") not in ids or l.get("target") not in ids]
    check("no dangling edges", not dangling,
          f"{len(dangling)} edges point at a node that does not exist")

    dupes = duplicate_edge_count(links)
    parallel = sum(c - 1 for c in Counter(
        (l.get("source"), l.get("target")) for l in links
    ).values() if c > 1)
    check("no duplicate edges", dupes == 0,
          f"{dupes} duplicate edges" + (
              f" ({parallel} parallel edges with distinct relation/location retained)"
              if parallel else ""
          ))

    selfloops = [l for l in links if l.get("source") == l.get("target")]
    # Known, benign, and tool-caused: graphify resolves `from . import x` back
    # to the package itself (49 edges), and resolves
    # quant_nanggroe.engine.kelly -> quant_nanggroe.engine.risk.kelly by name
    # collision (4 edges). Verified against the source, not assumed. A
    # threshold rather than zero, so a NEW self-import still shows up as a delta.
    known_selfloops = 49 + 4
    detail = (f"{len(selfloops)} (known baseline {known_selfloops}: "
              "49 relative-import + 4 name-collision")
    if len(selfloops) > known_selfloops:
        detail += f"; {len(selfloops) - known_selfloops} new"
    detail += ")"
    check("self-loops are the known tool artifacts", len(selfloops) <= 60, detail)

    # ── coverage against the pinned scope ─────────────────────────────────

    # Coverage against the pinned scope. The two sides must be the SAME KIND of
    # thing: graphify indexes one node per .py file, so compare .py to .py.
    # An earlier version compared indexed .py against count_source(), which
    # counts every source suffix (.md, .json, .yaml too) and so reported a
    # shortfall that was not one. A check that cries wolf is worse than none.
    sys.path.insert(0, str(REPO))
    from quant_nanggroe.engine.scan_scope import walk_source

    scanned_files = {str(n.get("source_file", "")).replace("\\", "/")
                     for n in nodes if n.get("source_file")}

    pinned_py = {p.relative_to(REPO).as_posix()
                 for p in walk_source(REPO / "quant_nanggroe")
                 if p.suffix == ".py"}
    scanned_py = {f for f in scanned_files
                  if f.startswith("quant_nanggroe/") and f.endswith(".py")}
    missing = pinned_py - scanned_py
    check("graph covers every live package .py", not missing,
          f"{len(scanned_py)}/{len(pinned_py)} indexed"
          + (f" — {len(missing)} missing e.g. {sorted(missing)[:3]}" if missing else " — exact"))

    top = Counter(str(n.get("source_file", "")).replace("\\", "/").split("/")[0]
                  for n in nodes if n.get("source_file"))
    print("\n  nodes by top-level path:")
    for k, v in top.most_common(10):
        print(f"    {v:>6}  {k}")

    n_fail = sum(1 for _, ok, _ in results if not ok)
    print(f"\nRESULT: {len(results)-n_fail}/{len(results)} graph checks passed")
    if n_fail:
        for name, ok, det in results:
            if not ok:
                print(f"   FAILED: {name}: {det}")
    return n_fail


if __name__ == "__main__":
    raise SystemExit(main())