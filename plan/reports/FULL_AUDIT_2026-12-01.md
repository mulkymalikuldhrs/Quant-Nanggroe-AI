# QNA Full Repository Audit — 2026-12-01

**Scope:** every tracked area of `C:/qna_main` — runtime, connectors, risk, execution, strategies, backtest/OOS, data pipeline, scripts, API, dashboard, tests, operations, documentation, plan ledger, folder hygiene.
**Repository:** branch `reconstruct_rust`, baseline `9d196bbe90754aed8513d2b7043170de78003653`, ~531 pre-existing modified/untracked files preserved.
**Method:** 20 independent read-only area audits (founder-mandated), then verification of every consolidated claim against current code by the single writer (OMP). This report records evidence, not a readiness verdict.
**Capital status: NO-GO unchanged.** Nothing in this report authorizes live capital, lifts a kill switch, or promotes a strategy.

## 1. Coverage

| Area | Audit source | Result |
|---|---|---|
| Risk / portfolio | `AuditRisk` | consolidated |
| Execution safety | `AuditExecSafety` | consolidated |
| Kill switch / permission ledger | `AuditKillSwitch`, `AuditPermissionLedger` | consolidated |
| Strategies / lifecycle | `AuditStrategies` | consolidated |
| Backtest / OOS / CPCV | `AuditBacktest` | consolidated |
| Security / secrets | `AuditSecurity` | consolidated |
| Operations / runbooks | `AuditOpsRun` | consolidated |
| API routes | `AuditApiRoutes` | consolidated |
| Data pipeline | `AuditDataPipeline` | consolidated |
| Evolution / self-improvement | `AuditEvo` | consolidated |
| Rust plan / MT5X vendor | `AuditRustPlan`, `AuditMt5xVendor` | consolidated |
| Tests / CI | `AuditTests` | consolidated |
| Dashboard | `AuditDashboard` | consolidated |
| Folder tree / artifacts | `AuditFolderTree` | consolidated |
| Master plan / ledger | `AuditMasterPlan` | consolidated |
| Agent orchestration | `AuditAgentOrchRetry` | consolidated |
| Documentation | `AuditDocs` | consolidated |
| Scripts | `AuditScriptsRetry` (original `AuditScripts` parked empty) | consolidated |
| Connectors | `AuditConnectorsRetry` (original parked) | consolidated |
| Journal reconciliation | manual (scout parked) | consolidated; see §9 |
| Plan ledger cross-check | manual + `plan_lint.py` | consolidated |

Unrecovered original scouts: `AuditScripts`, `AuditConnectors`, `AuditJournalRecon` — replaced by retries or direct inspection above. No area is unexamined.

## 2. Severity summary

| Severity | Found | Fixed this session | Open |
|---|---:|---:|---:|
| P0 | 4 | 4 | 0 |
| P1 | 36 | 20 | 16 |
| P2 | 26 | 3 | 23 |
| P3 | 17 | 2 | 15 |

P1 arithmetic: 22 items are itemized in §4.2–4.4 (P1-01…P1-22); 14 further
P1s from the same audit batch were closed by FIX-01–15 (FIX-09 is a P2 dead-code
removal) and carry no P1-xx id. Itemized rows marked **FIXED** in §4 are
P1-01, P1-02 (FIX-16), P1-05 (FIX-20), P1-13 (FIX-17), P1-18, P1-19 (FIX-18).
The 16 open rows are exactly P1-03, P1-04, P1-06…P1-12, P1-14…P1-17 and
P1-20…P1-22.

A P0 is "evidence a future GO decision would consume is fabricated or a safety path is unreachable". No P0 remains open. Open P1s are **not** uniformly benign: P1-03 and P1-04 are execution-safety gaps (a direct order path that skips the kill-switch stack) and therefore block any live-capital GO; the remaining open P1s fail toward refusal or toward false evidence.

## 3. Fixed in this session (verified)

