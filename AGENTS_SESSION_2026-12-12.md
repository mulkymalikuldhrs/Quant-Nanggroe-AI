# QNA Session Context — 2026-12-12

Status: audit/inventory session. QNA capital **NO-GO**; no live trading; no commit/push.
Owner: Mulky. Agent: zxaq (Orca bot). Active workspace: `C:/qna_main` (Python runtime, branch `reconstruct_rust`). Sibling: `C:/qna_rust` (Rust workspace, `master`).

This file is a dated project log, not the source of truth. `AGENTS.md`, `CANONICAL.md`, and generated `TRUTH.md`/inventories remain authoritative. Do not hand-edit generated files; regenerate with the documented commands.

## Snapshot (verified 2026-12-12)

- **qna_main**: HEAD `3572f72aa`, 6 status entries; 2,981 tracked files / 1,660 `.py` / 644 `.md`; working-tree inventory 2,983 / 1,659 `.py` / 642 `.md`. Full suite **last run**: 4,143 passed / 18 skipped / 0 failed (620 s). Current gates: `check_imports` clean; `TRUTH.md --check` up to date; `plan_lint` **PASS** — 259 tasks / 234 done / 45 waves / 21 domains, 33 warnings (F-26 `causal.py` missing; 32 not mapped to readiness domains). OMP agent working; PR #57 OPEN, `MERGEABLE`, `UNSTABLE`; item #4 **In progress**. No commit/push.
- **qna_rust**: HEAD `cc0d0eb`, 46 status entries; 149 tracked / 48 `.rs` / 16 `.md`; working-tree inventory 265 / 70 `.rs` / 23,304 lines. 23 workspace members (`app` + 22 `qna-*`), including `qna-control-parity` and `qna-risk-policy` in the working tree (uncommitted at HEAD). Full `cargo test --workspace --all-targets`, `cargo fmt --all -- --check`, and `cargo clippy --workspace --all-targets -- -D warnings` exit 0. Disk C **839 MB free (100%)**; `qna_rust/target` 2.7 GB; ADR-009 gate 6.0 GB; release/CI still need ≥6.0 GB.
- **qna_main PR #57**: 11 checks FAILURE/SKIPPED (quality ubuntu/windows, image build, Vercel, pullfrog, Audit & Fix, security-scan; Deploy manual SKIPPED). omp agent working; no commit/push; capital NO-GO.

## Inventory/audit

- `qna_rust/COVERAGE.csv`: 2,801 rows. `MIGRATION_DELTA_2026-12-12.csv` maps all; **1,107 `PORT-*`** targets; **55 paths not found**; **2 `DONE-R1.1`**. R1 verified (fixtures 83; replay 82/82; targeted 83 passed / 1 ignored / 0 failed; full workspace exit 0). R2–R5 open; no mass copy; architecture separation; do not resurrect missing paths without tracing.
- Reports: `qna_main/plan/reports/QNA_FILE_AUDIT_2026-12-07/`, `QNA_INVENTORY_2026-12-08.csv`; `qna_rust/inventory/SUMMARY.md`/`INVENTORY.csv`; `qna_rust/MIGRATION_DELTA_AUDIT_2026-12-12.md`; `qna_rust/STALE_PATH_DISPOSITION_2026-12-12.csv`; `qna_rust/docs/MEASURED_STATE_2026-12-12.md`; `docs/REMAINING_PLAN_2026-12-12.md`; `docs/RUST_UI_AUDIT_2026-12-12.md`.
- Scope note: git counts are tracked files; the working-tree inventory includes untracked/generated files. Always state the scope when quoting counts.

## Data integrity / strategy gate

- `BTC-USD_1h`: 17,317 bars, 190 calendar holes, 51% zero volume, rho 0.0999, P(open==prior_close) 3.286% → **CORRUPT**.
- `BTC-USD_1d`: 730 bars, rho 0.0047, 7.682% → CLEAN (no sidecar).
- `EURUSD_1h`: 17,201 bars, 41.151% gap, zero volume → SUSPECT. `AUDUSD_1d...5y`: 1,301 bars, 526 holes, zero volume → SUSPECT. `BTC-USD_1d.5y`: 1,825 clean.
- `build_oos_evidence_v2.py` exits 2 / REFUSED: no OOS evidence may be built. No real OHLC history; no backtest/walk-forward on real data; no strategy promotion/live.

