# Legacy Task Reconciliation — 89 Blocked Tasks

Generated: 2026-11-26
Branch: `reconstruct_rust` · HEAD: `9ecd84bd6d819b77ecbcf584f00d3c6269db093d`
Ledger backup: `plan/reports/backups/legacy_reverify_2026-11-26/qna_plan.before.json`

## Scope and method

This document accounts for **all 89 tasks that were `blocked` at audit start** in
`plan/qna_plan.json`: 82 legacy W/R/G tasks plus 7 Q tasks whose authority is
founder-reserved. The partition below is exhaustive and disjoint (89/89 unique).
Nineteen have since been re-verified and marked `done`; those 19 remain done.
Current ledger has **71 blocked**: 63 of the original legacy scope plus 8 Q
tasks (the original 7 plus `Q8.3`, reopened 2026-11-26).

Method: read each task's acceptance/checklist, test whether its named input
exists in this clone, and run only checks that can execute safely. Test runs used
the pinned `.venv/Scripts/python.exe` with `TMP/TEMP/TMPDIR` redirected to
`.tmp_pytest/`; the default `%TEMP%\pytest-of-Hi` is inaccessible
(`WinError 5`) and caused spurious collection errors. No production data,
trading permission, broker, or kill-switch state was touched.

## Category summary

| Category | Count | Meaning |
|----------|-------|---------|
| Verified now | 19 | Acceptance re-ran and passed this session |
| Q blockers | 8 | Founder-reserved O6–O10 plus technical policy (Q8.3); see `Q_FINAL_REPORT.md` |
| Rust toolchain | 5 | `rustc`, `cargo`, `rustup` absent |
| Dashboard environment | 2 | remaining dashboard tasks: T6.6/T9.2 |
| VCS authority | 4 | commit/push/remote-description forbidden without review |
| Data/research evidence | 13 | required v2 evidence, journal history, or council artifacts absent |
| Quality gate red | 9 | pre-existing red (ruff, truth, docs drift, secret scan) |
| Dependency-blocked, re-verifiable | 12 | own tests/scripts exist, but an upstream task is blocked |
| Structural/rebrand | 18 | file/manifest/doc checks; case-by-case |

## 1. Verified now (19)

`T0.2`, `T0.10`, `T1.1`, `T1.2`, `T1.3`, `T1.4`, `T1.5`, `T1b.1`, `T1b.5`, `T1b.8`,
`T4.1`, `T4.3`, `T4.4`, `T6.7`, `T6.8`, `T6.9`, `G1.3`, `G2.2`, `G3.2`

Commands and exits: `plan/reports/legacy_reverify_2026-11-26/*.md`.
T0.2 re-ran the three gates (exit 0) plus the gate blind-spot test (10 passed).
T1.2 added the missing closed-set test (now 17 passed after T1.4). T1.3 created
the schema-v2 and dedup tests (46 + 7 passed). T1.4 created the single promotion
writer and proved it is the only write site. T1.5 pinned 31 reason codes.
G1.3 and G2.2 re-checked live-doc and monitoring/dashboard copy. G3.2
re-checked the archive legacy markers and preserved old-name references. T1b.1
corrected the root allowlist (32 tracked, not 33) and pinned it with a git-diff
test and a new-root-file negative control. T4.1 re-ran the walk-forward
harness check (exit 0) and the per-fold-fit test (3 passed).

## 2. Q blockers (8)

`Q4.5`, `Q6.3`, `Q7.1`, `Q7.2`, `Q8.3`, `Q9.1`, `Q9.2`, `Q9.3`

`Q4.5`, `Q6.3`, `Q7.1`, `Q7.2`, `Q9.1`–`Q9.3` are blocked by O6–O10 and are not
completable by an agent. `Q8.3` is blocked on a technical rate-limit policy
decision: the captured soak was all HTTP 429 while the harness counted only
>= 500 as errors; it must be re-run with a defined limiter policy. Q9 draft
packets are explicitly non-evidence.

## 3. Rust toolchain (5)

`R1`, `R2`, `R3`, `R4`, `R5`

No `rustc`/`cargo`/`rustup`. Q6.1 also found no measured port justification.
Installing a ~1 GB toolchain is an owner decision (O9).

## 4. Dashboard environment (2)

`T6.6`, `T9.2`

`dashboard/node_modules` is now installed (gitignored) and the full suite passes.
These two remain blocked for task-specific reasons, not environment absence:
`T6.6` depends on blocked `T2b.7`; `T6.7` is now done (shared `ProvenanceBadge`
plus page rendering and a 6/6 provenance test); `T9.2` depends on blocked
`T9.1`. `T6.8` and `T6.9` are now done.

## 5. VCS authority (4)

`T0.3`, `T8.2`, `G3.1`, `G3.3`

`T0.3` requires a clean tree; the preserved user worktree is intentionally dirty.
`T8.2`/`G3.3` require commit/push, prohibited without review. `G3.1` now has a
live asymmetry: the GitLab description is correct, but the Codeberg repository
`mulkymalikuldhr/Quant-Nanggroe-AI` returns HTTP 404 and is absent from the
account's repo list, so restoring or creating it is an owner action.

## 6. Data/research evidence (13)

`T3.3`, `T4.2`, `T10.4`, `T10.5`, `T12.1`, `T12.2`, `T12.3`, `T13.1`,
`T13.2`, `T13.3`, `T13.4`, `T14.1`, `T14.2`

- `T3.3`: 225 never-closed + 140 unpriced journal rows need MT5 history; not
  recoverable from this clone.
