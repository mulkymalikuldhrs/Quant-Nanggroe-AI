# QNA MASTER REBUILD PLAN — The Complete Fix
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


> Owner: Mulky Malikul Dhaher (CTO/Trader/Dev)
> Date: 2026-09-16
> Scope: EVERYTHING. Engine → Data → API → Dashboard → Tests → Deploy
> Philosophy: Honest. Per-functional. No decorative. No mock. No fake.

---

## SECTION 1: SYSTEM STATE (Honest Assessment)

### What Actually Works (Production-Grade)
| Component | Evidence | Confidence |
|-----------|----------|------------|
| Candle Scheduler | 804 lines, real MT5 tick loop, self-heal, shutdown guard | HIGH |
| Kill Switch (C5) | Cross-process JSON, L1/L2/L3, auto-expire, thread-safe | HIGH |
| Risk Pipeline | 9-gate in `manager.py:560-601`, constitutional limits, fail-closed | HIGH |
| Governance Veto | `veto_guard.py` — daily/weekly/drawdown, re-reads live limits | HIGH |
| Execution Manager | `manager.py:188-506` — guard→kill→risk→duplicate→fill, 12 steps | HIGH |
| Signal Aggregator | One-position-per-symbol, conflict gate, min conviction | HIGH |
| MT5 Broker | Thread-safe init, suffix auto-detect, circuit breaker, retry | HIGH |
| Committee | 5 agents + RiskAgent absolute VETO, weighted consensus | HIGH |
| Backtest Engine | Walk-forward, CPCV, Monte Carlo, multi-market | HIGH |
| Strategy Lifecycle | ACTIVE→HIBERNATING→KILLED, Sharpe thresholds | HIGH |
| Trade History | SQLite, queryable, aggregate stats | HIGH |
| Analytics | Sharpe/Sortino/Calmar/deflated Sharpe, 16 imports wired | HIGH |
| Fill Tracker | Slippage monitoring, atomic persistence | HIGH |
| Auth | JWT fail-closed boot, API key, rate limit 180/min | HIGH |
| Pre-commit | ruff + gitleaks + large-file + private-key | HIGH |
| CI | ruff → mypy → gitleaks → pytest → tsc → vitest | HIGH |
| Launch.bat | 207 lines, PYTHONPATH sanitized, auto .env, multi-mode | HIGH |

### What Is Broken or Dead
| Component | Problem | Severity |
|-----------|---------|----------|
| `sizing.py:calculate_position_size` | Dead code, 2% default contradicts 0.5% constitutional limit | LOW |
| `CrossAssetMarginMonitor.update()` | Never called, always empty | LOW |
| `fallback_chain.py` | Infrastructure exists, `data_pipeline.py` doesn't use it | MEDIUM |
| `dxy_correlation` in sentiment | Hardcoded 0.0, committee blind to dollar strength | HIGH |
| VIX in scoring | Stored but never used in `overall_score` formula | MEDIUM |
| Economic calendar | All events estimated, no real API — context gate over-vetoes | MEDIUM |
| Correlation provider | Includes BTC/ETH (outside scope), not consumed by pipeline | LOW |
| `signal_generator` API route | Returns mock data | MEDIUM |
| `rl` API route | Returns random rollouts | LOW |
| `tools` API route | Stub dispatch | LOW |
| `_data` API route | Static reference data | LOW |
| Trailing stop auto-wire | Logic works but NOT auto-wired into execution loop | HIGH |
| Lot clamping | `mt5_broker.py:place_order()` sends raw quantity, no broker min/max/step clamp | HIGH |
| Weekly PnL reset | WIB logic exists but `update_pnl()` call frequency unverified | MEDIUM |
| In-repo cron | Zero scheduled tasks, all external via Hermes | MEDIUM |
| Backup | Script exists but no automation, no restore test | LOW |
| Monitoring | Full stack defined, running state unverified | LOW |

