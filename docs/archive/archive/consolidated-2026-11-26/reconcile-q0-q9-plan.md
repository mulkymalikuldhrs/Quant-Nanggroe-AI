ARCHIVED 2026-11-26 — superseded by plan/UNIFIED_MASTER_PLAN.md and plan/qna_plan.json (see plan/reports/PLAN_CONSOLIDATION_AUDIT_2026-11-26.md)

# Reconcile Q0–Q9 Plan

## Context
The current repository is in plan mode with read-only working tree. The baseline must be captured, evidence gaps resolved, and the task DAG reconciled with UNIFIED_MASTER_PLAN.md §§37–38 and qna_plan.json. The central issue is missing audit evidence (D: drive corruption) affecting Q0 and subsequent gates.

## Approach
1. **Capture Baseline** – Record git status, HEAD, remotes, toolchain, and untracked files.
2. **Regenerate Evidence** – Re-run `python scripts/verify_truth.py` to generate fresh `TRUTH.md` and audit files.
3. **Validate Baseline** – Run `python plan/plan_lint.py` and `python scripts/quality_gate.py` to ensure baseline passes.
4. **Resolve Blocked Tasks** – Address missing evidence and dependencies for tasks T0.2, T1.x, T2.x, etc., using recovered evidence and re-running acceptance commands.
5. **Reconcile Task DAG** – Ensure task dependencies, owners, and write scopes align with UNIFIED_MASTER_PLAN.md and qna_plan.json.
6. **Update Task Ledger** – Mark tasks as done with evidence paths once verification succeeds.
7. **Final Validation** – Re-run plan_lint, verify all gates, and produce final evidence package.

## Critical Files & Anchors
- `plan/qna_plan.json` – task definitions, dependencies, status.
- `plan/UNIFIED_MASTER_PLAN.md` §§37–38 – gate definitions and execution sequence.
- `STATUS_INDEX.md` – measured state and evidence gaps.
- `GAPS.md` – evidence-lost tasks and resolutions.
- `TRUTH.md` – generated state of the repository.
- `CANONICAL.md` – policy constraints (trading permission gate SHUT, fail-closed principle).

## Verification
- End-to-end proof: after each major step, run `python scripts/verify_truth.py --check` and confirm green exit.
- Acceptance: each task must have its `acceptance` command executed with exit code 0 and `negative_control` demonstrating rejection where applicable.
- Evidence: `done_evidence` paths must be created and referenced in the task ledger.

## Assumptions & Contingencies
- D: drive corruption is the cause of missing audit files; re-running verification scripts will regenerate them.
- The current git state (reconstruct_rust branch, commit 9ecd84bd6d819b77ecbcf584f00d3c6269db093d) is stable and represents the baseline.
- All toolchain components (Python 3.14.6, .venv packages) are functional and can execute verification scripts.
- No live trading or capital changes will be made during this planning phase.