- `T4.2`: `data/oos_evidence/` has 3 files, all `GATE_FAILED`; no v2 evidence.
- `T10.4`/`T10.5`: no weekly/monthly council artifacts exist.
- `T12.x`/`T13.x`: no admitted/qualified candidate; Q4 measured 0 strategies with
  ≥200 trades and 1 positive Sharpe. Producing a "pass" would fabricate results.
- `T14.x`: independent validation requires O10; the prior artifacts were lost.
- `T13.4`: `scripts/promote_strategy.py` now exists, but no strategy has
  schema-v2 evidence that passes the gate; the task cannot produce a valid
  promotion without fabricating evidence.

## 7. Quality gate red (9)

`T1.6`, `T7.1`, `T7.3`, `T10.3`, `T10.6`, `T10.7`, `T15.6`, `G2.3`, `T5.5b`

Measured this session: `ruff check .` = 104 errors (103 fixable); `TRUTH.md` is
stale so `verify_truth.py --check` fails; `docs_drift_audit.py --check` has 103
allowlisted missing rows plus the corrected `plan/agent_prompts` rows;
`gitleaks`/`pip-audit` are not installed. These are pre-existing defects, not
regressions from this session. Fixing 104 lint errors is a separate reviewed
change, not evidence laundering.

## 8. Dependency-blocked, re-verifiable (12)

`T1b.7`, `T3.5`, `T4.5`,
`T2b.3`, `T2b.4`, `T2b.5`, `T2b.7`, `T2b.8`, `T2b.9`, `T5.4`, `T5.5`, `T10.2`

Several own tests pass (`test_journal_single_source`, `test_strategy_lifecycle`,
`test_self_eval_*`, `test_evolve_eval`, `run_wf_validation --check`,
`check_imports`), but the ledger dependency chain is blocked upstream
(`T1.3`→`T4.1`, `T1b.7`→`T3.5`, `T4.2`→`T4.5`→`T2b.*`). Marking them done would
violate `plan_lint` deps and misstate the chain. The remaining named tests
(`test_store_paths.py`, `test_demotion.py`, `test_evolver_real_only.py`) do not
exist; passing similarly named tests is not proof of the original contract. The
T1.3/T1.4/T1.5 chain is now closed: `test_evidence_v2.py`,
`test_backtest_dedup.py`, and `scripts/promote_strategy.py` were created and
verified this session. T4.1 is also closed: its dependency T1.3 is done and the
harness check exits 0. T4.3 and T4.4 closed after their two named tests were
written and the purge-gap and fill-bar defects they exposed were fixed. T4.5
stays blocked because `scripts/check_lifecycle.py` does not exist, so its
"0 missing" checklist line cannot be evaluated even though its acceptance test
passes.

## 9. Structural/rebrand (18)

`G1.1`, `G1.2`, `G2.1`, `T1b.4`, `T1b.6`,
`T2.1`, `T2.4`, `T2.6`, `T8.1`, `T8.3`, `T9.1`, `T10.1`, `T11.1`, `T15.1`,
`T15.2`, `T15.3`, `T15.4`, `T15.5`

These require file/manifest/doc inspection rather than a test suite. Some
evidence exists (`archive/ARCHIVE_MANIFEST.md`, `archive/ORPHANS_2026-10-23.md`,
`data/readiness.json`, `docs/T15_E_REPO_FEATURE_INTEGRATION.md`), but a
case-by-case rebrand/root-layout check has not been completed for the entries
listed here. `T0.2`, `T1.2`, `T1b.1`, `T1b.5`, `G1.3`, `G2.2`, and `G3.2`
were re-checked and moved to the verified category; the rest remain blocked,
not assumed done.

## Re-verification results this session

| Check | Result |
|-------|--------|
| `scripts/path_portability_gate.py` | exit 0 |
| `tests/test_path_portability.py` | 6 passed |
| `quant_nanggroe/tests/test_trading_permission.py` | 15 passed |
| `tests/test_single_entrypoint.py` | pass |
| `tests/test_journal_single_source.py` | pass |
| `tests/test_strategy_lifecycle.py` | pass |
| `tests/test_permission_evidence_gate.py` | pass |
| `tests/test_evolve_eval.py` | pass |
| `tests/test_self_eval*.py` (6 files) | pass |
| `scripts/check_imports.py` | clean |
| `scripts/run_wf_validation.py --check` | OK, 1 fold / 320 bars |
| `scripts/test_e_feature_integration.py` | `E_FEATURE_INTEGRATION_TEST_PASS` |
| `tests/test_gate_blindspot.py` | 10 passed |
| `tests/test_permission_writer_closed_set.py` | 17 passed |
| `quant_nanggroe/tests/test_evidence_v2.py` | 46 passed |
| `tests/test_backtest_dedup.py` | 7 passed |
| `tests/test_repo_root_allowlist.py` | 3 passed |
| root entries vs cleanup manifest | 0 missing; probe detected |
| `scripts/run_wf_validation.py --check` | exit 0, fold table |
| `tests/test_wf_per_fold_fit.py` | 3 passed |
| `tests/test_wf_validator.py` | 6 passed |
| `tests/test_momentum_sweep.py` | 6 passed |
| live docs old/new name (`rg -l`) | 0 old / 11 new |
| `deploy/monitoring/prometheus.yml` + `dashboard/src` (`rg`) | 2 + 2 refs |
| `ruff check .` | **104 errors** (pre-existing) |
| `verify_truth.py --check` | **fails** (stale generated file) |

## Disposition

- Re-mark only the 19 verified tasks `done`.
- Leave the other 70 `blocked` with their existing reasons; do not convert them
  to `deferred`, because `verify_q_gate.py` treats deferral as gate-passing and
  the underlying evidence is still absent.
- No fabricated tests, v2 evidence, council records, Rust parity, or journal
  backfill were produced.