### What Is Missing Entirely
| Gap | Impact |
|-----|--------|
| US 2Y yield | No yield curve slope (10Y-2Y), regime detection incomplete |
| Real economic calendar API | Context gate sees phantom events |
| NLP sentiment | Keyword matching only, 8 pos + 8 neg words |
| execute_order() tests | Zero coverage on the most dangerous function |
| End-to-end signal→trade test | Full pipeline untested |
| VETO blocking test | RiskAgent veto could be bypassed silently |
| Trailing stop integration test | SL/TP could drift |
| MT5 thread-safety test | Empty/fail from wrong thread = missed trade |

---

## SECTION 2: THE PLAN (12 Phases, Ordered by Impact)

### Phase 1: CRITICAL SAFETY (Do First — Live Money at Risk)
**Why:** These bugs can lose real money RIGHT NOW.

| # | Task | File:Line | Fix | Est |
|---|------|-----------|-----|-----|
| 1.1 | **Lot clamp in MT5 broker** | `connectors/mt5_broker.py:place_order()` | Query `symbol_info.volume_min/max/step`, clamp `order.quantity` to broker limits. Reject if below min. | 30min |
| 1.2 | **Wire trailing stop into execution loop** | `engine/agentic/autonomous.py` + `engine/candle_scheduler.py` | After each trade cycle, call `TrailingStopManager.update()` with current prices. Check `trailing_state.json` for active stops. | 1hr |
| 1.3 | **Wire DXY into sentiment scoring** | `engine/agentic/data_pipeline.py:318-323` | Replace `dxy_correlation = 0.0` with real DXY fetch. Add to `overall_score` formula: `0.35*news + 0.35*cot + 0.30*dxy`. | 30min |
| 1.4 | **Wire VIX into scoring formula** | `engine/agentic/data_pipeline.py:320-323` | Add VIX to `overall_score`: when VIX > 30, dampen all scores by 0.5x (risk-off). When VIX < 15, boost by 1.2x (risk-on). | 20min |
| 1.5 | **Delete dead `sizing.py:calculate_position_size`** | `engine/risk/sizing.py` | Remove function or mark `@deprecated`. The 2% default contradicts constitutional 0.5%. | 10min |

**Verification:** ruff + pytest core battery + manual review of each fix.

---

### Phase 2: DATA PIPELINE HARDENING
**Why:** Bad data → bad signals → bad trades.

| # | Task | File:Line | Fix | Est |
|---|------|-----------|-----|-----|
| 2.1 | **Wire `fallback_chain.py` into `data_pipeline.py`** | `engine/data/fallback_chain.py` + `engine/agentic/data_pipeline.py` | Replace ad-hoc try/except with circuit breaker. 3 failures → exponential backoff. | 1hr |
| 2.2 | **Add US 2Y yield** | `hedge_fund/tools/market_context.py` | Fetch `^IRX` is 13W, need `^FTCM2Y.GB` or yfinance `2YY=F`. Add `get_yield_2y()`. | 30min |
| 2.3 | **Real economic calendar** | `engine/macro/economic_calendar.py` | Replace heuristic with ForexFactory JSON (`nfs.faireconomy.media/ff_calendar_thisweek.json`). Already fetched in `market_context.py:281`. Wire it. | 1hr |
| 2.4 | **Remove crypto from correlation provider** | `data/correlation_provider.py:22-23` | Delete BTC/ETH from `TRADED` dict. Replace with FX/Commodity pairs. | 15min |
| 2.5 | **Wire correlation matrix into pipeline** | `data/correlation_provider.py` → `engine/agentic/autonomous.py` | Feed cross-asset correlations into regime detection. High correlation → reduce position sizes. | 1hr |

---

### Phase 3: API CLEANUP
**Why:** Mock endpoints mislead dashboard and create false confidence.