| ID | Fix | Evidence |
|---|---|---|
| FIX-01 | Admission (strategy-stage) gate added to `order_gateway.send_order_request`, first inside `_gate_permission`; reason codes `ADMISSION_UNREADABLE` / `ADMISSION_NOT_RECORDED` / `ADMISSION_REFUSED` | `quant_nanggroe/engine/execution/order_gateway.py:91-136,150`; `tests/test_order_send_routing.py` 17 passed |
| FIX-02 | `StrategyLifecycleManager.mark_active` added; successful tune reactivates a KILLED strategy, ARCHIVED stays absorbing | `quant_nanggroe/engine/strategy_lifecycle.py:266-281`; `self_improvement.py:652-665`; 67 passed |
| FIX-03 | **Open-position MTM now reaches the kill switch every COT cycle.** `update_mtm` had zero production callers; the guard sums broker-truth `profit` before any close decision. Non-finite/unreadable profit is not fed; flat feeds a measured `0.0` | `risk/cot_position_guard.py:149,222`; `tests/test_cot_mtm_feed.py` 5 passed |
| FIX-04 | **`RiskManager.__init__` load-order bug:** `_load_state()` ran before `drawdown_monitor` existed, so every manager with a persistence backend silently discarded persisted equity/PnL. Load now runs once, last; initial equity applied only when state is absent | `risk/manager.py` `__init__`; `tests/test_cot_mtm_feed.py` (no `AttributeError` log) |
| FIX-05 | Total-book concentration gate enforced in `ExecutionManager.execute_order`; reduces exempt; unmeasurable book fails closed | `execution/manager.py:766-836`; `tests/test_aggregate_risk_limits.py` 13 passed |
| FIX-06 | Per-asset 3x-ATR hard stop wired into the per-cycle loop (`asset_hard_stop`); tightening-only preserved; unmeasurable ATR/book does nothing | `agentic/autonomous.py` `_asset_hard_stop_violation` + Step 1.2d; `tests/test_asset_hard_stop_wiring.py` 4 passed |
| FIX-07 | Evolution cycle confined to proposals unless the journal is broker-deal-reconciled (`journal.broker_reconciled`); no auto-disable/weight change on unreconciled PnL | `agentic/autonomous.py:693-771`; `tests/test_autonomous_evolution_wiring.py` 4 passed |
| FIX-08 | Exchange failover `TypeError`: `risk_reducing` now in `ExchangeManager.place_order` and forwarded on primary + failover paths | `exchange/manager.py:364-443`; `tests/test_exchange_failover_risk_reducing.py` 1 passed |
| FIX-09 | Dead shadowed `_decision_side(decision, symbol)` deleted (a short "profitable" decision would have closed with a sell) | `agentic/autonomous.py` (single definition remains) |
| FIX-10 | Walk-forward runner no longer fabricates OOS evidence | `scripts/walkforward_runner.py`; `test_no_fabricated_oos_evidence.py` 11 passed |
| FIX-11 | CPCV purge/embargo applied per contiguous run, not global span | `engine/backtest/cpcv.py`; `tests/test_cpcv_leakage.py` 4 passed |
| FIX-12 | Binance/Polygon provider timestamps forced UTC | providers; tests |
| FIX-13 | MT5X terminal-call safety gates proven; MT5X is the wired broker data source | `connectors/mt5x_broker.py`; `tests/test_mt5x_broker.py` 30 passed |
| FIX-14 | `exchange/mt5_broker.py` routed through `send_order_request` for all four actions; zero raw `order_send` outside allowlist | `test_order_send_routing.py`, `test_money_path_gating.py` |
| FIX-15 | MT5 deal sync now overwrites a stale non-zero estimate with broker `profit+commission+swap` and logs the correction | `journal_sync.py:1144`; `tests/test_journal_row_identity.py` 7 passed |
| FIX-16 | Paper-completion OOS decay reads `backtest_baseline.json` + `source`; missing/non-positive/unmeasured baseline fails closed. Registry gate no longer prints PASSED after a failed registry check | `scripts/paper_completion_gate.py`, `scripts/permission_evidence_gate.py`; `py_compile` OK |
| FIX-17 | Dashboard dead routes: history repointed to `/api/trade-history`; pending/cancel and QuantMuse signals render as explicitly unimplemented instead of calling missing APIs | `dashboard/src/app/trading/page.tsx`, `LiveTradeTicket.tsx`, `QuantMusePanel.tsx`; `npx tsc --noEmit` exit 0 |
| FIX-18 | Test environment isolation: per-session random `QNAI_JWT_SECRET`; `QNA_BROKER_BACKEND`/`QNA_MT5X_ENABLED` cleared for every test | `tests/conftest.py`; `test_builder_multiterminal.py` 7 passed with mt5x exported |
| FIX-19 | **`_journal_close_fill` estimate removed (P1 §7):** the manager no longer writes `(exit-entry)*qty*contract_size` as realized PnL. A close without `broker_realized_pnl` records observed truth (exit price, commission, close time) and files `outcome=UNRESOLVED, close_reason="awaiting_broker_deal"`; the broker deal sync (`sync_mt5_deals` via `history_deals_get`) remains the only PnL authority | `engine/execution/manager.py:247-258`; `tests/test_pnl_fields.py` + `test_pnl_broker_reconciliation.py` + `test_close_path_outcome.py` + `test_journal_row_identity.py` → 19 passed |
| FIX-20 | **P1-05 magic attribution:** `exchange/mt5_broker.py` no longer hardcodes `"magic": 9001`; known strategies get `magic_for_strategy`, a deliberate `options["magic"]` config is honored, anything else is `UNKNOWN_MAGIC` (same rule as `connectors/mt5_broker.py:624-628`) — no order can be credited to a phantom strategy book | `quant_nanggroe/exchange/mt5_broker.py:659-682,690`; `test_order_send_routing.py` 17 passed, `test_live_order_path.py`+`test_gate_blindspot.py` 38 passed |
| FIX-21 | **Live journal migrated off legacy `UNIQUE(ticket)`:** `_ensure_schema` → `_migrate_trades_composite_identity` executed against `quant_nanggroe/data/qna_trade_journal.db`. Backup `quant_nanggroe/data/backups/qna_trade_journal.20261201-181451.db` (110 592 B) taken first. Verified: 145 rows, ids 1–171, `sum(pnl)=-3.64` preserved; inline `ticket INTEGER UNIQUE` gone, `UNIQUE(broker_id, account_login, ticket)` present, `trades_legacy_t192` dropped | `journal_sync.py:211-341`; post-migration `tests/test_journal_row_identity.py` + `test_journal_account_identity.py` + `test_journal_single_source.py` + `test_journal_unresolved.py` + `test_journal_stats_denominator.py` + `test_journal_evidence_predicates.py` → 71 passed |

