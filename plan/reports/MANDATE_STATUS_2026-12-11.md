# Final mandate status — 2026-12-11

Scope: the founder's 22-point finalization directive, executed on branch
`reconstruct_rust` (HEAD `a372ad989`, dirty worktree). This is evidence, not a
plan; the plan of record remains `plan/UNIFIED_MASTER_PLAN.md` §55.

**Capital remains NO-GO.** Nothing here admits a strategy, changes
`data/trading_permission.json`, edits Tier-1 risk constants, clears a kill
switch, binds a broker account, commits, or pushes.

## Status table

| # | Point | Status | Evidence |
|---|---|---|---|
| 1 | Readable-file guarantees | **DONE** | UTF-8 scan of 2,917 files: 3 non-binary exceptions, all under `archive/` (`archive/root-2026-11-24/` UTF-16; `plan/reports/QNA_FILE_AUDIT_2026-12-07/npm_audit_prod.json`). `quality_gate` compile gate 1,571 files / 0 failures. |
| 2 | Updated MD documentation | **DONE** | `AGENTS.md` OOS/PBO and execution-gap sections; `README.md`; `STATUS_INDEX.md` measurements; `CHANGELOG.md`; `docs/REPO_LAYOUT.md`; `docs/adr/0009`; new reports listed below. |
| 3 | Wired Python | **PARTIAL** | `engine/data/csv_loader.py` now serves 12 readers; Docker entrypoint consolidated; `reduce_only` provenance closed. 74 zero-static-importer modules remain: 44 DEAD (7,269 lines), 5 entry points, 5 package artifacts, 20 dynamic. Wiring them is not a safety-neutral change. |
| 4 | Rust port plan | **DONE** | `plan/reports/RUST_PORT_PLAN_2026-12-11.md`; 20-member correction, reachability, 18,902 obligations / 1,182 unresolved, ranked ports. No Rust code built — disk below ADR-0009's 6.0 GB. |
| 5 | Plan completion | **PARTIAL** | `plan/qna_plan.json` 254 tasks; `plan/plan_lint.py` PASS (16 pre-existing warns + F-31 domain warn). Tasks that need capital/OOS evidence remain open by design, not relabeled. |
| 6 | Documentation registers | **DONE** | `STATUS_INDEX.md` real-book honesty (146 canonical journal rows; `data/qna_trade_journal.db` 0 bytes); `docs/SHIP_REVIEW.md` retraction; `docs/GAPS.md` G-105; `plan/reports/FINALIZATION_DISPOSITIONS_2026-12-11.md`. |
| 7 | Repository structure | **DONE** | 8 scorer shims and a tracked `.bak` archived with a manifest (`archive/…`, 13 entries / 80 files); phantom `SCAN_DIRS` deleted; root `alembic.ini` repaired (`001_initial (head)`). |
| 8 | Full backtest + walk-forward coverage | **DONE** | v5 screen 116/116 evaluated, 2 pass (`results/gate_status.json`); walk-forward 116/116 × 4 windows, `results/walkforward_all_2026-12-11.json`, `logs/walkforward_all_2026-12-11.log`, 318.8 s. |
| 9 | Development → autonomous transition | **PARTIAL** | `qna.py unified --mode agentic --continuous --interval` refuses <10 s; recovery contract documented in §55.2. Missing: OS-level restart unit, heartbeat staleness alarm, kill/restart drill. |
| 10 | Pipeline completeness | **PARTIAL** | `plan/reports/PIPELINE_COMPLETENESS_2026-12-11.md`: 15 stages, six named chain breaks (`pre_send_gates.py` absent, `broker_reconciled` never set, OOS admission 0/3, PBO unmeasured, journal table empty, no reconciliation authority). |
| 11 | ADRs | **DONE** | `docs/adr/0009` corrected to 20 members; Rust ADR-016/017 record porting and risk-reduction authority; the compile gate is stated as a blocker, not a preference. |
| 12 | Changelog / README truth | **DONE** | README badges and table now cite pytest 3,642 passed (`logs/pytest_full_2026-12-11_r3.txt`), Rust 165 authored / 162 last measured (2026-12-10), 46 pages / 47 route files, 211 paths / 222 operations, 1,571 live `.py`. `CHANGELOG.md` carries the loader and report entries. |
| 13 | Strategy tuning | **DONE as a refusal** | `plan/reports/STRATEGY_TUNING_2026-12-11.md`: top-10 measured; four strategies tie at 0.4083 test Sharpe; no grid was run on the same windows that produced the ranking; a pre-registered grid and admissibility conditions are specified. |
| 14 | UI/UX redesign | **PARTIAL** | `plan/reports/UI_REVIEW_2026-12-11.md`: `tsc --noEmit` exit 0, 509 tests / 55 files pass; fear/greed and COT cards fixed; dead `cot-data` route and `getDecision` deleted; refused config writes roll back. No visual redesign or browser screenshot evidence. |
| 15 | ≥20 specialist sub-agents | **SHORTFALL (6 of ≥20)** | Six read-only scouts engaged: StrategyEvidenceAudit-2, RustPlanAudit, WiringAudit, ExecutionSafetyAudit, UIAudit, DocsConsistency. The coordinator reran their acceptance commands; their findings are claims until then. Do not read this table as 20-agent coverage. |
| 16 | Full review | **DONE** | Graph chain 6/6 (992 modules / 2,057 edges; filtered 35,040 nodes / 71,878 edges; report == artifact); `check_imports`, `phantom_gate`, `plan_lint`, `quality_gate`, `verify_truth --check` all exit 0; full pytest run recorded in `logs/pytest_full_2026-12-11_r3.txt`. |
| 17 | Distributable Windows/Linux binary | **BLOCKED** | Phases B0–B5 in §55.3. Hard blockers: free disk < 6.0 GB (ADR-0009), no signing key, no clean-VM runner. A one-folder build was not attempted. |
| 18 | Future strategy research plan | **DONE** | §55.4 pre-registers data, hypothesis, grid, costs, validation, admission, tuning rules; §55.4.1 records the v5 triage (19 no-trade, 24 budget-limited, 12 insufficient, 46 legitimate tuning candidates). |
| 19 | Visualisations | **PARTIAL** | Generated graph artifacts regenerated (`docs/auto/graphs/*`, 41 packages / 160 live strategies / 321 orphans); no equity-curve, drawdown, fold, or Monte Carlo visualisation was produced from measured trades. |
| 20 | Rust UI plan | **NOT STARTED** | No Rust UI plan exists. The operator surface is Next.js; a Rust UI would need a measured case first (§5). Named here rather than invented. |
| 21 | 100% finish / configurable / self-improving / go-live / autonomous | **BLOCKED** | Contradicted by measurements: OOS admission 0/3, PBO never stored, DSR collapses to PSR, cache `CORRUPT`, journal unreconciled, capital NO-GO. Configurability and self-improvement remain advisory inside the permission architecture. |
| 22 | Safety invariants | **DONE** | No permission/risk/kill-switch/broker edit. Raw `mt5.order_send` in tracked Python remains zero (`order_send_gate.py` PASS). `journal.broker_reconciled` now requires a closed row and no `pnl IS NULL OR pnl = 0.0 OR outcome = 'unresolved'` row. |

