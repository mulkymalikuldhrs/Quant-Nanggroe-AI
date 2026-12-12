# F-11 — graph check is non-mutating and gated

**Date:** 2026-12-10
**Branch:** `reconstruct_rust` at `a372ad98`
**Owner:** OMP

## Claim

`scripts/graph_filter.py --check` computes the scan-scope filter in memory,
reports prospective counts, and writes nothing. The acceptance path is
`graph_gate.py` plus `check_graph_report.py`, and the current workspace graph
passes both.

## Measured evidence

| Step | Command | Result |
|---|---|---|
| build | `scripts/graph_build.py` | exit 0; 1009 modules, 2076 edges |
| semantic rebuild | `graphify update . --force --no-cluster` | exit 0; 35391 nodes / 79419 edges |
| filter | `scripts/graph_filter.py` | exit 0; `34851 nodes / 71344 edges recorded` |
| non-mutating check | `scripts/graph_filter.py --check` | exit 0; `34851 -> 34851`, no archived paths |
| artifact hash | `sha256sum graphify-out/graph.json` before/after `--check` | identical |
| gate | `scripts/graph_gate.py` | exit 0; `RESULT: 6/6 graph checks passed` |
| report check | `scripts/check_graph_report.py` | exit 0; `report==artifact: 34851 nodes · 71344 edges · commit a372ad98` |

Logs: `logs/graph_build_2026-12-10_final2.txt`,
`logs/graphify_2026-12-10_final2.txt`,
`logs/graph_filter_2026-12-10_final2.txt`,
`logs/graph_filter_check_2026-12-10.txt`,
`logs/graph_gate_2026-12-10_final2.txt`,
`logs/check_graph_report_2026-12-10_final2.txt`.

## Dependency note

The task listed `F-06` as a dependency because a missing `pbo.py` once failed
graph check 6. The current workspace graph passes 6/6, so the dependency is
historical and does not describe present behavior. `F-06` itself remains
pending on its own terms (PBO has no producer).

## Negative control

`--check` on a graph that would still leak archive paths exits 1 with
`FAIL: would still leak {...}` and writes nothing; the mutation path exists
only without the flag.