## 4. P0 / P1 — open

### 4.1 Evidence fabrication at the front of the scripts pipeline (P0)

**Status: all four FIXED this session, each with an executed negative control.**

| ID | Evidence | Impact | Remediation / acceptance |
|---|---|---|---|
| P0-01 | `scripts/fetch_real_ohlcv.py` — synthetic fallback wrote GARCH bars into the shared `cached_ohlcv` cache | Synthetic prices indistinguishable from fetched prices | FIXED: `save_csv(synthetic=True)` writes `data/synthetic_ohlcv/` + provenance sidecar (generator, seed 42, warning). Negative control executed: synthetic run left `cached_ohlcv` byte-identical; sidecar verified |
| P0-02 | `scripts/alpha_destruction.py` — WF windows recorded into `STRATEGY_REGISTRY` without a data-source check | Registry could carry synthetic walk-forward evidence | FIXED: `WalkForwardResult.data_source` field added (`_registry_impl.py:51`); `record_walk_forward` gated on `use_real`; synthetic runs log local-audit-only notice. Tests: `tests/test_wf_data_source_provenance.py` 3 passed (roundtrip + negative control) |
| P0-03 | `scripts/seed_paper_state.py` — fabricated performance artifacts, kill-switch fallback | Seeded workspace presented fabricated results | FIXED: `--i-understand-this-is-fixture-data` required flag; writes confined to `paper_state/fixtures/`; no kill-switch file. Negative control executed: no-flag run exits 2, zero root artifacts |
| P0-04 | `scripts/calibrate_slippage.py` — synthetic fallback wrote `docs/SLIPPAGE_CALIBRATION.md` | Cost model calibrated on invented fills | FIXED: `using_synthetic` refusal gate (exit 2, report printed not written); extended to pnl.csv-derived trades (also synthetic reconstruction). Negative control executed: canonical doc byte-identical after synthetic run |

