ARCHIVED 2026-11-24 — superseded by plan/UNIFIED_MASTER_PLAN.md

# QNA FULL AUDIT + IMPLEMENTATION PLAN — UPDATED

**Date:** 2026-11-10  
**Repo:** D:\repositories\Quant-Nanggroe-AI-worktree  
**Authority:** TRUTH.md > CANONICAL.md > AGENTS.md > STATUS_INDEX.md  
**Rule:** No claim without file:line; no measurement except from scripts/verify_truth.py.

---

## SESSION HISTORY

### Session 1 (2026-11-06)
- Full QNA audit completed (code health, architecture, safety path, strategies, journal, dashboard, docs drift)
- E: drive repo audit (8 key repos + 14 additional)
- Feature extraction plans (UI + system/strategy/core)
- Implementation plan (P0-P3)
- P0 Fix #1: strategy_name propagation in trading.py adapter
- Vault sync + plan doc created

### Session 2 (2026-11-10) — RESUME
- Re-assessed current state (5 new commits since last session)
- Plan lint: PASS (91 tasks, 73 done, 18 remaining, 0 errors, 17 warnings)
- Orca orchestration attempted: worker-start with opencode FAILED (Antigravity unsupported), worker-start with claude FAILED (PreToolUse hooks blocking)
- Direct execution verified: 15 trading permission tests pass in 67.6s
- Full test suite (1,955 tests) takes >120s — needs background execution
- Temp files cleaned (13 removed)

---

## PHASE 1 — QNA FULL AUDIT (COMPLETED)

### 1.1 Git Status (2026-11-10)
- Modified: 263 files
- Deleted: 39 files
- Untracked: 10 files
- Recent commits: 5 (truth regen, strategy name fix, mt5 filling mode, plan system, truth baseline)

### 1.2 Code Health
- **ruff check quant_nanggroe/:** ALL CHECKS PASSED (0 errors)
- **ruff check . (full repo):** 66 findings — all in temp/scratch files (cleaned)
- **pytest (direct):** 15 trading permission tests PASS in 67.6s; full suite (1,955 tests) pending
- **mypy:** not installed locally

### 1.3 Architecture
- Entry: qna.py:1589 main(), :200 uvicorn run
- API: quant_nanggroe/api/app.py:191 create_app(), :690 app
- Services: quant_nanggroe/services.py
- Agents: quant_nanggroe/agents/
- Engine: quant_nanggroe/engine/
- Brokers: quant_nanggroe/exchange/
- Upward imports: engine/risk/manager.py:665 and engine/agentic/committee/vote_chamber.py:45 import api/routes/risk_config.get_effective_config

### 1.4 Safety Path (5 gaps, 1 fixed)
1. ✅ FIXED: Terminal gate strategy propagation (trading.py adapter now forwards strategy_name)
2. ⏳ PENDING: Direct-broker bypass (broker.place_order skips RiskManager + kill-switch)
3. ⏳ PENDING: reduce_only not forwarded to terminal gate
4. ⏳ PENDING: risk_reducing trust boundary (caller-asserted)
5. ⏳ PENDING: No weekly veto at permission layer

### 1.5 Strategies & Journal
- @StrategyRegistry.register: 187 total (105 top-level, 57 archive, 25 scattered)
- Strategy files: 100 live + 57 archived
- trading_permission.json: admits 2 (momentum, momentum_breakout_strategy), OOS PF 1.53
- Canonical journal: quant_nanggroe/data/qna_trade_journal.db (904 trades, 15 strategies)
- Root data/qna_trade_journal.db: 0-byte stale stub

### 1.6 Dashboard & API
- Dashboard: Next.js 16, React 19, 43 pages, 46 tests, Vitest
- API routes: 38 modules
- Health: app.py:471, fail-closed (503 unless healthy)

### 1.7 Documentation Drift
- TRUTH.md vs code: decorator count (107 claimed vs 187 actual), strategy count (102 claimed vs 100 actual)
- AGENTS.md vs trading_permission.json: "1 admitted" vs "2 admitted"
- Multiple contradictions across docs

---

## PHASE 2 — E: DRIVE REPO AUDIT (COMPLETED)

### 2.1 Audited Repos (8 key + 14 additional)
| Repo | .git | Key Features | Value to QNA |
|------|------|-------------|-------------|
| QuantDinger | Yes | Agent Gateway + MCP, Strategy API V2, Celery, Prometheus/Grafana | Observability, MCP server |
| tradingagents | Yes | LangGraph multi-agent, simulated exchange, checkpoint resume | Agent orchestration, decision log |
| OpenAlice | Yes | Trading-as-Git, file-based state, memory graph | Approval workflow, knowledge graph |
| RD-Agent | Yes | Autonomous R&D loop, factor-model co-optimization | Strategy discovery, research copilot |
| Vibe-Trading | Yes | 18 brokers, shadow account, evidence-gate, 462-alpha zoo | Multi-broker, shadow trading, alpha library |
| OpenStock | Yes | Next.js + TradingView + Finnhub market data | Chart integration, market data UI |
| astra-quant-agent | Yes | Multi-LLM committee, microstructure factors, OCO brackets | Consensus arbitration, microstructure |
| spaceman-prediction-ai | No | Monte Carlo, Kelly sizing, crash verifier | Risk simulation, position sizing |