## Architecture / current runtime

- Python is the main runtime; Rust is the 23-crate sibling. Rust routes: `/api/rust-health` (NO-GO), `/api/paper/trade` (paper/simulated broker), `/api/paper/risk-gate` (Rust permission; no Python fallback on that path). Other routes proxy to Python. `qna-runtime` is a library, not wired to the Python order path. Paper routes are non-authoritative; `qna-execution`/`qna-order-gateway` have no broker/persistence/reconciliation. `QNA_LIVE_TRADING=0` default; no live trading; capital NO-GO.
- R1 fixes in the working tree: risk-gate symbol/NaN/ISO/symbol normalization, exit/ks paper routes, parity fixtures; clippy/fmt clean. qna_rust `README.md`/`MAP.md`/`HANDOFF.md` updated for 23 members, current full verification, and inventory counts.

## Constraints / governance

- No commit/push; no live trades; no capital/risk/permission/kill-switch/broker/account changes; no credentials/`.env` reading/copying; no deletion/overwrite/reset; no mass copy; one writer per file. Follow `AGENTS.md` §16/§17: OMP/Orca coordination; 20 distinct specialists for full audits/major campaigns; read-only specialists by default; workers need disjoint write scopes and acceptance commands; no build/release below 6.0 GB for release/CI.
- Disk cleanup: `AGENTS.md` §12 says `cargo clean` only with authorization or a reviewed manifest. One approval requested: `cargo clean`/`cargo clean -p` in `qna_rust` (build cache only) to free ~2.7 GB. Do not run until approved.
- Do not run the full qna_main suite concurrently with another pytest; use isolated temp outside the repo; if the tree changes during a run, discard/rerun.

## Next actions (ordered)

1. Owner approval for qna_rust build-cache cleanup (if disk cleanup needed); then rerun qna_rust release/CI evidence.
2. Reconcile the 55 missing paths; update `MISSING_COVERAGE`/`STALE_PATH`; no restore without tracing.
3. Rerun the qna_main full suite when the omp agent/tree/disk is stable; then rerun the qna_main gates; record the count/exit.
4. R2–R5 port plan with parity/replay/negative controls; start with the smallest independent unit; no mass copy; architecture separation.
5. Strategy audit after data cleanup; no backtest/walk-forward on corrupt data; no promotion/live.
6. UI/binary/self-improvement/plan later; qna_rust UI audit (tsc 0, 509 tests, next build not run); release build needs disk.
7. Update this doc with dated results; regenerate inventory/TRUTH via documented commands; verify read-back; no commit/push unless authorized.

## Key paths

- qna_main: `AGENTS.md`, `CANONICAL.md`, `TRUTH.md`, `STATE.md`, `plan/UNIFIED_MASTER_PLAN.md`, `plan/qna_plan.json`, `plan/reports/`, `docs/`, `data/`, `paper_state/`, `logs/`.
- qna_rust: `Cargo.toml` (23 members), `README.md`, `MAP.md`, `HANDOFF.md`, `MIGRATION_DELTA_AUDIT_2026-12-12.md`, `MIGRATION_DELTA_2026-12-12.csv`, `inventory/`, `docs/`, `app/src/units/{exit_ks,paper,risk_gate}.rs`, `qna-control-parity/`, `qna-risk-policy/`, `app/tests/`.
- Reports/logs: `qna_main/plan/reports/QNA_FILE_AUDIT_2026-12-07/`, `QNA_INVENTORY_2026-12-08.csv`; `qna_rust/inventory/SUMMARY.md`/`INVENTORY.csv`; `qna_rust/MIGRATION_DELTA_AUDIT_2026-12-12.md`; `STALE_PATH_DISPOSITION_2026-12-12.csv`; `qna_rust/docs/MEASURED_STATE_2026-12-12.md`, `REMAINING_PLAN_2026-12-12.md`, `RUST_UI_AUDIT_2026-12-12.md`.
- Credentials: never store/echo; only the two Desktop files when a task needs a key; not in this doc.

## How to update

Append a dated “Session YYYY-MM-DD” section or a new file. Do not edit `TRUTH.md`/`STATE.md`/generated docs by hand; regenerate with the documented commands. Back up protected files before edits; verify read-back. No commit/push unless explicitly authorized.