### 4.2 Execution safety (P1)

| ID | Evidence | Impact | Remediation |
|---|---|---|---|
| P1-01 | **FIXED (FIX-16).** `scripts/permission_evidence_gate.py:329` — `if not violations and (registry_ok or True):` | Dead condition on an admission gate; misleading PASS text when the registry check failed | Replace with `and registry_ok`; negative control: unregistered strategy yields a non-zero exit |
| P1-02 | **FIXED (FIX-16).** `scripts/paper_completion_gate.py:28,201-211` — `BACKTEST_SHARPE = -0.335` hardcoded, and a negative backtest Sharpe passes "decay <= 0.335" trivially | The paper→live decay condition cannot fail on the current evidence | Read the pre-registered backtest Sharpe from evidence; require positive baseline and OOS trade floor; negative control: missing baseline = FAIL |
| P1-03 | `connectors/mt5_broker.py:488-673` — `place_order` enforces permission + identity but **no kill-switch gate** | A direct caller of the connector bypasses a Level 1–3 halt | Route all four actions through `send_order_request`, as `exchange/mt5_broker.py` now does |
| P1-04 | `connectors/mt5x_broker.py:465-472` — modify/close go to the CLI ungated | Risk-reducing actions are lower risk, but a widening modify and an unauthorized close are not gated | Wrap both in the terminal gate stack (kill switch + permission + monotonicity) |
| P1-05 | **FIXED (FIX-20).** `exchange/mt5_broker.py:656` — magic hardcoded `9001`; no per-order identity re-verification | Orders attributed to the wrong strategy; identity checked once at connect | Use `magic_for_strategy`; re-read identity immediately before send |
| P1-06 | `scripts/purge_archive_wf.py:15` — deletes `archive_*` keys from the live WF registry with a non-atomic write, no backup | One crashed write destroys walk-forward history | Atomic write + backup + schema check; dry-run default |
| P1-07 | `scripts/kill_negative_strategies.py:27-47` — direct JSON edit of `paper_state/strategy_lifecycle.json`, fabricates `state_history` with zero trades | Bypasses `StrategyLifecycleManager` transition invariants | Route through the lifecycle manager; refuse unknown transitions |
| P1-08 | `engine/execution/order_gateway.py:161-166`, `services.py:77` — bare `RiskManager()` with no broker handle/account scope | Preview and adapter paths ride stale equity, not the account under trade | Resolve the builder-registered per-account manager; bare construction only as fail-closed refusal |
| P1-09 | `strategies/strategy_disabler.py:86,94` writes `__disabled__` sentinel, competing with `StrategyLifecycleManager` | Two lifecycle stores disagree about whether a strategy is tradable | Delete the sentinel path; disable through the manager only |
| P1-10 | `evolution_config.py` persists to CWD-relative `data/evolution_config.json`; `POST /api/evolution/config` can set risk-gate thresholds | A request can move a risk gate through configuration | Move to the anchored data dir; remove threshold keys from the writable surface |
| P1-11 | `engine/evolution/evolution_scheduler.py:140-200` — drawdown trigger uses PnL ratio, not equity drawdown | Evolution fires on the wrong quantity | Trigger on `DrawdownMonitor` state or reconcile the definition |
| P1-12 | `StrategyEvolver` → `StrategyRegistry.update_params` unledgered | A registry mutation is a de-facto promotion with no admission record | Emit a lifecycle/ledger event per update; reject if the stage transition is illegal |

### 4.3 Dashboard / API (P1)

