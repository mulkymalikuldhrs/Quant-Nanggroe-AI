# Final Measured Status — 2026-12-10

Read-only facts captured from the current worktree (`reconstruct_rust`,
`a372ad989` + uncommitted work). A green item is a measured result, not a
permission.

## Verdict

| Domain | Status | Basis |
|---|---|---|
| Real capital | **NO-GO** | No admitted strategy; 0/3 OOS candidates pass; enforced in code |
| Strategy admission | **NO-GO** | No candidate meets refit + PBO + deflated DSR + 200-trade + verified-feed gates |
| Research campaign | 3 candidates, 0 admitted | `CAMPAIGN_2026-12-10.md`: PF 1.5886/61, 1.4920/25, 1.4094/27 |
| Paper/demo/live execution | **NO-GO** | Admission gates open; demo held |
| Existing-exposure risk gate | **GO** | Gateway reads the broker book; 10-lot 1.1M book vs 100k equity rejects a 0.01-lot order; unreadable book refuses (`tests/test_risk_position_book.py` 4) |
| Backtest screen (118) | **MEASURED, NOT ADMISSION** | 32 pass / 37 fail / 49 no-trades; three passes have 1/8/6 trades (`plan/reports/BACKTEST_ALL_2026-12-10.md`) |
| Walk-forward (115) | **NO-GO** | Max test Sharpe 0.4083 over 4 windows; 51 rows unmeasured; 0 strategies usable (`plan/reports/BACKTEST_ALL_2026-12-10.md`) |
| Development stage (tests) | **GO** | 3,744 passed, 13 skipped, 0 failed, 540 s, both configured roots (`logs/pytest_full_2026-12-10_r10.txt`) |
| API authentication | **GO (hardened)** | Origin-bound local ADMIN, shipped JWT secret refused at boot, TRADER/ADMIN gates on mutating routes (`tests/test_route_role_gates.py` 10, `test_api_local_auth_mode.py` 9) |
| API availability | **BLOCKED** | Boot refuses the shipped `qna-local-jwt-secret-change-me`; founder must rotate `QNAI_JWT_SECRET` |
| Continuous runtime | **PARTIAL** | Scheduler/evolution persistence wired; no unattended paper session drill |
| Dashboard build | **GO** | `next build` succeeded; `tsc --noEmit` clean |
| Python quality gate | **GO** | compile + path + order-send checks pass |
| Phantom gate | **GO** | baseline 104, new 0, first-party phantom 0 |
| Import check | **GO** | `check_imports: clean` |
| Graph transparency | **GO** | 6/6 checks; report == artifact (34,880 nodes / 71,415 edges) |
| `TRUTH.md` | **GO** | regenerated; `--check` reports up to date |
| Plan ledger | **GO** | `plan_lint`: 0 errors, 9 readiness-map warnings |
| `T7.3` lint/types | **BLOCKED** | `ruff` 45 findings; `mypy` 5,961 errors / 727 files — recorded, not waived |
| Windows/Linux binary | **BLOCKED** | ADR-009 disk gate: 4.9 GB free vs 6.0 GB required |
| Rust migration | **PARTIAL** | 20 workspace members / 165 authored test functions; last recorded green run 162 passed / 19 crates on 2026-12-10 predates `qna-vix-gate`; not rerun this session at 4.9 GB (ADR-009); Python remains the runtime |

## Why strategy admission is still NO-GO

- OOS samples 52 / 128 / 154 trades, below the 200 floor.
- OOS profit factor 1.004–1.103, below 1.30.
- No per-fold refit; PBO/CSCV absent (F-06); DSR undeflated.
- The only 1h dataset is CORRUPT (`BTC-USD_1h.tradeable.csv`, 7 holes) with
  `venue_provenance: UNVERIFIED`, `admission_eligible: false`; admission
  grading on it would be invalid.
- 19 registered names still lack `GateEvidence`.

## Unwired capabilities — blockers, not stubs

`plan/reports/WIRING_BLOCKERS_2026-12-10.md`:

1. Evolutionary search has no strategy-parameter contract or real fitness path.
2. RD-Agent steps need the absent `rdagent` package; the loop fails closed.
3. `FailoverDataProvider` would duplicate `DataProviderManager` policy.
4. `qna.py export` and `/api/export/*` already exist.

## Not attempted

- G16 backup/restore drill.
- G18 unattended paper session.
- G20 clean-environment build.
- Independent-reviewer gates G07/G08/G09/G14/G15.

These are open work, not passes. Capital remains **NO-GO**.
