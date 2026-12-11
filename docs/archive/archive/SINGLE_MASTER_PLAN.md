# QNA SINGLE MASTER PLAN — Autonomous Quant Hedge Fund

Consolidated from: AGENTS.md, PLAN_TODO.md, plan/MASTER_PLAN.md, plan/EXECUTION_PLAN.md, plan/opencode/ORCHESTRATION_QNA_AUTONOMOUS.md, plan/reports/*, C:\Users\Hi\.opencode\plan\RISET_QNA_INTEGRATION_PLAN.md, plan/QNA_AUTONOMOUS_HEDGE_FUND_ROADMAP.md. Single source of truth for execution planning. No measurements (cite TRUTH.md for numbers).

---

## 1. Goal

Make QNA a self-improving, self-learning, self-trading, self-evaluating autonomous quant hedge fund. Verified, honest, tidy. No safety gate bypass. Docs (all `*md`) synced. Vault sync included. Capital NO-GO until OOS evidence passes v2 gate, MT5 identity resolved, ledger reconciled, kill switch tested.

## 2. AS-IS architecture (actual wiring)

Default daemon path: `qna.py:546-558` → `CandleScheduler` (`candle_scheduler.py:721-760`) → `AutonomousPipeline.run()` (`autonomous.py:369-399`). Fallback: `PipelineScheduler` → `AutonomousPipeline.run_batch()`. FastAPI independently starts PipelineScheduler when `QNA_SCHEDULER_ENABLED=1` (duplicate-execution risk).

Order path: `api/routes/trading.py:234` `/order` → `engine.execution.base.Order` → `execution/manager.py:207` `execute_order` → `:1149` `_run_guards` → `risk/manager.py:581` `check_trade` → `:1207` `_route_order` → `exchange/mt5_broker.py:637` terminal gate → `:642` `order_send`. Journal: `engine/journal_sync.py:16` `JOURNAL_DB`.

Health: `app.py:489` `/health` → kill-switch file (fail-closed) → `trading_permission(None)` → journal stats → backend status. Returns 503 unless healthy. `/api/system/doctor` actionable twin.

Two agent architectures: `engine/agentic/` (default path, used) vs `agents/` (not demonstrably wired). Self-improvement components (AutoRegistry, StrategyEvolver, SelfFineTuner, TradeLifecycleManager, RegimeStrategyFilter) referenced but call graph unverified. `live_engine.py` separate legacy engine; status unknown.

## 3. TO-BE architecture (target)

Principle: Agents propose → Consensus evaluates → Risk authorizes → Execution executes → Verified outcomes teach. No research agent/LLM/evolver bypasses risk authority. Supervisor separated from trading cycle. One authoritative scheduler with process-level lock.

## 4. Divisions & ownership (two-agent split)

| Division | Owner | Paths |
|---|---|---|
| Research/Brainstorm/Debate | researchbot | papers, strategies, market intel |
| Architecture/Planning | architect | system boundaries, ADRs |
| Backend/Engine | devbot (opencode) | `quant_nanggroe/`, `engine/`, `data/`, `scripts/`, `tests/`, `paper_state/`, repo-root `*.md` |
| Frontend/UI | dashboard agent (omp) | `dashboard/src/**` only |
| Risk/Safety | traderbot + hackerbot | killswitch, risk gates, fail-closed |
| Documentation | doc agent | all `*md` sync |
| QA/Verification | clawbot | tests, evidence, file:line |
| Self-Evolution | autobot | lessons, SOUL, cron |
| Vault Sync | export | Obsidian mirror |

Rules: never edit other side's files; report cross-boundary in `ORCHESTRATION.md` HANDOFF. `git add` explicit paths only — never `git add -A` / `git add .`. Commit green phases only. No force push/rebase across other's work.

## 5. Orca + Hermes orchestration

- Idle agents waste time. Kill stale python/node/hermes before spawning.
- Orchestrate via Orca: threaded messages, blocking ask/reply, task dispatch, DAGs.
- Resolve CLI: `ORCA_CLI_COMMAND` → `orca-dev` (if `ORCA_DEV_REPO_ROOT`) → `orca-ide` (Linux) → `orca`. Never bare `orca` on Linux.
- Each Hermes profile = orchestrator AND worker. Scale 10-20+ based on RAM/CPU/temp/task. Host: 4 cores/8 threads, 16 GB RAM. Check free RAM. Use different models/providers to avoid rate limits.
- Interactive bidirectional; no fire-and-forget. Every change ships with plan + wiring + docs.

## 6. Waves (O0–O6)

| Wave | Gate | Parallel lanes | Exit evidence |
|---|---|---|---|
| O0 | plan_lint + truth/permission read | coordinator only | eligible task list + closed briefs |
| O1 | journal/evidence inventory | audit strategy, wiring, docs (read-only) | measured vs unmeasured list |
| O2 | strategy candidate has real data | 1 walk-forward + 1 independent validation | net-basis reproducible report |
| O3 | permission stays deny-by-default | safety/wiring impl + behavioral tests | reason code, veto path, real acceptance |
| O4 | API contract stable | backend route + dashboard lane with shared contract | 4-state UI with real data or fail-closed |
| O5 | code/data change verified | documentation lane + vault-sync | authority docs aligned, vault mirror done |
| O6 | all evidence gathered | coordinator only | plan_lint, scoped tests, truth regen, diff review, honest verdict |

Constraints: no full pytest (targeted only); no import of `quant_nanggroe.api.app` in tests; empty `PYTHONPATH`; no git commit/push/add `-A`; real evidence only (mark UNVERIFIED); fail-closed gates not bypassed.

Resources: 16 GB RAM, 4 cores/8 threads. Max 2 concurrent workers; 1 heavy job at a time. Never run two pytest sessions concurrently.

## 7. Verification each wave
- `python scripts/quality_gate.py`
- `.venv/Scripts/python.exe scripts/phantom_gate.py`
- `python scripts/verify_truth.py --check`
- targeted pytest (empty `PYTHONPATH`, `TEMP`/`--basetemp` under `D:\repositories\.pytest-tmp`)
- Update all affected `*md`.
- Run vault-sync after each wave.
- Keep wiring/pipeline/UI/strategy/killswitch/docs consistent; no orphaned features.

## 8. Plan authority
Single source: `PLAN_TODO.md`, `plan/qna_plan.json`, `plan/plan_lint.py`. Run `python plan/plan_lint.py` PASS before/after each wave; FAIL blocks. No task `done` without `done_evidence`. Entry point single: `qna.py`; `qna_tray.py` GUI wrapper.

## 9. Skills to load
`orchestration`, `orca-cli`, `orca-computer-use`, `vault-sync`, plus domain skills as needed (`qna-engineering`, `qna-ops`, `qna-security-audit`, `qna-strategy-audit`, `qna-walk-forward-backtest`, `documentation-and-adrs`, `research`, `research-debate`, `office-hours`).

## 10. Conflict register (14 conflicts)
1. Scheduler duplication: 3 schedulers, no process lock.
2. Two agent architectures: `engine/agentic` (default path) vs `agents/` (not wired).
3. Self-improvement call graph unverified (AutoRegistry, StrategyEvolver, SelfFineTuner, TradeLifecycleManager, RegimeStrategyFilter).
4. `live_engine.py` separate legacy engine; status unknown.
5. Execution bypass: raw `order_send` in `orders.py`, `multipair.py`, `main.py`, `cot_position_guard.py`, `pending_orders.py`, `scripts/`.
6. Exit manager advisory-only: wired in agentic loop, not order path.
7. DXY: wired in `hedge_fund/portfolio/main.py` but not agentic path (composite removed; regime classes deleted).
8. 86 superseded docs (71 archived this session).
9. 11 doc-vs-code contradictions.
10. `docs/adr/` missing (referenced but doesn't exist).
11. `pyproject.toml` ruff exemption for removed `tests/test_qna_units.py`.
12. `docs/AUTHORITY.md` cites `.gitignore:99`; actual `.gitignore:132`.
13. `MD_DOCUMENTATION_MANIFEST.md` documents nonexistent `docs/_attic/`.
14. `docs/INDEX.md` counts unverified.

## 11. Orphan decisions
- Wire only if verified caller on live path + test.
- Archive only after confirming no import references (phantom_gate + grep).
- Never delete without dated CORRECTION note.
- Orphan decisions recorded in CONFLICT_REGISTER.md with file:line.

## 12. Orphan resolutions (this session)
- DXY composite `market_context()` → removed (dead code).
- Regime classes (`MacroRegimeDetector`, `RegimeEnsemble`) → deleted (unused).
- `pipeline/` package → absent (G-03 resolved; `get_autonomous_pipeline()` at `autonomous.py:3736`).
- Kill-switch pending cancel → fixed (LEVEL_2/3 now cancels resting orders).
- Phantom imports → fixed (config_source → risk_config; removed non-existent system).
- Evidence freshness → added (MAX_EVIDENCE_AGE_DAYS=90, EVIDENCE_STALE/TIMESTAMP_REQUIRED/MALFORMED).
- Walk-forward per-fold fit() → added (optional, for strategies with fit method).
- Scheduler cross-process lock → added (candle_scheduler + scheduler + app.py lifespan).

## 13. Strategy + UI research findings
**Strategies (~175 families):** 1 admitted live (momentum, PF 1.530, 453 OOS trades, v2 evidence). 4 journal-traded unvalidated (mean_reversion 32, smc 21, momentum_breakout 25, aroon 7). 57 archived. ~22 planned LIVE-CANDIDATE (cointegration, vol models, carry, HRP, meta-labelling) with no dedicated UI.

**UI (42 routes):** Only ~18/41 fully honesty-compliant. Missing: Today screen, Evidence page, Attention queue, Decision log. 23 partially compliant.

**Cross-reference gaps:** Strategy families (cointegration, vol models, carry, HRP, meta-labelling) have no dedicated UI screen. Infra screens (vector, memory, scheduler, channels) have no strategy counterpart (expected).

**Recommendation:** Don't add new strategy families until existing 4 are validated. Don't add UI screens until Today + Evidence + Attention queue are live.

## 14. CEO assessment — autonomous quant hedge fund readiness
**Mature:** Safety rails (fail-closed gates, kill switch, account policy), documentation authority ladder, verification mechanics, Obsidian vault sync.

**NOT mature:** No measurable edge (best OOS PF 0.999/131 vs 1.30/200). Execution bypass. Scheduler duplication. Regime blind to DXY (fixed). Signal contract inconsistent (SMA fallback fixed; real refit unverified). No Today screen.

**Priority order (do not reverse):**
1. Resolve 340 unresolved exits (data-integrity defect).
2. Commit fix set (I2): fresh clone must import cleanly.
3. Scheduler process lock.
4. Execution bypass: all order_send through ExecutionManager.
5. Signal contract: real refit per fold + evidence hash in permission map.
6. Today screen + honesty sweep (dashboard/src, omp-owned).

**Must NOT:** open capital gate before OOS evidence; add strategies before walk-forward harness real; allow SMA fallback (fixed).

**Verdict:** Phase 0-1 mature. Phase 2-6 depend on Phase 1. Critical blockers: 340 unresolved exits + scheduler duplication.

## 15. RISET integration (from C:\Users\Hi\Desktop\RISET, 21 files)
Key actions:
- P0: Wire DXY into regime or delete dead code (composite removed; regime classes deleted).
- P0: Fix execution bypass — all order_send through ExecutionManager.
- P0: Fix signal contract — no SMA fallback (done); real refit per fold (pending).
- P0: Add evidence hash/approval/freshness to trading_permission.json.
- P1: Wire exit_manager.evaluate_exit into order path (currently advisory-only in agentic loop).
- P2: Add Today screen.
- P3: Create docs/adr/; retire 89 superseded docs (71 archived).
- P4: Grabify greenfield (human decision); Obsidian sync scripted.
- P5: Weekly dossiers; strategy admission signed CEO+CRO.

## 16. Architecture reconstruction (external analysis)
Agreed: two agent architectures (reconcile), scheduler duplication (live safety risk), self-improvement call graph unverified.

Target: Agents propose → Consensus evaluates → Risk authorizes → Execution executes → Verified outcomes teach. Supervisor separated from trading cycle. No agent bypasses risk authority.

## 17. Canonical docs update plan
- Consolidate RISET + architecture into CANONICAL.md (file:line, no measurements).
- Create docs/adr/ + move decisions from root ADR.md.
- Add Mermaid diagrams (AS-IS, TO-BE, wiring map).
- Retire remaining 15 superseded docs (71 archived).
- Fix 11 contradictions (strike + dated CORRECTION).
- Regenerate TRUTH.md after any code change.

## 18. Human-gated blockers
- MT5 account identity (resolved to demo 113901763; real capital NO-GO).
- Capital go/no-go (OOS evidence + kill-switch drill + reconciled journal).
- Grabify API surface/licensing.
- Risk limit changes / strategy admission sign-off.
- Kill-switch deactivation.

## 19. Success criteria
- DXY wired or dead code removed ✅ (composite removed; regime classes deleted).
- No raw MT5 order_send outside ExecutionManager (pending).
- Walk-forward uses real refit per fold (pending).
- Evidence hash/approval in permission map (pending).
- Today screen live; all tiles pass honesty contract (pending).
- All gates green ✅ (quality 1214/0, phantom 0 new, truth up-to-date, targeted pytest 523 pass).
- plan_lint PASS ✅.
- Kill-switch drill executed (pending, human-gated).
- Capital gate: NO-GO until evidence clears.

## 20. Execution order (do not reverse)
1. I2 commit fix set → fresh clone import cleanly.
2. Scheduler process lock.
3. Execution bypass → all order_send through ExecutionManager.
4. Signal contract → real refit per fold + evidence hash.
5. Today screen + honesty sweep (omp).
6. Kill-switch drill (test env).
7. Weekly dossiers → strategy admission (human-gated).

Must NOT: open capital gate before OOS evidence; add strategies before walk-forward harness real; wire DXY without consumer; allow SMA fallback (fixed).

Status: Phase 0-1 mature. Phase 2-6 depend on Phase 1. Critical blockers: 340 unresolved exits + scheduler duplication. All gates green. Ready for execution.

## 23. Execution wave (2026-11-14)
1. Walk-forward per-fold fit() added (rolling + CPCV). Stateless unaffected.
2. Evidence freshness check added (MAX_EVIDENCE_AGE_DAYS=90, EVIDENCE_STALE/TIMESTAMP_REQUIRED/MALFORMED).
3. Scheduler cross-process lock added (candle_scheduler + scheduler + app.py lifespan).
4. Dead DXY composite removed (market_context.py). Regime classes deleted (macro_regime.py, ensemble.py).
5. Phantom imports fixed (config_source → risk_config; removed non-existent system).
6. Backtest SMA silent fallback → fail-loud (re-raise).
7. Kill-switch pending cancel fixed (LEVEL_2/3 cancels resting orders).
8. 71 superseded .md archived (docs/archive/ + INDEX.md).
9. GAPS.md updated (G-90–G-95).
10. All gates green: quality 1213/0, phantom 0 new, truth up-to-date, targeted pytest 523 pass.

## 20. Native GUI UI plan
QNA will get a native desktop GUI (PyQt6/PySide6) as a first-class operator surface. Same honesty contract, same API backend (FastAPI :8000). 6 phases: shell → Today → Portfolio+Risk → Activity+Operations → Intelligence → polish/packaging. Planning phase only. See `plan/NATIVE_GUI_PLAN.md`.

## 21. Multi-broker multi-account plan
QNA auto-detects brokers/accounts (not just MT5), supports UI toggle, can trade all accounts simultaneously, autonomously evaluates/manages multiple accounts. Auto-detect via `discover_accounts()`, broker abstraction (MT5/Alpaca/IBKR/OANDA), per-account risk limits, global kill switch. FundedElite 214157 hard-denied. Planning phase only. See `plan/MULTI_BROKER_MULTI_ACCOUNT_PLAN.md`.

## 22. Execution order (do not reverse)
1. I2 commit fix set → fresh clone import cleanly.
2. Scheduler process lock.
3. Execution bypass → all order_send through ExecutionManager.
4. Signal contract → real refit per fold + evidence hash.
5. Today screen + honesty sweep (omp).
6. Kill-switch drill (test env).
7. Weekly dossiers → strategy admission (human-gated).
8. Native GUI shell + Today screen (after API contract stable).
9. Multi-broker auto-detect + UI toggle (after single-account path proven).

Must NOT: open capital gate before OOS evidence; add strategies before walk-forward harness real; wire DXY without consumer; allow SMA fallback (fixed); auto-enable newly discovered accounts.