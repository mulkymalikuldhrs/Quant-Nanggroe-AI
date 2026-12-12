# Orchestration Plan: QNA Autonomous Quant Hedge Fund

## Goal
Make QNA a self-improving, self-learning, self-trading, self-evaluating
autonomous quant hedge fund. Verified, honest, tidy. No safety gate bypass.
Docs (all `*md`) synced. Vault sync included.

## Divisions (roles)
1. Research/Brainstorm/Debate — researchbot (papers, strategies, market intel)
2. Architecture/Planning — architect (system boundaries, ADRs)
3. Backend/Engine — devbot (opencode) (wiring, pipeline, strategies, killswitch, risk gates)
4. Frontend/UI — dashboard agent (Next.js, 4-state contract) (`dashboard/src/**` only)
5. Risk/Safety — traderbot + hackerbot (killswitch, risk gates, fail-closed)
6. Documentation — doc agent (all `*md` sync)
7. QA/Verification — clawbot (tests, evidence, file:line)
8. Self-Evolution — autobot (lessons, SOUL, cron)
9. Vault Sync — export (Obsidian mirror)

## Ownership (two-agent split, see `ORCHESTRATION.md`)
- Python backend (opencode): `quant_nanggroe/`, `engine/`, `data/`, `scripts/`,
  `tests/`, `paper_state/`, repo-root `*.md`.
- Dashboard UI (omp): `dashboard/src/**` only.
- Never edit the other side's files; report cross-boundary needs in
  `ORCHESTRATION.md` HANDOFF. `git add` explicit paths only — never
  `git add -A` / `git add .`. Commit green phases only. No force push /
  rebase across the other's work.

## Orca + Hermes
- Idle agents waste time. Kill stale python/node/hermes processes before
  spawning new ones.
- Orchestrate via Orca: threaded messages, blocking ask/reply, task dispatch,
  DAGs. Agents talk through Orca, not subagent tools.
- Resolve CLI once per session: `ORCA_CLI_COMMAND` -> `orca-dev` (if
  `ORCA_DEV_REPO_ROOT`) -> `orca-ide` (Linux) -> `orca`. Never bare `orca`
  on Linux. Load guide: `ORCA skills get orchestration`.
- Each Hermes profile is orchestrator AND worker: load all skills, share plan
  like quant/hedge-fund/engineer/dev team. Delegate multi-role to sub-agents
  by task role + plan.
- Scale 10-20+ Hermes instances based on RAM/CPU/temp/task. Host: 4 cores/8
  threads, 16 GB RAM. Check free RAM before scaling; prefer Hermes or
  OpenCode by task priority. Use different models/providers per instance to
  avoid rate limits.
- Interactive: agents communicate bidirectionally; no fire-and-forget.
- Every change ships with plan + wiring + docs. No orphaned features.

## Waves
- Wave 0: Audit current state -> report file:line evidence, no code changes.
- Wave 1: Research + architecture plan (parallel workers).
- Wave 2: Backend wiring + risk hardening + strategy admission (parallel).
- Wave 3: Frontend wiring + docs sync (parallel).
- Wave 4: QA verification + vault sync.
- Wave 5: Self-evolution hooks + cron.

## Constraints (from AGENTS.md)
- No full pytest; targeted tests only.
- No import of `quant_nanggroe.api.app` in tests.
- Empty `PYTHONPATH`.
- No git commit/push/add `-A`.
- Real evidence only; mark unproven as UNVERIFIED.
- Fail-closed safety gates must not be bypassed.

## Resources
- 16 GB RAM, 4 cores/8 threads. Maximize parallel workers but cap to avoid OOM.
- Use different models/providers per instance to avoid rate limits.

## Verification each wave
- `python scripts/quality_gate.py`
- `python scripts/phantom_gate.py`
- `python scripts/verify_truth.py --check`
- targeted pytest (empty `PYTHONPATH`, `TEMP`/`--basetemp` under
  `D:\repositories\.pytest-tmp`)
- Update all affected `*md`.
- Run vault-sync after each wave.
- Keep wiring/pipeline/UI/strategy/killswitch/docs consistent; no orphaned
  features.

## Plan authority
- Single source: `PLAN_TODO.md`, `plan/qna_plan.json`, `plan/plan_lint.py`.
- Run `python plan/plan_lint.py` PASS before/after each wave; FAIL blocks.
- No task `done` without `done_evidence`.
- Entry point single: `qna.py`; `qna_tray.py` GUI wrapper.

## Skills to load
`orchestration`, `orca-cli`, `orca-computer-use`, `vault-sync`, plus domain
skills as needed (`qna-engineering`, `qna-ops`, `qna-security-audit`,
`qna-strategy-audit`, `qna-walk-forward-backtest`, `documentation-and-adrs`,
`research`, `research-debate`, `office-hours`).

## Write scope (this orchestration)
- `plan/opencode/ORCHESTRATION_QNA_AUTONOMOUS.md` (this file)
- `plan/opencode/reports/ORCH-WAVE0.md` (worker output)
- vault-sync after each wave.

## RISET integration (synthesized 2026-11-12 from C:\Users\Hi\Desktop\RISET)

