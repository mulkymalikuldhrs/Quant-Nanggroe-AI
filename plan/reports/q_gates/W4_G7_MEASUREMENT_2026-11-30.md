# W4 / G7 measurement — graphify + ops (2026-11-30)

## Gate evidence

- Gate: G7
- Result: BLOCKED (T7.1 PASS; T7.2 and T7.3 fail on measured preconditions)
- Scope: `scripts/graph_filter.py --check` PASS; `scripts/repo_hygiene_gate.py` 42/47; `bash scripts/ci_local.sh` exits 1 at the Ruff stage.

## Per-task results

| Task | Command run now | Result |
|---|---|---|
| T7.1 Graphify final rebuild | `scripts/graph_filter.py --check` | PASS — verified no archived paths, report synced 30 749 nodes / 59 625 edges, backups 0 dated folders, exit 0 |
| T7.2 Hygiene gate invariants | `scripts/repo_hygiene_gate.py` | 42/47 — **blocked** (see failures) |
| T7.3 CI + runbook + security | `bash scripts/ci_local.sh` | **exit 1** at Ruff: 7 pre-existing import-order errors (see failures) |

## T7.2 failures (5)

```
RESULT: 42/47 checks passed
FAILED:
 - every archived doc has a status header: 26/42 MISSING [...]
 - no source file modified by the cleanup: DIRTY [300+ paths]
 - only known scratch untracked: untracked: [...]
 - journal untouched: 691bb2c6... (checksum differs from pinned)
 - kill switch still level_3 active: None/None
```

Four of the five are tree-state checks, not behavioural invariants: they assert
the worktree is the post-cleanup snapshot. The preserved worktree is 1 staged /
300 unstaged / 210 untracked by instruction (AGENTS §7.3, §9), so these checks
cannot pass without committing or discarding user work — a founder decision,
not an agent one. The fifth (archived-doc status headers, 26/42 missing) is a
real documentation invariant and is fixable, but only by editing 26 archived
documents, which is outside this task's write scope.

## T7.3 failure (1 stage)

`ci_local.sh` mirrors `.github/workflows/ci.yml` with `set -euo pipefail`. It
passed the truth gate (after `verify_truth.py` regeneration) and import
integrity, then Ruff returned 7 errors, all `I001` import-sorting in existing
test files not authored by this session:

```
tests/test_guardian_health_freshness.py:13
tests/test_journal_account_identity.py:14
tests/test_pnl_broker_reconciliation.py:18
tests/test_pnl_fields.py:8
tests/test_required_indicators.py:14
tests/test_rest_client_order_gating.py:21
tests/test_verify_truth.py:16
```

All are `ruff --fix`-able, but fixing them reformats preserved user files. That
call belongs to the founder; it is not an agent-side cleanup.

## Why this is blocked and not "deferred"

AGENTS §11: a task is done only when its acceptance command ran successfully.
T7.2's and T7.3's acceptance commands ran and failed. Deferral requires a
founder decision, so the tasks are recorded `blocked` with the measured reason
rather than closed.

## Commands

```
.venv\Scripts\python.exe scripts\graph_filter.py --check     # exit 0
.venv\Scripts\python.exe scripts\repo_hygiene_gate.py        # exit 1, 42/47
bash scripts/ci_local.sh                                     # exit 1 (Ruff, 7 I001)
```