### 2.2 Feature Extraction Candidates
**HIGH (14):** Multi-LLM committee, evidence-gate, Trading-as-Git, shadow account, multi-channel notifications, microstructure factors, strategy discovery, checkpoint resume, persistent decision log, Prometheus/Grafana, MCP server, multi-broker, options lab, self-evolution hub
**MEDIUM (10):** LangGraph orchestration, quantlib, alpha zoo, Monte Carlo, Kelly, Prisma dashboard, Vue admin, Electron, FRED/Polymarket, simulated exchange
**LOW (3):** Provably-fair, crash game, market data platform

---

## PHASE 3 — UI FEATURE EXTRACTION PLAN (COMPLETED)

### 3.1 Current Dashboard
- Next.js 16 + React 19 + Tailwind CSS 4, 43 pages, 46 tests
- Components: control/, intel/, shared/, trading/, charts/
- State: Zustand, API client: lib/api-client.ts
- 4-state contract: MISSING/OK/FAIL/STALE

### 3.2 UI Features to Extract
1. TradingView chart integration (OpenStock)
2. Multi-LLM committee visualization (astra-quant-agent)
3. Microstructure factor dashboard (astra-quant-agent)
4. Shadow account comparison (Vibe-Trading)
5. Strategy discovery UI (Vibe-Trading)
6. Options lab (Vibe-Trading)
7. Trading-as-Git UI (OpenAlice)
8. Memory graph visualization (OpenAlice)
9. Observability dashboard (QuantDinger)
10. Multi-channel notification settings (Vibe-Trading)

---

## PHASE 4 — SYSTEM/STRATEGY/CORE FEATURE EXTRACTION (COMPLETED)

### 4.1 System Features
- Multi-LLM committee with consensus arbitration
- Evidence-grounding gate
- Microstructure factors (CVD, OBI, funding, OI, IV skew, VWAP)
- Shadow account / paper trading mode
- Multi-channel notifications (Telegram + Email + WS)
- Checkpoint resume
- Persistent decision log
- MCP server / agent gateway
- Multi-broker connectors (18)
- Self-evolution hub

### 4.2 Strategy Features
- Alpha factor library (462 factors from Vibe-Trading)
- Factor combination and weighting
- Automatic factor discovery (RD-Agent)
- Feature engineering (qlib Alpha158/Alpha360)
- ML-based strategy (freqtrade FreqAI)

### 4.3 Core Features
- LangGraph-style agent orchestration
- File-based state (no DB dependency)
- Git-based versioning for state
- Approval-gated workflow
- DRL agents (PPO, SAC, DDPG, TD3)
- Monte Carlo risk simulation
- Kelly Criterion position sizing
- Simulated exchange (realistic paper trading)

---

## PHASE 5 — GOALS (SET)

| Goal | Status | Evidence |
|------|--------|----------|
| G1: Full QNA audit | ✅ DONE | This document |
| G2: E: drive repo audit | ✅ DONE | This document |
| G3: Feature extraction plan | ✅ DONE | This document |
| G4: Implementation plan | ✅ DONE | Phases 6-7 |
| G5: Docs + wiring + testing + verify | 🔄 IN PROGRESS | P0 #1 done |
| G6: Full audit re-verify | ⏳ PENDING | After P0-P3 |
| G7: Finalize QNA | ⏳ PENDING | After G6 |

---

## PHASE 6 — IMPLEMENTATION PLAN

### P0 — Critical Fixes (Week 1)
| # | Task | Status | Evidence |
|---|------|--------|----------|
| 1 | Fix terminal gate strategy propagation | ✅ DONE | trading.py:99-107, ruff PASS, 15 tests pass |
| 2 | Fix direct-broker bypass | ⏳ PENDING | broker.place_order needs RiskManager + kill-switch |
| 3 | Forward reduce_only flag | ⏳ PENDING | mt5_broker.place_order needs risk_reducing param |
| 4 | Validate risk_reducing trust boundary | ⏳ PENDING | Caller-asserted, needs validation |
| 5 | Reconcile trading_permission.json | ⏳ PENDING | Notes say "empty" but map has 2 entries |
| 6 | Fix docs drift | ⏳ PENDING | TRUTH.md, AGENTS.md, COPILOT.md, SHIP_REVIEW.md |

### P1 — High-Value Features (Week 2-3)
1. Multi-LLM Committee with Consensus Arbitration
2. Evidence-Grounding Gate
3. Microstructure Factors (CVD, OBI, funding, OI, IV skew, VWAP)
4. Shadow Account / Paper Trading Mode
5. Multi-Channel Notifications (Telegram + Email + WS)
6. Checkpoint Resume
7. Persistent Decision Log

