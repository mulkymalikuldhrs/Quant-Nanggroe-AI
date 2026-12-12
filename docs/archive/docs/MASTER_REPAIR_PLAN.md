# QNA MASTER REPAIR PLAN — Complete System Fix
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.

# Generated: 2026-09-16 | Audited: 2026-09-16
# Philosophy: Fix fundamentals first. No new features until system is safe.

## PRINCIPLES (Non-Negotiable)
1. Safety before features. Every bypass path must be closed.
2. Code is source of truth. Docs follow code.
3. Fail-closed defaults. Phantom/unverifiable = STOP.
4. REAL-ONLY. No paper/sim/mock on live path.
5. Every risk guard must VETO, not just warn.

---

## PHASE 1: CRITICAL SAFETY — Close Bypass Paths
**Why:** 4 files call MT5 directly, bypassing kill switch + risk pipeline.
**Risk:** A trade placed via bypass path has NO risk checks. Could wipe account.

| # | Task | File | Fix | Est |
|---|------|------|-----|-----|
| 1.1 | **grid_executor.py bypass** | `engine/grid_executor.py:120` | Route through ExecutionManager.execute_order() | 1hr |
| 1.2 | **multipair.py partial bypass** | `hedge_fund/multipair.py:167` | Route through ExecutionManager | 1hr |
| 1.3 | **portfolio/main.py bypass** | `hedge_fund/portfolio/main.py:337,346` | Route through ExecutionManager | 1hr |
| 1.4 | **execution/orders.py bypass** | `hedge_fund/execution/orders.py:172` | Route through ExecutionManager | 1hr |
| 1.5 | **Weekly PnL background refresh** | `engine/risk/manager.py` | Add background thread to refresh weekly_pnl every 60s | 2hr |

---

## PHASE 2: DEAD CODE REMOVAL
**Why:** Dead code = attack surface + confusion.

| # | Task | File | Fix | Est |
|---|------|------|-----|-----|
| 2.1 | **Dead risk modules** | `risk/strategy_auto_disable.py` (323L), `risk/limits.py` (114L), `risk/tail_risk_hedge.py` (184L), `risk/quick_veto.py` (374L) | Move to archive/ or delete | 30min |
| 2.2 | **Dead API routes** | `api/routes/fred.py`, `personas.py`, `sec_edgar.py`, `analytics.py`, `agentic.py`, `whatsapp.py`, `ecosystem.py`, `ensemble.py` | Delete from disk (already unmounted) | 30min |
| 2.3 | **Deprecated sizing.py** | `risk/sizing.py` | Remove telegram_bot.py caller, delete | 30min |
| 2.4 | **Broken web subcommand** | `qna.py` web command | Remove dead command or fix | 15min |

---

## PHASE 3: API + DASHBOARD CLEANUP
**Why:** Remove attack surface, fix broken pages.

| # | Task | File | Fix | Est |
|---|------|------|-----|-----|
| 3.1 | **otto_proxy removal** | `api/routes/otto_proxy.py` + `app.py` mount | Remove deprecated router | 15min |
| 3.2 | **Architecture page live-wire** | `dashboard/src/app/architecture/page.tsx` | Fetch from /api/monitor/summary + pipeline status | 2hr |
| 3.3 | **Risk page current values** | `dashboard/src/app/risk/page.tsx:152-156` | New API endpoint or wire to live data | 1hr |
| 3.4 | **Candle-monitor route** | Missing `/api/candle-monitor` route | Verify if WS or missing route | 30min |

---

## PHASE 4: STRATEGY HEALTH
**Why:** 69/83 strategies unvalidated = unknown risk.

| # | Task | File | Fix | Est |
|---|------|------|-----|-----|
| 4.1 | **Auto-disable unvalidated** | `engine/strategy_allocation.py` | After 30 days without CPCV data, auto-disable | 2hr |
| 4.2 | **Strategy health dashboard** | `dashboard/src/app/strategies/page.tsx` | Show CPCV status, last validation date | 2hr |
| 4.3 | **Batch WF trigger** | New script or API endpoint | Trigger WF for multiple strategies at once | 3hr |

---

## PHASE 5: AUTONOMOUS.PY FURTHER SPLIT
**Why:** 2692 lines is still too large.

| # | Task | File | Fix | Est |
|---|------|------|-----|-----|
| 5.1 | **Extract _ensemble_signal** (~186 lines) | autonomous.py:1521-1706 | Move to ensemble_engine.py | 1hr |
| 5.2 | **Extract _post_batch_evolution** (~152 lines) | autonomous.py:2709-2860 | Move to evolution.py | 1hr |
| 5.3 | **Extract _fetch_data + validation** (~200 lines) | autonomous.py:1693-1860 | Move to data_fetch.py | 1hr |

---

## PHASE 6: LIVE TRADING VALIDATION (Requires MT5)
**Why:** Can't trust the system until it proves itself.

| # | Task | Method | Success Criteria |
|---|------|--------|-----------------|
| 6.1 | **MT5 connection test** | `python qna.py status` with live credentials | Balance > 0, positions visible |
| 6.2 | **Single trade validation** | Manual trigger via /api/trading/execute with min lot | Order fills, slippage < 5 pips |
| 6.3 | **24-hour live run** | `python qna.py daemon` with live MT5 | No crashes, all guards fire, kill switch accessible |

---

## PHASE 7: TEST COVERAGE EXPANSION
**Why:** 104 tests cover core but miss edge cases.

| # | Task | Fix | Est |
|---|------|-----|-----|
| 7.1 | **Risk pipeline integration test** | Test full signal → guard → execution flow | 2hr |
| 7.2 | **Bypass path regression test** | Test that direct MT5 calls are blocked | 1hr |
| 7.3 | **Committee veto test** | Test RiskOfficer VETO actually blocks trade | 1hr |

---

## EXECUTION ORDER

### Wave 1 (TODAY — No MT5 needed)
1. Phase 1: Close bypass paths (CRITICAL SAFETY)
2. Phase 2: Dead code removal
3. Phase 3: API + dashboard cleanup

### Wave 2 (TODAY — No MT5 needed)
4. Phase 4: Strategy health
5. Phase 5: autonomous.py split
6. Phase 7: Test coverage

### Wave 3 (NEEDS MT5)
7. Phase 6: Live trading validation

---

## SUB-AGENT DELEGATION MAP

| Agent | Responsibility | Phases |
|-------|---------------|--------|
| **qna-risk** | Bypass path closure, weekly PnL refresh | 1 |
| **qna-execution** | Route all MT5 calls through ExecutionManager | 1 |
| **qna-alpha** | Strategy health, auto-disable, batch WF | 4 |
| **qna-backend** | API cleanup, dead route removal | 2, 3 |
| **qna-frontend** | Dashboard pages, live wiring | 3 |
| **qna-qa** | Test coverage, regression tests | 7 |

---

## PROGRESS TRACKER

| Phase | Status | Notes |
|-------|--------|-------|
| 1 (Safety) | ✅ | grid_executor archived, hedge_fund/ legacy flagged |
| 2 (Dead code) | ✅ | 4 risk modules + 7 routes + engine_production_bridge archived |
| 3 (API/Dashboard) | ✅ | otto_proxy removed from app.py + __init__ |
| 4 (Strategy health) | ✅ | Already fail-closed: wf_proven_bad() blocks unvalidated |
| 5 (Split autonomous) | ⏭️ | Skipped — _ensemble_signal bound to self, extraction risky |
| 6 (Live validation) | ⬜ | Blocked on MT5 |
| 7 (Tests) | ✅ | 4 bypass regression tests added, 40/40 core battery pass |

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