Key actions added to waves:
- P0: Wire DXY into MacroRegimeDetector.predict() (market_context.py:344 orphan) or delete dead code.
- P0: Fix execution bypass — all order_send through ExecutionManager (hedge_fund/execution/orders.py, multipair.py).
- P0: Fix signal contract — no SMA fallback on malformed signal; walk-forward must call fit() per fold.
- P0: Add evidence hash/approval/freshness to trading_permission.json.
- P1: Wire exit_manager.evaluate_exit into order path (currently only agentic loop).
- P2: Add Today screen (gate verdict, exposure, P&L, exceptions, next action) — compose from existing routes.
- P3: Create docs/adr/; retire 89 superseded docs (3 moved this session).
- P4: Grabify greenfield adapter (human decision on API surface/licensing); Obsidian sync scripted.
- P5: Weekly dossiers; strategy admission signed by CEO+CRO.
- Kill-switch gap fixed: LEVEL_2/LEVEL_3 now cancels resting orders (2026-11-12).

Full plan: C:\Users\Hi\.opencode\plan\RISET_QNA_INTEGRATION_PLAN.md

## CEO assessment (2026-11-13)
Phase 0-1 mature. Critical blockers: 340 unresolved exits, scheduler duplication, execution bypass. Must NOT open capital gate before OOS evidence. See PLAN_TODO.md §H11.

## Architecture reconstruction (external analysis, 2026-11-12)

Agreed points:
1. Two agent architectures: `engine/agentic/AutonomousPipeline` is the only one on the default daemon path (`qna.py:546-558` → `candle_scheduler.py:721-760`). `agents/graph.py` is not demonstrably wired into that path. Reconcile, not merge blindly.
2. Scheduler duplication is a live safety risk: CandleScheduler (default) + PipelineScheduler (fallback) + FastAPI scheduler flag = three possible owners. Need exactly one authoritative scheduler with process-level lock.
3. Self-improvement components exist but call graph unverified: AutoRegistry, StrategyEvolver, SelfFineTuner, TradeLifecycleManager, RegimeStrategyFilter. Existence ≠ coherence.

Proposed target architecture (principle): Agents propose → Consensus evaluates → Risk authorizes → Execution executes → Verified outcomes teach. No research agent/LLM/evolver bypasses risk authority. Supervisor separated from trading cycle.

Next audit (P0): complete autonomous agent wiring audit — trace every agent from `@AgentRegistry.register` → invocation → consensus (`VoteChamber`) → `RiskManager.check_trade` → `ExecutionManager.execute_order` → broker. Produce conflict register with file:line evidence. Read-only, no commits to master, no Rust rewrite, no destructive cleanup until reconstruction complete.

## Full plan summary (CEO assessment 2026-11-13)

## Execution wave (2026-11-14)
1. Walk-forward per-fold fit() added (rolling + CPCV). Stateless unaffected.
2. Evidence freshness check added (MAX_EVIDENCE_AGE_DAYS=90).
3. Scheduler cross-process lock added.
4. Dead DXY composite removed. Regime classes deleted.
5. Phantom imports fixed.
6. Backtest SMA fallback → fail-loud.
7. Kill-switch pending cancel fixed.
8. 71 superseded .md archived.
9. GAPS.md updated (G-90–G-95).
10. All gates green.
Wiring: one authoritative scheduler with process lock; all order_send through ExecutionManager; exit_manager advisory-only (documented). Kill-switch gap fixed; phantom imports fixed; DXY composite removed; regime classes deleted.

UI: 5 primary screens + Today screen; honesty sweep; 4-state contract. (omp-owned)

Strategy: weekly dossiers; clear OOS PF≥1.30 net over ≥200 trades + walk-forward split review; admission signed CEO+CRO.

Docs: retire 86 superseded docs (71 archived); create docs/adr/; fix 11 contradictions; consolidate RISET+architecture into CANONICAL.md.

Tidy/archive: 71 .md moved to docs/archive/ with INDEX.md; .gitignore whitelist added.

Orphan handling: DXY composite removed; regime classes deleted; pipeline/ absent (G-03 resolved); live_engine.py status unknown (audit pending); reconcile two agent architectures; trace self-improvement call graph.

Verification: each wave: plan_lint PASS, scoped tests, truth regen, diff review. Kill-switch drill in test env. Broker reconciliation daily.

Vault sync: scripts/sync_obsidian_vault.py (one-directional, schema, idempotent) + test (3/3 pass). Sync after every wave.

Plan documents: PLAN_TODO.md, plan/qna_plan.json, plan/plan_lint.py (single source). All plan docs in plan/ and plan/reports/.

Autonomous criteria: self-improving (AutoRegistry+StrategyEvolver+SelfFineTuner, call graph unverified), self-learning (TradeLifecycleManager, unverified), self-trading (ExecutionManager→broker, needs single scheduler+no bypass), self-evaluating (OOS gate+walk-forward+kill-switch drill, needs human sign-off).

Execution order (do not reverse): I2 commit fix set → scheduler process lock → execution bypass → signal contract → Today screen + honesty sweep → kill-switch drill → weekly dossiers → strategy admission (human-gated).

Must NOT: open capital gate before OOS evidence; add strategies before walk-forward harness real; wire DXY without consumer; allow SMA fallback (fixed).

Status: Phase 0-1 mature. Phase 2-6 depend on Phase 1. Critical blockers: 340 unresolved exits + scheduler duplication.