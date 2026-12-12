# QNA Autonomous Quant Hedge Fund — Roadmap & Role Map

Perspective: Quant Dev Engineer + Hedge Fund Head + Expert Builder + QNA CEO.
Source roles: `C:\Users\Hi\Desktop\ROLES.txt` (595 roles, 27 divisions).

## Current state (measured, from TRUTH.md / AGENTS.md)
- Capital NO-GO. 2 strategies admitted (momentum, momentum_breakout_strategy) via OOS evidence v2 gate.
- 904 journal rows, 340 unresolved exits, 122 unknown attribution. Net PnL +237k, PF 1.201.
- Kill switch inactive (level 0). MT5 identity resolved to demo 113901763 (real capital still NO-GO).
- 9 registered agents (Researcher, Strategist, Trader, Risk, Portfolio, Macro, Crypto, Forex, Execution).
- 42 dashboard pages, 37 API route files, 207 routes.
- All gates green: quality 1212/0, phantom 0 new, truth up-to-date, targeted pytest 523 pass.

## What QNA already has (by division)
| Division (from ROLES.txt) | QNA status | Key file |
|---|---|---|
| 1. Executive/Governance | Partial — CEO/CRO/CTO roles exist as humans; no formal board | AGENTS.md, CANONICAL.md |
| 2. Investment | Partial — 9 agents (A1-A9) registered | agents/registry.py |
| 3. Strategy Desks | Partial — strategy registry (103 decorators) | engine/strategies/ |
| 4. Quant Division | Strong — quant engineering, backtest, risk, factors | engine/quant/, engine/factors/ |
| 5. AI/ML Division | Partial — agentic layer, committee, self-improvement | engine/agentic/ |
| 6. Research Lab | Partial — research pipeline, OOS evidence | scripts/measure_oos_evidence.py |
| 7. Data Division | Partial — journal, market data, feeds | engine/journal_sync.py, hedge_fund/tools/ |
| 8. Market Data | Partial — MT5, brokers, symbols | exchange/mt5_broker.py |
| 9. Trading & Execution | Partial — execution manager, order routing | engine/execution/manager.py |
| 10. Portfolio Construction | Partial — portfolio agent, allocation | agents/portfolio/ |
| 11. Risk Management | Strong — RiskManager, trading_permission, kill switch, prop rules | engine/risk/ |
| 12. Technology | Strong — FastAPI, Next.js, CI, gates | api/, dashboard/ |
| 13. Infrastructure/Cloud | Minimal — local host only | — |
| 14. Cybersecurity | Partial — keyvault, gitleaks, account policy | security/ |
| 15. Model/Strategy Validation | Strong — phantom gate, quality gate, truth gate, OOS evidence | scripts/ |
| 16. Financial Engineering | Minimal — financepy pricing | engine/risk/financepy_pricing.py |
| 17. Operations | Partial — scheduler, guardian, doctor endpoints | engine/guardian/ |
| 18. Treasury | Minimal — cash flow, P&L | — |
| 19. Accounting/Finance | Minimal — journal, P&L reporting | engine/journal_sync.py |
| 20. Legal | None | — |
| 21. Compliance | Partial — fail-closed gates, audit trail | engine/risk/ |
| 22. Internal Audit/Control | Partial — quality gate, phantom gate, truth | scripts/ |
| 23. HR | None | — |
| 24. Investor Relations | None | — |
| 25. Marketing | None | — |
| 26. Knowledge/Intelligence | Strong — Obsidian vault, graphify, memory | scripts/sync_obsidian_vault.py |
| 27. Experimental/Future Lab | Partial — self-improvement, evolution | hedge_fund/portfolio/main.py |

## What QNA needs to become autonomous quant hedge fund

### Phase 0 — Truth (DONE)
- Single source of truth (TRUTH.md), fail-closed gates, no mock data.
- Status: ✅ Complete (this session).

### Phase 1 — Integrity (IN PROGRESS)
- [ ] Commit fix set: fresh clone imports cleanly (I2).
- [ ] Scheduler single-owner with process lock (daemon + API concurrency).
- [ ] Execution bypass: all order_send through ExecutionManager (orders.py, multipair.py, main.py, cot_position_guard.py, pending_orders.py).
- [ ] Signal contract: no SMA fallback (done), real refit per fold in WalkForwardAnalyzer.
- [ ] Evidence hash/approval in trading_permission.json.
- [ ] Wire exit_manager.evaluate_exit into order path (currently advisory-only in agentic loop).
- [ ] DXY into agentic regime path (orphan removed; regime classes deleted).