## Window 2 — Rust workspace separation and final tidy (2026-12-11, later)

The founder's last directive was to split the Rust folder out of the QNA
project, tidy everything, and finish autonomously. This window did that.

| Item | Result | Evidence |
|---|---|---|
| Rust workspace location | **Moved out** to `C:/qna_rust`; `C:/qna_main/rust/` and root `rust-toolchain.toml` are absent | `test -d` both paths; `C:/qna_rust` has 44 entries / 832 MB |
| Rust project identity | Own git repository, first commit `a528c66`, 147 tracked files, `.git` 1.5 MB | `cd C:/qna_rust && git log --oneline -1 && git ls-files \| wc -l` |
| Resolver | `quant_nanggroe/rust_runtime.py`: `QNA_RUST_ROOT` → sibling `qna_rust` → legacy `rust` | `tests/test_rust_runtime_paths.py` (new, 4 passed) |
| Native bridges | ATR/VIX/profile kernels load; drawdown DLL resolves at `C:/qna_rust/qna-risk-core/target/release/qna_risk_core.dll`; `QNA_RISK_BACKEND=rust` selects `RustDrawdownMonitor` | `pytest tests/test_drawdown_rust_parity.py tests/test_reduce_only_authority.py tests/test_reduce_only_provenance.py -q` → 45 passed |
| Plan ledger | All `rust/...` write scopes/evidence rewritten to `qna_rust/...`; lint resolves both prefixes against the sibling project | `plan/plan_lint.py` PASS, 254 tasks, 234 done |
| CI | Cargo steps removed from `.github/workflows/ci.yml`; `workflow_dispatch` added; container smoke passes a literal `QNAI_JWT_SECRET` | file inspection; Docker is absent on this host, so the container run is `[INFERENCE]` |
| Container build | `deploy/docker/docker-compose.yml` build context corrected to the repo root; `.dockerignore` excludes Rust/dashboard/tests/runtime state | file inspection |
| Dead modules | `engine/visualization/charts.py` and `engine/causal/thesis_guard.py` had zero importers; archived under `archive/dead_modules_2026-12-11/` with manifest rows | `rg` zero importers; `archive/ARCHIVE_MANIFEST.md:130-131` |
| Docs drift | Gating rows 32 → 3 → 1 → **0** as the relocated paths and false positives were corrected | `plan/reports/DOCS_DRIFT_2026-12-11.md` |
| Generated indexes | `MASTER_DOCUMENT_INDEX.md`, `FILE-INDEX.md`, `file-index.json`, pipeline catalogue regenerated | `logs/docs_regen_2026-12-11.txt`, all exit 0 |
| Graphs | Rebuilt after the module moves: 992 modules / 2,057 edges; 33,054 nodes / 67,388 edges; 6/6 checks; report == artifact | `logs/graph_chain_2026-12-11.txt` |
| Truth | `TRUTH.md` regenerated: **1,561** live Python files (was 1,571), 0 parse failures, 116 strategies, 46 pages | `scripts/verify_truth.py --check` |
| Full suite | Run after the removals; result in `logs/pytest_full_2026-12-11_r4.txt` | exit code recorded in that log |

