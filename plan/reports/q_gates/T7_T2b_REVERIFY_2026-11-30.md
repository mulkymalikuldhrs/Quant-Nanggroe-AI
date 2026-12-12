# T7.1 + T2b.5 re-verification — 2026-11-30

Branch `reconstruct_rust` · HEAD `9d196bbe90754aed8513d2b7043170de78003653`.

## T7.1 — Graphify final rebuild

Blocker was: `graphify-out/graph.json` carried `built_at_commit 9ecd84bd` while
HEAD is `9d196bbe`; the graph described a tree that no longer existed.

```
$ python -m graphify update .        # "python" = 3.14 user site, where graphify is installed
[graphify watch] Rebuilt: 31185 nodes, 60776 edges, 1327 communities
[graphify watch] graph.json and GRAPH_REPORT.md updated in graphify-out
EXIT=0   (log: plan/reports/q_gates/_graphify_rebuild_2026-11-30.log)

$ python -c "... graph.json['built_at_commit']"
built_at_commit 9d196bbe90754aed8513d2b7043170de78003653
$ git rev-parse HEAD
9d196bbe90754aed8513d2b7043170de78003653

$ .venv\Scripts\python.exe scripts/graph_filter.py
nodes  31185 -> 30749  (-436)
edges  60776 -> 59625  (-1151)
   405  under excluded dir quant_nanggroe/engine/strategies/archive/
    31  under excluded dir dashboard/archive/
verified: no archived paths remain in graph.json
report synced: 30749 nodes / 59625 edges recorded in GRAPH_REPORT.md

$ .venv\Scripts\python.exe scripts/graph_filter.py --check     # EXIT=0
$ .venv\Scripts\python.exe scripts/graph_gate.py               # 6/6 checks passed
$ .venv\Scripts\python.exe scripts/check_graph_report.py
report==artifact: 30749 nodes · 59625 edges · commit 9d196bbe
GRAPH REPORT CHECK: PASS
```

Two defects were fixed rather than worked around:

1. **Report contradicted its artifact.** `GRAPH_REPORT.md` kept quoting the
   pre-filter 31 185 / 60 776 after the filter had removed 436 nodes and 1 151
   edges. `scripts/graph_filter.py` now writes a
   `## Post-filter counts (authoritative)` block with the curated counts and
   the commit.
2. **The checklist's `scripts/check_graph_report.py` did not exist.** Implemented
   as the mechanical comparison it was meant to be: parse the authoritative
   block, compare against `graph.json`, verify the freshness commit. It fails on
   a mismatch instead of trusting the report.

The pre-filter graph is kept at `graphify-out/graph.9ecd84bd.bak.json` for
rollback; `graphify-out/` is gitignored.

## T2b.5 — Persisted cadence + decision log (acceptance re-map)

Blocker was: acceptance run `python scripts/self_eval.py --twice`, but
`scripts/self_eval.py` was superseded by `scripts/self_eval_council.py`.

| Original criterion | Re-mapped criterion |
|---|---|
| `python scripts/self_eval.py --twice` → same | `.venv\Scripts\python.exe scripts/self_eval_idempotence_check.py` → PASS (two evaluations of the same book at the same instant are byte-identical) |

The re-map keeps the property (a persisted cadence must be deterministic) and
drops the dead entry point. Recorded in the ledger field `acceptance_remap`
before the status change.

```
$ .venv\Scripts\python.exe scripts/self_eval_idempotence_check.py
self-eval: repeat evaluation identical (state=ok, strategies=1, sha256=fbbf06d435c2fa3d)
SELF-EVAL IDEMPOTENCE: PASS
EXIT=0
```

Supporting artifacts (verified present 2026-11-29, re-checked today):
- `data/self_eval_state.json` — persisted state, `schema_version: 1`.
- `quant_nanggroe/engine/agentic/autonomous.py:3832` — append-only weekly
  `KEEP/TUNE/KILL/ARCHIVE` decision log (`decision_log_path=DEFAULT_DECISION_LOG_PATH`
  passed at :567).
- `quant_nanggroe/engine/analytics/self_eval.py:805` — `record()` compares
  against the previous record and writes atomically; a corrupt previous record
  raises instead of silently resetting baselines.

Negative control: `scripts/self_eval_idempotence_check.py` fails (exit 1) if any
field differs between the two evaluations; it is not a constant `exit 0`.
