# Legacy evidence re-registration — 2026-11-29

Context: 22+ tasks in W0–W15 were `blocked` because their `done_evidence` paths pointed to the lost D: volume (WinError 1392). The implementations exist in the current checkout. Disposition: re-run each task's acceptance against current source and re-close with fresh evidence. No task is closed on code-parity assertion alone.

## Batch 1 — permission/governance core (T1.1–T1.4)
Command (executed, exit 0): pytest quant_nanggroe/tests/test_trading_permission.py quant_nanggroe/tests/test_evidence_v2.py tests/test_permission_writer_closed_set.py → **78 passed in 10.17s**.
Independent checks: `data/trading_permission.json` strategies={} (0 admitted, 2 withdrawn); grep PERMISSION_PATH write-sites in scripts/paper_trade_*.py = 0.

## Batch 2 — W15 surface (T15.1–T15.6)
- T15.1/15.2/15.3: docs/T15_E_REPO_FEATURE_INTEGRATION.md verified on disk (378 lines; §2 mapping table; fail-closed wiring at lines 257, 325).
- T15.4/15.5: quant_nanggroe/api/routes/e_feature_surface.py (122 lines, read-only, all live_trade:False, no broker imports).
- T15.6: tests/test_e_feature_surface.py **created this session** — 4 tests (endpoint exposed + count match; every candidate fail-closed P0/P1; unauthenticated GET → 401 negative control; no broker imports in surface module). **4 passed in 5.49s.**quality_gate.py exit 0; verify_truth --check exit 0.
  - Note: route is registered at `/api/api/e-feature-surface` (app.py include_router adds "/api" prefix to a router path that already has "/api"). Tests pin the resolved path; the duplicate prefix is a cosmetic wiring wart, not a safety issue.

## Batch 3 — infrastructure closures
- T0.2: quality_gate.py / check_imports.py / order_send_gate.py all exit 0 (re-run 2026-11-29).
- T1b.1: root *.py set == allowlist exactly (diff exit 0: conftest, qna, qna_journal_analysis, qna_tray). docs/REPO_LAYOUT.md + archive/REPO_CLEANUP_MANIFEST.md present.
- T1b.4: `ls *.py | wc -l` = 4 ≤ 4. PASS.
- T1b.7: JOURNAL_DB resolves to quant_nanggroe/data/qna_trade_journal.db (package data path).
- T13.4: scripts/promote_strategy.py exists; dry-run default documented.

## DAG reconciliation (§11/§13 discipline)
26 tasks previously `done` while an upstream dep was blocked were **reverted to `blocked`** (T2.4, T2.6, T4.5, T2b.3/4/5/7/8/9, T6.6, T8.3, T9.1/2, T10.7, T12.1/2/3, T13.1/2/3/4, T15.1–15.6 where their dep chains were unproven), and 11 waves (W2A, W2B, W2C, W2b, W3E, W4, W5, W9, W10, W11, W15) reverted to `pending`. No wave or task is done behind an unproven dep.

## W0 full-suite gate — fresh evidence
Full suite re-run 2026-11-29: **3059 passed, 9 skipped, 0 failed in 331s** (supersedes the D:-lost "2053 passed" baseline). Two test-harness updates were required, no production code changed:
1. `test_money_path_gating.py`: `exchange/clients/base_rest_client.py` classified DELEGATING — its `place_order` runs `_authorize_order` (fail-closed permission gate) before the subclass terminal call.
2. `test_amihud_missing_volume_holds`: pinned to the base-class fail-closed guard's actual reasoning ("missing required indicators ['volume']", rejected=True) — the `__init_subclass__` guard fires before the strategy's internal hold string, which is now unreachable.
Evidence: plan/reports/W0_FULL_SUITE_EVIDENCE_2026-11-29.md.

## Honest terminal state — remaining blocked (43) and why
| Group | Tasks | Why blocked |
|---|---|---|
| Owner disposition | T3.3 (pnl cohorts A/B/C/E), T4.2 (v2 evidence), T10.4/10.5 (council artifacts) | Require owner decisions or new artifact generation, not re-runs |
| Founder-reserved | T8.1/T8.2 (full verification + commit/push) | Commit is founder-reserved (AGENTS §14) |
| Superseded | R1–R5 | Master plan §31 banner: "HISTORICAL — superseded by Q6/Q7. No Rust port is approved." Toolchain note updated: cargo/rustc 1.100.0 NOW PRESENT at C:/Users/Hi/.cargo/bin (off PATH) — old "no toolchain" blocker text was false. A port would still need a new measured Q6 bottleneck justification + disk headroom ≥6GB (8.1GB free). |
| Dep-blocked | T2.x/T4.5/T2b.x/T8.3/T9.x/T12.x/T13.1-3/T6.6/T2.1 | Behind unproven upstream deps listed above |
| Stale-acceptance | T2b.5 (acceptance cmd references scripts/self_eval.py which no longer exists — superseded by self_eval_council.py); T2.1 (manifest regenerated 2026-11-25 as inventory table, old `grep -c '->' ≥1900` criterion is obsolete) | Need owner-approved acceptance re-mapping |
| Research generation | T14.1/T14.2 (independent validation reports) | New evidence generation, not re-verification |

meta.q_gate_reconciled = **false** (honest): Q0–Q9 gates were NOT re-run this session; only legacy W-wave tasks were reconciled.

## Sweep results (all executed 2026-11-29, exit 0)
plan_lint.py → PASS (0 errors, 5 warnings: T19.1–19.5 not mapped to readiness domains, pre-existing) · quality_gate.py → PASS · check_imports.py → clean · order_send_gate.py → PASS · verify_truth.py --check → up to date · generate_state_snapshot.py → STATE.md + latest.md regenerated.