| # | Task | File | Fix | Est |
|---|------|------|-----|-----|
| 3.1 | **Fix or delete `/api/signals`** | `api/routes/signal_generator.py` | Either wire to real signal generation OR delete route + dashboard page. | 30min |
| 3.2 | **Fix or delete `/api/rl`** | `api/routes/rl.py` | Delete entirely — random rollouts are deceptive. | 10min |
| 3.3 | **Fix or delete `/api/tools`** | `api/routes/tools.py` | Delete stub dispatch. | 10min |
| 3.4 | **Fix or delete `/api/data`** | `api/routes/_data.py` | Either wire to real data or delete static reference. | 15min |
| 3.5 | **Audit all 48 route files** | `api/routes/*.py` | Mark each: REAL / STUB / MOCK / DEPRECATED. Delete stubs. | 2hr |

---

### Phase 4: DASHBOARD HONESTY
**Why:** Dashboard should show REAL data, not decorative fake.

| # | Task | File | Fix | Est |
|---|------|------|-----|-----|
| 4.1 | **Map all pages to real API endpoints** | `dashboard/src/app/*/page.tsx` | For each page: trace `apiRequest()` → backend route. Mark: REAL / PARTIAL / MOCK. | 2hr |
| 4.2 | **Delete or fix pages with fake data** | Various | Remove pages showing mock/hardcoded data. Wire real data or delete. | 3hr |
| 4.3 | **Add missing pages** | New files | Trade history page, backtest results page, strategy management page, risk dashboard page. | 4hr |
| 4.4 | **Wire live WebSocket** | `dashboard/src/lib/store.ts` | Ensure WS connects to `/api/ws` for real-time price/position updates. | 1hr |

---

### Phase 5: TEST COVERAGE — CRITICAL PATHS
**Why:** Zero tests on the most dangerous functions. Live money at risk.

| # | Task | File | What to Test | Est |
|---|------|------|-------------|-----|
| 5.1 | **`execute_order()` integration test** | `tests/test_execution_integration.py` | Mock MT5 broker. Test: guard pipeline fires in order, kill switch blocks, risk veto blocks, duplicate position blocks, fill tracking records. | 3hr |
| 5.2 | **End-to-end signal→trade test** | `tests/test_e2e_pipeline.py` | Mock data + broker. Test: signal generation → aggregation → committee → risk → execution → fill. | 4hr |
| 5.3 | **VETO blocking test** | `tests/test_veto_blocking.py` | RiskAgent says REJECT → verify order never reaches broker. Test all veto paths. | 2hr |
| 5.4 | **Trailing stop integration test** | `tests/test_trailing_stop_integration.py` | Create position → feed price updates → verify stop moves monotonically → verify trigger closes position. | 2hr |
| 5.5 | **MT5 thread safety test** | `tests/test_mt5_threading.py` | Verify `copy_rates_from_pos` in wrong thread returns empty/fail. Verify init thread works. | 1hr |
| 5.6 | **Lot clamp test** | `tests/test_lot_clamp.py` | Signal produces 0.001 lots → broker min is 0.01 → verify clamped or rejected. | 30min |

---

### Phase 6: STRATEGY HEALTH
**Why:** 83 strategies, only 10 validated. Most are noise.

| # | Task | File | Fix | Est |
|---|------|------|-----|-----|
| 6.1 | **Audit all 83 strategies for real logic** | `engine/strategies/*.py` | Sample 20 strategies. Check: does it use OHLCV data? Does it produce non-constant signals? Is the logic sound? | 4hr |
| 6.2 | **Kill strategies with no WF data** | `engine/strategy_lifecycle.py` | Auto-kill strategies with `oos_sharpes = []` in `walk_forward_registry.json`. | 30min |
| 6.3 | **Batch walk-forward validation** | `scripts/batch_wf.py` | Run walk-forward on all 83 strategies against real MT5 data. Populate `walk_forward_registry.json`. | 4hr |
| 6.4 | **Tighten CPCV admission** | `engine/strategy_allocation.py:237-252` | Change `fail-open` (no CPCV data → allowed) to `fail-closed` (no CPCV data → blocked). | 15min |
| 6.5 | **Strategy scorecard review** | `engine/analytics/strategy_scorecard.py` | Compute expectancy, profit factor, Sharpe for all 83. Rank. Bottom 20 → kill. | 2hr |

---