| ID | Evidence | Impact | Remediation |
|---|---|---|---|
| P1-13 | **FIXED (FIX-17).** `dashboard/src/app/trading/page.tsx:557` calls nonexistent `/api/trade_history/history`; `:587,604` `/api/brokers/{name}/pending` and `/cancel/{ticket}`; `LiveTradeTicket.tsx:58` same dead pending call | Buttons and tables that silently do nothing on the live trading screen | Repoint history to `/api/trade-history`; render pending/cancel as explicitly unimplemented until the API exists |
| P1-14 | `routes/credentials.py:150-156` returns plaintext secrets | Secret disclosure to any authenticated admin session | Return presence/masked metadata only; require a separate reveal endpoint with audit |
| P1-15 | `app.py:289-299` — all API-key-gated routes are ADMIN | Least-privilege violation for read-only dashboards | Introduce reader/operator roles; ADMIN only for mutating/config routes |
| P1-16 | `routes/strategies.py` toggle/params mutate a non-persistent global with no role check | UI state diverges from the persisted strategy config | Persist through the sanctioned writer; require operator role |
| P1-17 | `routes/trading.py:573-610` `/trading/slice-order` returns "pending" but schedules nothing | API claims asynchronous execution that does not exist | Execute or return 501; never report a phantom pending state |

### 4.4 Tests / operations (P1)

| ID | Evidence | Impact | Remediation |
|---|---|---|---|
| P1-18 | **FIXED (FIX-18).** `tests/conftest.py` does not set `QNAI_JWT_SECRET` (comment in `api/app.py:216` claims the suite does) | Test auth is not the production contract; a leaked default secret can mask startup failures | Set a per-session random secret in conftest |
| P1-19 | **FIXED (FIX-18).** `QNA_BROKER_BACKEND=mt5x` in the shell breaks `test_builder_multiterminal.py` | Environment-dependent red suite; hides real regressions | Autouse fixture pins the legacy backend except in `test_mt5x_broker.py` |
| P1-20 | No Windows-native backup of the canonical journal; `docs/runbooks/maintenance.md:76` references `scripts/kill_switch_drill.py` which does not exist | Documented DR practice is fictional; the only trade record has no backup job | Implement a scheduled copy with retention + verify; either write the drill or delete the reference |
| P1-21 | `scripts/qna-watchdog.py`, `qna-heartbeat.sh` POSIX-only | Watchdog cannot run on the deployment host | Port to Python/Task Scheduler; prove restart on killed daemon |
| P1-22 | Disk C: ~98 % full; `.venv` 994 MB, `dashboard/node_modules` 554 MB | A full disk fails journal writes and backups | Reclaim `node_modules` via clean reinstall when needed; never delete `.venv` before recreate |

## 5. P2 — open (selected, by impact)

| Area | Finding | Evidence |
|---|---|---|
| Security | Hardcoded Alpha Vantage key | `scripts/qna-watchdog.py:~110` |
| Security | `.env` tarred into backups unencrypted | backup scripts |
| Security | SQL built by string interpolation | `scripts/measure_oos_evidence.py:490-493`; `verify_truth.py:389,479` |
| Supply chain | Unpinned `>=` dependencies | `pyproject.toml:20-70` |
| Data | Two parallel ingestion stacks (sync `data/data_manager.py`, async `data/manager.py`) | both modules |
| Data | `_cache_invalidate` prefix can never match; `_normalize` dedups nothing | `data_manager.py:271-279,301-318` |
| Data | No `DATA_SCHEMA_VERSION`; `SurvivorshipBiasDetector` unused | data package |
| Plan | §42/§43 stale "gate has not yet run" vs `plan/reports/W18_WAVE_GATE.md` etc.; §39 counts 165/31 vs ledger 173/32 | `plan/UNIFIED_MASTER_PLAN.md` |
| Docs | `README.md:103-105,140-141`, `CHANGELOG.md:1449,2214`, `docs/GAPS.md`, `AUTONOMOUS_FUND_GAP_ASSESSMENT_2026-11-26.md:27` overclaim | listed files |
| Hygiene | Root `C` 0-byte file, empty `qna_maintemp/`, root `unused` holds live tune state, `.git/lost-found/`, duplicate 0-byte journal stubs | root + `data/` |
| Rust | Graphify rebuild blocked by disk (30 749 nodes, 0 edges, root `9ecd84bd`) | not run |

## 6. Documentation reconciliation

