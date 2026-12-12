#!/usr/bin/env python
"""Check that GRAPH_REPORT.md agrees with graphify-out/graph.json.

Task T7.1's checklist asks for "report==artifact". A report that quotes counts
from a different graph than the one on disk is the failure mode this pins: the
graph was rebuilt (31 185 nodes) and then filtered (30 749), and a report left
quoting the pre-filter numbers is wrong in the direction that matters — it
claims more of the system is indexed than actually is.

`scripts/graph_filter.py` writes the authoritative block. This script compares
it, and the freshness commit, against graph.json.

Exit 0 when consistent, 1 otherwise.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
GRAPH = REPO / "graphify-out" / "graph.json"
REPORT = REPO / "graphify-out" / "GRAPH_REPORT.md"
HEADING = "## Post-filter counts (authoritative)"


def main() -> int:
    if not GRAPH.is_file() or not REPORT.is_file():
        print("GRAPH REPORT CHECK: FAIL - graph.json or GRAPH_REPORT.md missing")
        return 1

    graph = json.loads(GRAPH.read_text(encoding="utf-8"))
    nodes = len(graph.get("nodes", []))
    edges = len(graph.get("links", []))
    commit = str(graph.get("built_at_commit", ""))

    report = REPORT.read_text(encoding="utf-8", errors="replace")

    problems: list[str] = []

    if HEADING in report:
        block = report.split(HEADING, 1)[1].split("\n## ", 1)[0]
        m = re.search(r"(\d[\d,]*)\s*nodes\s*·\s*(\d[\d,]*)\s*edges", block)
        if not m:
            problems.append("post-filter block present but unparseable")
        else:
            rn, re_edges = int(m.group(1).replace(",", "")), int(m.group(2).replace(",", ""))
            if (rn, re_edges) != (nodes, edges):
                problems.append(
                    f"report says {rn} nodes / {re_edges} edges; "
                    f"graph.json holds {nodes} / {edges}")
        if commit and commit[:8] not in block:
            problems.append(f"post-filter block does not name commit {commit[:8]}")
    else:
        # No post-filter block: only acceptable when the report's own summary
        # already matches the artifact (graph was never filtered).
        m = re.search(r"(\d[\d,]*)\s*nodes\s*·\s*(\d[\d,]*)\s*edges", report)
        if not m or (int(m.group(1).replace(",", "")), int(m.group(2).replace(",", ""))) != (nodes, edges):
            problems.append("no post-filter block and the summary does not match graph.json")

    fresh = re.search(r"Built from commit: `([0-9a-f]+)`", report)
    if commit:
        if not fresh or not commit.startswith(fresh.group(1)):
            problems.append(
                f"report freshness commit {fresh.group(1) if fresh else 'missing'} "
                f"does not match graph.json {commit[:8]}")

    if problems:
        for p in problems:
            print(f"  - {p}")
        print("GRAPH REPORT CHECK: FAIL")
        return 1
    print(f"report==artifact: {nodes} nodes · {edges} edges · commit {commit[:8]}")
    print("GRAPH REPORT CHECK: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