### Phase 7: RISK PIPELINE COMPLETION
**Why:** Risk pipeline is solid but has gaps.

| # | Task | File | Fix | Est |
|---|------|------|-----|-----|
| 7.1 | **Verify weekly PnL reset fires** | `engine/execution/manager.py:176` | Add test: simulate week transition → verify `weekly_pnl_pct` resets to 0. | 1hr |
| 7.2 | **Wire `CrossAssetMarginMonitor.update()`** | `engine/risk/manager.py:132` | Call `update()` in execution loop with real position data. | 30min |
| 7.3 | **StrategyCorrelationMonitor** | `engine/risk/correlation.py:228` | Needs per-strategy return tracking. Add `strategy_returns: dict[str, list[float]]` to autonomous loop. Feed to monitor. | 3hr |
| 7.4 | **Kill switch file contention** | `engine/risk/kill_switch.py` | Add file locking (fcntl/msvcrt) to prevent corruption from concurrent writes. | 1hr |
| 7.5 | **VaR stress test** | `engine/risk/var.py` | Verify Monte Carlo VaR produces reasonable results on real portfolio data. | 1hr |

---

### Phase 8: ENGINE ARCHITECTURE
**Why:** `autonomous.py` is 1584+ lines. Needs split.

| # | Task | File | Fix | Est |
|---|------|------|-----|-----|
| 8.1 | **Split `autonomous.py`** | `engine/agentic/autonomous.py` | Extract: signal generation, committee integration, evolution loop, execution dispatch into separate modules. | 4hr |
| 8.2 | **Clean dead `sizing.py`** | `engine/risk/sizing.py` | Delete or deprecate dead functions. | 15min |
| 8.3 | **Strategy evolver hardening** | `engine/strategies/strategy_evolver.py` | Verify: DSR gate works, walk-forward gate works, reject on backtest failure. | 1hr |
| 8.4 | **Committee agent quality** | `engine/committee/agents.py` | Verify each agent's indicator logic produces real, differentiated signals. | 2hr |

---

### Phase 9: DEPLOYMENT & OPERATIONS
**Why:** Can't deploy with confidence.

| # | Task | File | Fix | Est |
|---|------|------|-----|-----|
| 9.1 | **Docker daemon feasibility** | `Dockerfile` | Either: (a) document that daemon MUST run on Windows with MT5, or (b) create headless mode that skips MT5 execution. | 2hr |
| 9.2 | **In-repo cron for critical tasks** | `scripts/cron_*.py` | Add: weekly PnL reset, daily backup, strategy health check, data freshness probe. | 3hr |
| 9.3 | **Backup automation** | `scripts/backup.sh` + cron | Schedule daily backup, verify restore works. | 1hr |
| 9.4 | **Monitoring verification** | `deploy/docker/docker-compose.monitoring.yml` | Test: Prometheus scrapes, Grafana dashboards load, alerts fire. | 2hr |
| 9.5 | **CI coverage threshold** | `.github/workflows/ci.yml` | Raise `--cov-fail-under` from 60 to 75. | 5min |

---

### Phase 10: DASHBOARD COMPLETION
**Why:** Dashboard is 31 pages but many are decorative.

| # | Task | File | Fix | Est |
|---|------|------|-----|-----|
| 10.1 | **Terminal page** | `dashboard/src/app/terminal/page.tsx` | Verify: prices are real, positions are real, risk gate shows live data. | 2hr |
| 10.2 | **Portfolio page** | `dashboard/src/app/portfolio/page.tsx` | Wire to `/api/portfolio/summary` + `/api/portfolio/risk`. | 2hr |
| 10.3 | **Trade history page** | New or existing | Wire to `/api/trading/history`. Show all trades with PnL. | 2hr |
| 10.4 | **Strategy management page** | New or existing | Wire to `/api/strategy/registry`. Show: name, status, sharpe, WF status, kill/enable toggle. | 3hr |
| 10.5 | **Risk dashboard** | New or existing | Wire to `/api/risk-config/effective`. Show: current limits, daily PnL, weekly PnL, drawdown, kill switch status. | 2hr |
| 10.6 | **Backtest results page** | New or existing | Wire to `/api/backtest/result`. Show: walk-forward results, equity curve, metrics. | 3hr |