- Active plan of record is `plan/UNIFIED_MASTER_PLAN.md`; superseded plans remain under the doubled archive path `docs/archive/archive/consolidated-2026-11-26/`. No competing plan was created.
- `STATUS_INDEX.md` §17 and plan §45 record the MT5X wave and the fixes above.
- Required doc moves (not yet executed; each needs a move log as required by AGENTS §15):
  - `R0_RUST_TOOLCHAIN_BLOCKER.md`, `R0_PORT_DECISION.md` → SUPERSEDED banner.
  - `plan/*.bak*` → `plan/reports/backups/` with a manifest. (Backups now live in both places; the originals remain.)
- `TRUTH.md` remains generated; `scripts/verify_truth.py --check` is the only acceptable drift check.

## 7. Journal and performance provenance

- Canonical DB: `quant_nanggroe/data/qna_trade_journal.db` (110 592 B, 145 rows; net −3.64, PF 0.059). Root `data/qna_trade_journal.db` and `data/journal.db` are 0-byte orphans probed by `verify_truth.py:662-681` as a split-brain tripwire.
- **P1:** 136 of 145 live rows carry `ticket=NULL`; no row has a non-zero `account_login`. They are not duplicates, but they cannot be reconciled to a broker deal. Rows 128→145 carry test contamination; 26 artefacts are in `trades_quarantined`.
- **P1 (fixed this session):** `_journal_close_fill` no longer estimates realized PnL from `(exit-entry)*qty*contract_size`. A close without `broker_realized_pnl` records observed exit price/commission/time and files `outcome=UNRESOLVED, close_reason="awaiting_broker_deal"`; `sync_mt5_deals` remains the only PnL authority (FIX-19). The `broker_realized_pnl` / `broker_deal_ticket` metadata keys are still unwritten at close, so every non-broker close is intentionally unresolved rather than wrong.
- **P1 (fixed this session):** `sync_mt5_deals` refused to overwrite a non-zero stored PnL, so an estimate could never be corrected by broker truth. It now overwrites on a close deal and logs the correction (`journal_sync.py:1144`; `tests/test_journal_row_identity.py` 7 passed).
- **P1 (fixed this session):** the live `trades` table has been migrated off legacy `UNIQUE(ticket)` to `UNIQUE(broker_id, account_login, ticket)` (FIX-21), with a pre-migration backup at `quant_nanggroe/data/backups/qna_trade_journal.20261201-181451.db` and row/id/PnL parity verified.
- Scheduled sync (`candle_scheduler.py:355-356`) keys on the open deal ticket and prices `profit+commission+swap`; no close deal leaves exit/PnL NULL. Missing: a reconciliation report flagging journal rows absent from broker deals and stamping `journal.broker_reconciled`; `assert_reconciled` only compares `state.json` to journal `sum(pnl)`.
- **No performance claim, strategy admission, capital allocation, or evolution action may use this journal.** The evolution cycle now refuses to act on it (`FIX-07`).

## 8. Verification evidence for this session's fixes

```
.venv/Scripts/python.exe -m pytest tests/test_cot_mtm_feed.py tests/test_cot_guard_on_both_entry_points.py -q   # 15 passed
.venv/Scripts/python.exe -m pytest tests/test_aggregate_risk_limits.py tests/test_account_risk_ordering.py \
    tests/test_kill_switch_persistence.py tests/test_kill_switch_account_scope.py -q                            # pass
.venv/Scripts/python.exe -m pytest tests/test_asset_hard_stop_wiring.py -q                                       # 4 passed
.venv/Scripts/python.exe -m pytest tests/test_autonomous_evolution_wiring.py -q                                  # 4 passed
.venv/Scripts/python.exe -m pytest tests/test_exchange_failover_risk_reducing.py -q                              # 1 passed
.venv/Scripts/python.exe -m pytest tests/test_order_send_routing.py tests/test_money_path_gating.py \
    tests/test_live_order_path.py tests/test_close_path_outcome.py tests/test_gate_blindspot.py -q               # pass
```

## 9. Disposition

1. Every P0/P1 in §4 has an owner-visible remediation with a negative control; none is closed by documentation.
2. The P0 evidence-integrity defects in `scripts/` are now FIXED with executed negative controls (§4.1); remaining open items are P1+.
3. Capital remains **NO-GO**. This audit is not an admission decision and does not change any permission ledger or kill-switch state.