### P2 — Medium-Value Features (Week 4-6)
1. TradingView chart integration
2. Strategy Discovery UI
3. Options Lab
4. Trading-as-Git UI
5. Memory graph visualization
6. Observability dashboard
7. MCP Server / Agent Gateway
8. Multi-Broker Connectors

### P3 — Advanced Features (Week 7-10)
1. Self-Evolution Hub
2. Quantlib integration
3. Alpha Zoo (462 factors)
4. LangGraph-style orchestration
5. DRL agents (PPO, SAC)
6. Monte Carlo risk simulation
7. Kelly Criterion sizing
8. Simulated exchange

---

## PHASE 7 — DOCUMENTATION + WIRING + TESTING + VERIFY

### 7.1 Documentation Updates
- Update TRUTH.md via scripts/verify_truth.py
- Update CANONICAL.md (policy only, file:line)
- Update AGENTS.md (conventions only)
- Update STATUS_INDEX.md
- Update PLAN_TODO.md per wave
- Update all docs/* with new measurements
- Whitelist new docs/* in .gitignore

### 7.2 Wiring (Real Data Only)
- No Math.random, no fake success, no mock data
- 4-state contract for all dashboard components
- Fail-closed empty states

### 7.3 Testing
- pytest (1,955 tests) — needs background execution
- ruff check (must pass)
- phantom_gate.py, quality_gate.py
- Dashboard: tsc --noEmit, npm test

### 7.4 Verification
- verify_truth.py --check
- check_imports.py
- Adversarial self-check
- Evidence: file:line, exit code 0, live endpoint

---

## PHASE 8 — FULL AUDIT RE-VERIFY (PENDING)

### 8.1 Re-run All Audits
- ruff, pytest, verify_truth, phantom_gate, quality_gate
- Dashboard tsc, npm test
- Safety gates, journal consistency, strategy admission

### 8.2 Update All Documentation
- Regenerate TRUTH.md
- Update all docs/* with new measurements
- Vault sync + graphify update

---

## PHASE 9 — FINALIZE + FINISHING (PENDING)

### 9.1 Finalize QNA
- All P0 verified, P1-P3 implemented
- Documentation consistent, safety gates verified

### 9.2 Finishing
- Clean temp files, commit, push
- Update PLAN_TODO.md, final verification report
- Vault sync, graphify update

---

## PLAN STATUS (from plan/qna_plan.json)

- 91 tasks total, 73 done, 18 remaining
- 10 blocked (infrastructure/testing)
- 8 pending (strategy data, walk-forward, tuning, hypothesis, micro-backtest, promotion)
- Plan lint: PASS (0 errors, 17 warnings)

### Remaining Tasks
| ID | Title | Status | Wave |
|----|-------|--------|------|
| T1b.8 | Single entry point qna.py + invariant test | blocked | W1b |
| T3.3 | Unresolved pnl NULL | blocked | W2B |
| T4.1 | Walk-forward harness v2 | blocked | W2C |
| T4.5 | Registry lifecycle states | blocked | W2C |
| T2b.6 | Meta-evaluation negative control | blocked | W2b |
| T2b.7 | Self-eval observability | blocked | W2b |
| T2b.8 | Propose-only safety rails | blocked | W2b |
| T2b.9 | Self-eval test suite | blocked | W2b |
| T5.5b | Break engine->api imports | blocked | W3D |
| T9.1 | Readiness score script | blocked | W9 |
| T10.6 | Weekly secret/dependency scan | blocked | W10 |
| T12.1 | Data-rich inventory strategi | pending | W12 |
| T12.2 | Walk-forward top kandidat <=2 | pending | W12 |
| T12.3 | Tuning minimal guard-only | pending | W12 |
| T13.1 | Hypothesis sheet per ide strategi baru | pending | W13 |
| T13.2 | Micro-backtest terisolasi | pending | W13 |
| T13.3 | Walk-forward evidence v2 gate | pending | W13 |
| T13.4 | Promote hanya lewat promote_strategy.py | pending | W13 |

---

## ORCHESTRATION STATUS

### Orca Worker Attempts
| Agent | Status | Reason |
|-------|--------|--------|
| opencode | FAILED | Antigravity no longer supported |
| claude | FAILED | PreToolUse hooks blocking, agent stuck |
| Direct execution | ✅ WORKS | pytest.main() runs, 15 tests pass in 67.6s |

### Recommendation
Continue with direct execution via this session. Orca workers are unreliable on this host.

---

## KEY METRICS

| Metric | Current | Target |
|--------|---------|--------|
| ruff errors (quant_nanggroe/) | 0 | 0 |
| pytest pass rate | 15/15 (subset) | 100% |
| Admitted strategies | 2 (JSON) | Consistent docs |
| Registered strategies (live) | 100 | Documented |
| Journal trades | 904 | Growing |
| Dashboard pages | 43 | + new feature pages |
| API routes | 38 | + new feature routes |
| Safety gaps | 4 remaining | 0 |
| Docs contradictions | Multiple | 0 |
| Plan tasks done | 73/91 | 91/91 |

---

**END OF PLAN — Updated 2026-11-10**