---

### Phase 11: POLISH & DOCUMENTATION
**Why:** Code is source of truth, but docs help humans.

| # | Task | File | Fix | Est |
|---|------|------|-----|-----|
| 11.1 | **Update CANONICAL.md** | `CANONICAL.md` | Reflect all changes: strategies killed, DXY/VIX wired, lot clamp added, etc. | 30min |
| 11.2 | **Update README.md** | `README.md` | Accurate setup, accurate commands, accurate module list. | 30min |
| 11.3 | **Update AGENTS.md** | `AGENTS.md` | Reflect new state: what's fixed, what's left. | 15min |
| 11.4 | **Update INDEX.md** | `docs/INDEX.md` | Sync ledger with all changes. | 15min |
| 11.5 | **Mark deprecated routes** | `api/routes/*.py` | Add `# DEPRECATED` to stubs. Document in API docs. | 30min |

---

### Phase 12: LIVE TRADING VALIDATION
**Why:** Can't trust the system until it proves itself.

| # | Task | Method | Success Criteria |
|---|------|--------|-----------------|
| 12.1 | **Paper trading dry run** | Run `QNA_LIVE_TRADING=0` + `QNA_ALLOW_PAPER=1` for 48 hours | All signals generated, all guards fire, no crashes |
| 12.2 | **MT5 connection test** | `python qna.py status` with live credentials | Balance > 0, positions visible, symbol resolution works |
| 12.3 | **Single trade validation** | Manual trigger via `/api/trading/execute` with min lot | Order fills, slippage < 5 pips, trailing stop activates |
| 12.4 | **24-hour live run** | `python qna.py daemon` with live MT5 | No crashes, all guards fire, kill switch accessible, TUI shows data |
| 12.5 | **Weekend review** | Full PnL audit, strategy performance, risk metrics | All numbers match MT5 terminal |

---

## SECTION 3: SUB-AGENT DELEGATION MAP

### Who Does What

| Agent Role | Responsibility | Phases | Skills |
|------------|---------------|--------|--------|
| **qna-alpha** | Strategy audit, signal quality, lifecycle management | 6, 8 | Strategy analysis, backtest validation |
| **qna-execution** | Execution path, broker wiring, fill tracking | 1, 5 | MT5 integration, order routing |
| **qna-backend** | API cleanup, route wiring, auth verification | 3, 7 | FastAPI, WebSocket, JWT |
| **qna-frontend** | Dashboard pages, component wiring, live data | 4, 10 | Next.js, React, API client |
| **qna-data** | Data pipeline, provider wiring, fallback chains | 2 | yfinance, MT5, SQLite |
| **qna-qa** | Test coverage, CI/CD, deployment verification | 5, 9 | pytest, Docker, CI |
| **qna-risk** | Risk pipeline completion, kill switch, VETO | 1, 7 | Risk management, kill switch |
| **qna-docs** | Documentation sync, CANONICAL update | 11 | Markdown, CANONICAL SSOT |

### Parallel Execution Strategy

```
Wave 1 (Immediate — Safety Critical):
  qna-execution → Phase 1 (lot clamp + trailing stop wire)
  qna-data → Phase 1 (DXY + VIX scoring)
  qna-risk → Phase 1 (dead code cleanup)

Wave 2 (Data + API):
  qna-data → Phase 2 (pipeline hardening)
  qna-backend → Phase 3 (API cleanup)
  qna-qa → Phase 5 (critical path tests)

Wave 3 (Dashboard + Strategy):
  qna-frontend → Phase 4 + 10 (dashboard honesty)
  qna-alpha → Phase 6 (strategy health)
  qna-execution → Phase 5 (execution tests)

Wave 4 (Architecture + Deploy):
  qna-alpha → Phase 8 (engine split)
  qna-risk → Phase 7 (risk completion)
  qna-qa → Phase 9 (deployment)

Wave 5 (Polish + Validate):
  qna-docs → Phase 11 (documentation)
  ALL → Phase 12 (live validation)
```