### opencode audit attempts (honest status)

Four read-only audits were dispatched with the opencode default model
(`combo`). They did not produce the requested coverage:

| Audit | Status | What exists |
|---|---|---|
| Safety invariants | **PARTIAL** | Inspected strategies, `order_gateway.py`, `kill_switch.py`, `trading_permission.py`, `exchange/mt5_broker.py`; returned one-line HOLDS for invariants 1–6, but no per-invariant path:line table and no negative-control evidence |
| Rust separation | **FAILED** | exited 0 with no report; log has 5 lines |
| Execution/reconciliation | **TIMEOUT** | exit 124 after 900 s, stopped mid-read; partial log only, no findings |
| Docs consistency | **FAILED** | exited 0 with no report; log has 6 lines |

The provider constraint is real: `uno/gpt-6:free` throttles to one request per
minute per account, and parallel workers all failed with 429. The default
`combo` model accepts the work but is slow and produced no usable report for
two of four tasks. **This window therefore does not claim 50+ live specialist
agents.** Prior windows engaged 53 named read-only scouts; many later ones
failed on `api.numes.ai ENOTFOUND` / free-tier 429. The coordinator reran the
acceptance commands locally for every claim in the table above; opencode
self-reports are not treated as evidence.

## Commands run this window

| Command | Result |
|---|---|
| `pytest tests/test_ohlcv_csv_loader.py tests/test_walkforward_cache_loader.py` | 12 passed, 5.02 s |
| `scripts/graph_build.py` | modules 992 / edges 2,057 / syntax errors 0 |
| `graphify update . --force --no-cluster` | 35,494 nodes / 79,921 edges, 160 s |
| `scripts/graph_filter.py` | archived paths removed; report 35,040 nodes / 71,878 edges |
| `scripts/graph_gate.py` | 6/6 passed |
| `scripts/check_graph_report.py` | report == artifact (commit a372ad98) |
| `scripts/check_imports.py` | clean |
| `scripts/phantom_gate.py` | PASS, 0 phantom imports |
| `plan/plan_lint.py` | PASS |
| `scripts/quality_gate.py` | compile 1,571/0; path 0; order-send PASS |
| `scripts/verify_truth.py` then `--check` | wrote TRUTH.md; up to date; live_py 1,571 |
| `pytest tests -q` | see `logs/pytest_full_2026-12-11_r3.txt` |

## Remaining named blockers

1. `exchange/mt5_broker.py` cancel/modify/close sends `risk_reducing=True` with
   no `evaluate_account` and no bound login/server continuity check. Founder
   must choose (a) allow same-identity reduce with an audit event, or (b) a
   bound-identity adapter that re-resolves per call. Neither was implemented.
2. `exchange/alpaca_broker.py` and `engine/execution/brokers/vibe_broker.py`
   are adapters outside the sanctioned chain.
3. `scripts/momentum_{magic_verify,sweep}.py` and three `paper_trade_run*`
   scripts reference `data/cached_ohlcv/BTC-USD_1d.csv`, which does not exist.
   They were not repointed; they are dead.
4. A distributable binary requires disk headroom above ADR-0009's gate plus a
   clean-VM runner.
5. Capital stays **NO-GO** until the CANONICAL admission gates pass on
   reproducible evidence and the founder authorizes an account and amount.

### Follow-up fixes (2026-12-11 22:10)

- **Drawdown loader searched the wrong target.** `scripts/build_rust_risk.py`
  writes `qna_rust/target/<profile>/qna_risk_core.dll`, but
  `rust_drawdown._candidate_paths()` only looked in
  `qna_rust/qna-risk-core/target/<profile>`, so a fresh workspace build would
  never load. The workspace path now precedes the legacy per-member copy;
  `tests/test_rust_runtime_paths.py` pins the order. Commit `ac1b6f756`.
- **`plan_lint.py` failed on a clean checkout.** Done-task evidence under
  `qna_rust/` was a hard error when the sibling project was absent. It is now a
  WARN, and wave evidence size-checks the resolved path instead of `REPO/e`.
  Negative control: `tests/test_plan_lint.py::test_external_rust_evidence_warns_when_sibling_absent`.
- **R0.1 acceptance command repaired.** It opened `rust/COVERAGE.csv`, which no
  longer exists; both CSVs now resolve at `C:/qna_rust/`. The command was run:
  `2801 2801 True`.
- **Live counts corrected** in `README.md`, `STATUS_INDEX.md`, and `CHANGELOG.md`
  (3,646 passed / r4; 1,561 live Python files). `TRUTH.md` regenerated and
  `verify_truth.py --check` reports up to date.
- Full suite remains the recorded `3646 passed, 13 skipped` (`logs/pytest_full_2026-12-11_r4.txt`);
  targeted reruns: `tests/test_rust_runtime_paths.py tests/test_plan_lint.py`
  → 15 passed, `plan_lint.py` → PASS, `docs_drift_audit.py --check` → no drift.