### Phase 2 — Console (dashboard/src, omp-owned)
- [ ] Today screen (gate verdict, exposure, P&L, exceptions, next action).
- [ ] Honesty sweep: audit every tile against 4-state contract.
- [ ] 5 primary screens, drill-down nav.

### Phase 3 — Docs & evidence
- [ ] Create docs/adr/ (done), retire 86 remaining superseded docs.
- [ ] Fix 11 known doc-vs-code contradictions.
- [ ] Strategy dossier template (done).

### Phase 4 — Integrations
- [ ] Grabify adapter (human decision on API surface/licensing).
- [ ] Obsidian sync (script done, one-directional).

### Phase 5 — Edge (human-gated)
- [ ] Weekly dossiers from T1.
- [ ] Strategy clears OOS PF≥1.30 net over ≥200 trades + walk-forward review.
- [ ] Admission signed by CEO+CRO, written to permission map.

### Phase 6 — Operate (after P5)
- [ ] Kill-switch drill executed.
- [ ] Pending-order sweep proven.
- [ ] Broker reconciliation daily.
- [ ] Position-exit path proven end-to-end.
- [ ] Desk runbook signed.

## Critical gaps (from conflict register)
1. Scheduler duplication: CandleScheduler + PipelineScheduler + FastAPI scheduler flag → one authoritative owner needed.
2. Two agent architectures: engine/agentic (default path) vs agents/ (not wired) → reconcile.
3. Self-improvement call graph unverified: AutoRegistry, StrategyEvolver, SelfFineTuner, TradeLifecycleManager, RegimeStrategyFilter.
4. live_engine.py: separate legacy engine; status unknown → audit.
5. Execution bypass: raw order_send in 5+ files bypasses ExecutionManager (no journal/audit).
6. Exit manager advisory-only: wired in agentic loop, not order path.
7. DXY: wired in hedge_fund/portfolio/main.py but not agentic autonomous path.

## What makes it autonomous
- Self-improving: AutoRegistry + StrategyEvolver + SelfFineTuner (needs call-graph verification).
- Self-learning: TradeLifecycleManager + evaluation feedback loop (needs verification).
- Self-trading: ExecutionManager → broker (needs single scheduler + no bypass).
- Self-evaluating: OOS evidence gate + walk-forward + kill-switch drill (needs human sign-off for capital).

## Roles needed (from ROLES.txt, mapped to QNA)
- **Already covered by code:** Risk Gatekeeper, Position Limit Agent, Daily Loss Limit Agent, Max Drawdown Agent, Kill-Switch Agent, Trade Approval Agent, Leverage Controller, Exposure Controller, Emergency Shutdown Agent, Model Validator, Strategy Validator, Backtest Auditor, Overfitting Detector, Look-Ahead Bias Detector, Data Leakage Detector, Walk-Forward Validator.
- **Missing (human/infra):** Board, CIO, CRO (config owner), CTO, Head of Data, Ops Desk, Compliance, Legal, IR, HR, Marketing, Treasury, Accounting.
- **Missing (tech):** Low-Latency Engineer, HPC Engineer, GPU Infrastructure, SRE, DevSecOps, DBA, Network Engineer.
- **Missing (research):** Alpha Researcher, Signal Researcher, ML Researcher, Market Microstructure Researcher, Execution Researcher.

## Recommendation (as QNA CEO)
1. **Do not open capital gate** until OOS evidence + kill-switch drill + reconciled journal.
2. **Fix P0 integrity items** (scheduler lock, execution bypass, signal contract, evidence hash) before any new features.
3. **Wire DXY** into agentic path or delete dead code (done for composite; regime classes deleted).
4. **Add Today screen** (dashboard, omp-owned) for operator visibility.
5. **Run kill-switch drill** in test env with temp state file.
6. **Commit fix set** (I2): fresh clone must import cleanly.
7. **Weekly dossiers** from T1 track for strategy admission.

## Success criteria
- DXY wired or dead code removed ✅ (composite removed; regime classes deleted).
- No raw MT5 order_send outside ExecutionManager (pending).
- Walk-forward uses real refit per fold (pending).
- Evidence hash/approval in permission map (pending).
- Today screen live; all tiles pass honesty contract (pending).
- All gates green ✅.
- plan_lint PASS ✅.
- Kill-switch drill executed (pending, human-gated).
- Capital gate: NO-GO until evidence clears.