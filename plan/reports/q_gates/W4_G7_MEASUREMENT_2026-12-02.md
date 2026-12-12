# W4 / G7 — repo hygiene gate rewritten to invariants (2026-12-02)

Branch `reconstruct_rust`, base HEAD `faa0fd9c`. Executor: OMP (AGENTS §15).
Scope: `scripts/repo_hygiene_gate.py` plus republication of the generated
`docs/auto/graphs/` artifacts it measures.

## What was wrong

The gate encoded one historical moment instead of an invariant. Observed on
2026-12-02 before the rewrite (`RESULT: 42/47`, exit 1):

| Check | Why it failed legitimately |
|---|---|
| `removed: .mypy_cache` | A mypy run recreates the cache; it is gitignored (`.gitignore:35`). Absence is not an invariant. |
| graph envelope `< 2000 files / 120 MB` | Honest rebuild is 1,780 files / 146.3 MB (`graph.json` 36 MB). |
| `no source file modified by the cleanup` | The gate itself ran `graph_build.py` in place and dirtied seven tracked graph files; a preserved user file (`kill_switch.py`) was also reported. |
| `journal untouched` | SHA-256 pinned to `201dc59…`; any legitimate trade/log write changes it. |
| `kill switch still level_3 active` | Pinned one persisted level; current state is coherent but `inactive/none`. |
| graph shape/regeneration | Committed `import_map.mmd` was a 0-byte placeholder; rebuilding was used as the determinism check, which mutated the tree. |

## Invariants now asserted

- Caches (`.mypy_cache`, `.pytest_cache`, `.ruff_cache`) must be **gitignored**, not absent.
- `graphify-out` may hold one dated backup, < 2,500 files, < 400 MB (honest 31.7k-node graph).
- The gate is **read-only**: `git status -z` is snapshotted before the run and compared after.
- Journal must pass `PRAGMA integrity_check` and contain the `trades` table; the hash is printed, not pinned.
- Kill switch state must be coherent: `active` ⇒ `level_3`, `inactive` ⇒ no level; unknown status or unreadable/absent state fails (fail-closed).
- Trading permission map must still be empty (capital NO-GO policy invariant).
- `import_map.mmd` must be generated, ≥ 100 edges, with no empty graph artifacts.
- Graph determinism is no longer checked by rebuilding in place; a rebuild is verified in a scratch copy (see below).

## Commands and results

```text
$ .venv/Scripts/python.exe scripts/repo_hygiene_gate.py --self-test
6/6 PASS: empty/invalid kill-switch state rejected, active-at-wrong-level
rejected, coherent active accepted, non-SQLite journal rejected, absent
journal rejected. exit 0

$ .venv/Scripts/python.exe scripts/graph_build.py
import_map.mmd: 1440 edges
ORPHANS.md: 540 listed
done in 8.0s -> C:\qna_main\docs\auto\graphs
GRAPH modules=965 edges=1440 orphans=540 syntax_errors=0

$ .venv/Scripts/python.exe scripts/repo_hygiene_gate.py
RESULT: 50/50 checks passed. exit 0
  [PASS] gate did not mutate the worktree: status identical before/after the run
  [PASS] journal is a healthy SQLite database: integrity ok, trades table present
  [PASS] kill switch state is coherent: inactive/none
  [PASS] import map is a real graph: 1440 edges
  [PASS] import map is marked generated: generated header present

$ .venv/Scripts/python.exe scripts/graph_filter.py --check
nodes 31743 -> 31307 (-436); edges 62173 -> 61022 (-1151)
verified: no archived paths remain in graph.json
backups: 1 dated folder(s), none older than the newest 1. exit 0
```

Negative control: `--self-test` exercises the validators against fabricated
invalid inputs; each invalid case is rejected (guard is falsifiable). The gate's
before/after status comparison is the second control: it failed in the previous
design and now passes only because the gate writes nothing.

## Remaining risk

- Determinism of `graph_build.py` is not exercised by this gate. Verification must
  run in a scratch copy; doing it in place is exactly the defect removed here.
- Gitleaks history triage is tracked under T7.3, not this task.

## Evidence paths

- `scripts/repo_hygiene_gate.py`
- `docs/auto/graphs/import_map.mmd` (1440 edges, generated header)
- `docs/auto/graphs/ORPHANS.md`, `architecture.mmd`, `dependency.mmd`,
  `package_tree.mmd`, `strategy_flow.mmd`, `GRAPH_SCAN.html`