---

## SECTION 4: SUCCESS CRITERIA

### Must-Have (Before Live Trading)
- [ ] Lot clamping in MT5 broker
- [ ] Trailing stop auto-wired
- [ ] DXY + VIX in scoring formula
- [ ] `execute_order()` has integration test
- [ ] Kill switch blocks orders (tested)
- [ ] Risk veto blocks orders (tested)
- [ ] No mock endpoints on live path
- [ ] All dashboard pages show real data
- [ ] `ruff check .` clean
- [ ] `pytest` passes with >75% coverage
- [ ] `pnpm run build` passes
- [ ] `pnpm run test` passes
- [ ] 48-hour paper trading dry run passes
- [ ] MT5 connection verified

### Nice-to-Have (Post-Live)
- [ ] 83 strategies walk-forward validated
- [ ] Economic calendar wired (real dates)
- [ ] NLP sentiment (replace keyword matching)
- [ ] Docker deployment feasible
- [ ] Monitoring stack running
- [ ] Backup automated
- [ ] StrategyCorrelationMonitor wired
- [ ] CrossAssetMarginMonitor wired

---

## SECTION 5: ESTIMATED TIMELINE

| Phase | Hours | Priority | Can Parallelize |
|-------|-------|----------|----------------|
| 1: Critical Safety | 3 | P0 | Yes (3 agents) |
| 2: Data Pipeline | 3.5 | P1 | Yes (2 agents) |
| 3: API Cleanup | 3 | P1 | Yes |
| 5: Critical Tests | 12.5 | P1 | Yes (2 agents) |
| 4: Dashboard Honesty | 10 | P2 | Yes |
| 6: Strategy Health | 7.5 | P2 | Yes |
| 7: Risk Completion | 5.5 | P2 | Yes |
| 8: Engine Architecture | 7 | P3 | No (sequential) |
| 9: Deployment | 8 | P3 | Yes |
| 10: Dashboard Completion | 14 | P3 | Yes |
| 11: Documentation | 1.5 | P4 | Yes |
| 12: Live Validation | 48hr | P0 | No (real time) |
| **TOTAL** | **~80hr dev + 48hr live** | | |

---

## SECTION 6: WHAT I (CTO) WOULD DO FIRST

Right now. Non-negotiable. Before anything else:

1. **Lot clamp** — `mt5_broker.py:place_order()` — query broker limits, clamp quantity. 30 minutes. Prevents "Invalid volume" rejections and over-sizing.

2. **Wire trailing stop** — `autonomous.py` or `candle_scheduler.py` — call `TrailingStopManager.update()` after each tick. 1 hour. Without this, SL/TP drift.

3. **DXY + VIX in scoring** — `data_pipeline.py:320-323` — add to `overall_score` formula. 30 minutes. Committee was blind to dollar strength and fear index.

4. **Write `execute_order()` test** — `tests/test_execution_integration.py` — mock MT5, test all guard paths. 3 hours. This is the MOST DANGEROUS function in the codebase.

Then: data pipeline, API cleanup, dashboard honesty, strategy health, risk completion, engine split, deployment, tests, docs, validation.

**Never stop. Never ask. Execute.**


## 2026-09-22 CURRENT STATUS (Auto-updated)
- Daemon: LIVE (19160 PID) via watchdog
- Mode: WAITING for MT5 (no simulation, no mock)
- LERS Engine: BUILT and INTEGRATED
- Phantom Veto: FIXED (manager.py:603,625)
- Drawdown: FIXED (rebaseline working)
- OMP Sessions: PERSISTENT (PI_CODING_AGENT_DIR)
- CandleScheduler: sleep(5) idle-wait for MT5
- 3 Agents: researcher, trader, strategist
- RiskManager: 9-gate active
- Master Loop: 30m auto-check
- Calyx MCP: v1.0.8 Fly-LSH D=2048
- 11 Python procs alive
- All-clear: 100/100

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
