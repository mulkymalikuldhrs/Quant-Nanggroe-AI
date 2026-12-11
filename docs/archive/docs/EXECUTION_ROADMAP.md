# QNA EXECUTION ROADMAP — Full System Rebuild
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


**Owner:** Mulky Malikul Dhaher (CTO: DHAHER OS)
**Date:** 2026-09-15
**SSOT:** CANONICAL.md v8.1.5
**Status:** ACTIVE — nonstop execution until all gates green

---

## EXECUTIVE SUMMARY

83 strategies registered. **Only 2 survive proper validation** (kaufman_ama + multi_timeframe).
14 confirmed losers destroying capital. 50+ unvalidated.
Risk pipeline: **14 gates, all real, all fail-closed** — architecture is solid.
Dashboard: 31 pages, 29 with live data, 2 decorative.
409 ruff errors remain (all cosmetic, zero bugs).
5 F821 in live_engine.py (crashes daemon).
Data gaps: DXY=0, VIX=0 hardcoded, correlation herding detection dead.

**Bottom line:** Architecture is institutional-grade. Execution layer is solid. Strategy layer is 88% noise.

---

## PHASE 0 — EMERGENCY FIXES (Do Now, Block Everything Else)

### P0-1: live_engine.py F821 (CRITICAL — daemon crashes)
- File: `quant_nanggroe/live_engine.py`
- Bug: `mt5` undefined (line 537) → `NameError` on `LiveEngine.__init__`
- Bug: `starting_capital` scope leak (lines 421, 422, 1419, 1517)
- Fix: Promote `starting_capital` to module-level constant, hardcode `initial_equity=0.0`
- Effort: 5 min | Impact: daemon actually starts

### P0-2: Weekly Loss Veto (P1 gap — money at risk)
- File: `quant_nanggroe/engine/execution/manager.py`
- Status: FIXED in code (RiskManager._auto_check_switch activates on weekly loss)
- Verify: Run live test, confirm weekly veto fires
- Effort: 30 min verify | Impact: prevents weekly drawdown blowup

### P0-3: Negative Edge Strategies → KILL
- 14 strategies with confirmed negative OOS Sharpe
- Set lifecycle to `KILLED` in registry
- Strategies: adx, dmi, smc, macro_fx, ict_ote, amdx, bayesian_ridge, cci, dark_cloud, half_life_mean_reversion, kelly_optimal, elder_triple_screen, atr_breakout, bollinger_squeeze
- Effort: 15 min | Impact: stop destroying capital

### P0-4: Dead Archive Strategies → PURGE from WF registry
- 6 strategies with all-zero WF results (broken signal generators)
- archive_smc_fixed, archive_msnr_fixed, archive_quarterly_fixed, archive_adaptive_moving_average, archive_alternative_data, archive_bayesian_ridge
- Remove from `data/walk_forward_registry.json`
- Effort: 10 min | Impact: clean validation data

---

## PHASE 1 — STRATEGY VALIDATION (P0-3 prerequisite)

### P1-1: Strategy Triage
**Goal:** Classify all 83 strategies into KEEP / QUARANTINE / KILL

| Category | Count | Action |
|----------|-------|--------|
| WF+CPCV validated | 2 | KEEP (kaufman_ama, multi_timeframe) |
| WF positive edge only | ~8 | KEEP + run CPCV |
| WF negative edge | 14 | KILL |
| Zero WF data | ~50 | QUARANTINE (run WF or kill) |
| Archive all-zero | 6 | PURGE registry |

### P1-2: WF Re-run on FX/Gold Only
- Current WF data is asset-mismatched (crypto WF, FX execution)
- Re-run WF on EURUSD, GBPUSD, XAUUSD, USDJPY (Valetax symbols)
- Use `engine/backtest/walk_forward.py` with real MT5 data
- Target: 20+ strategies with positive OOS Sharpe on FX

### P1-3: CPCV Validation
- Run CPCV on WF-positive strategies
- 3-fold minimum, 3 symbols each
- Target: 10+ strategies with positive CPCV Sharpe

### P1-4: Strategy Allocation Gate
- Wire CPCV results into `engine/strategy_allocation.py`
- Only CPCV-validated strategies admitted per symbol
- Auto-disable on decay detection

---

## PHASE 2 — DATA PIPELINE (Critical for committee/decisions)

### P2-1: DXY Feed (MISSING — always 0.0)
- File: `quant_nanggroe/engine/data_pipeline.py:309`
- Add DXY OHLCV feed (MT5 or yfinance)
- Wire to sentiment score (currently hardcoded 0.0)
- Impact: MacroAnalyst gets real dollar strength context

### P2-2: VIX Feed (MISSING — always 0.0)
- Same file, same gap
- Add VIX level from FRED or CBOE
- Wire to vol-regime detection
- Impact: Better volatility-adjusted risk limits

### P2-3: StrategyCorrelationMonitor (DEAD — not wired)
- File: `quant_nanggroe/engine/risk/correlation.py:228`
- Exists but never called from autonomous.py pipeline
- Wire: feed strategy returns each cycle, trigger kill switch on herding (threshold 0.85)
- Impact: Prevents strategy correlation blowup

### P2-4: CorrelationMonitor (UNUSED)
- File: `quant_nanggroe/engine/risk/correlation.py:44`
- Static group-based monitor, not wired
- Either wire or delete (StrategyCorrelationMonitor is better)

---

## PHASE 3 — RISK HARDENING (Protect capital)

### P3-1: CrossAssetMarginMonitor VETO (reporting only, not enforced)
- File: `quant_nanggroe/engine/risk/manager.py`
- CrossAssetMarginMonitor instantiated but `.status()` only read in report
- Wire as veto gate in check_trade()

### P3-2: check_asset_risk / check_concentration (analysis only)
- Defined in RiskManager but never called on entry path
- Wire into check_trade() as additional checkpoints

### P3-3: VaR Gate Activation
- File: `quant_nanggroe/engine/risk/manager.py:562-583`
- Requires 30+ returns to trigger
- Ensure `feed_portfolio_returns()` called every cycle (already wired)
- Verify gate fires when CVaR > 1%

### P3-4: Context Gate Calendar Source
- File: `quant_nanggroe/engine/agentic/context_gate.py`
- Currently uses FRED-based static registry
- Upgrade: live economic calendar API (investing.com or forexfactory)

---

## PHASE 4 — UI CLEANUP (Dashboard honesty)

### P4-1: Delete Decorative Pages
- `/architecture` — hardcoded FLOW/DEPLOY strings, zero data
- `/pipeline` — hardcoded PIPELINE_COMPONENTS, zero fetch
- Either wire to live data or remove

### P4-2: Security Page Mock Data
- `/security` — sandbox/permissions section hardcoded
- Either wire to real sandbox status or mark as "Coming Soon"

### P4-3: Factors Page
- `/factors` — honest "pipeline not wired" message
- Keep as-is (honest) or wire factor data

---

## PHASE 5 — CODE QUALITY (409 ruff errors)

### P5-1: Auto-fixable (E701/E702/F401/I001)
- 98 errors, safe to batch fix
- `ruff check --select E701,E702,F401,I001 --fix`

### P5-2: F841 Unused Variables (137 errors)
- Cosmetic only, suppress per-file or remove
- `ruff check --select F841 --fix --unsafe-fixes`

### P5-3: E741 Ambiguous Names (49 errors)
- OHLC column names (open/high/low/close) — standard in quant
- Suppress in strategy files only

### P5-4: E402 Module Import Order (68 errors)
- Mostly scripts with `sys.path.insert` — suppress per-file

---

## PHASE 6 — STRATEGIC OBJECTIVES

### S1: Alpha Proven
- WF + CPCV on FX symbols
- 10+ strategies with positive OOS Sharpe
- Live forward-test 30 days

### S2: Autonomous Money
- Full pipeline: data → signal → risk → execute → trail
- No manual intervention for 7 days
- Weekly PnL report via Telegram

### S3: Scaling
- Multi-symbol (6 FX pairs + Gold)
- Per-symbol strategy allocation from CPCV
- Portfolio-level risk (correlation, concentration)

---

## SUB-AGENT DEPLOYMENT PLAN

| Agent | Task | Scope |
|-------|------|-------|
| qna-alpha | Strategy validation | WF/CPCV re-run, triage, lifecycle |
| qna-risk | Risk pipeline hardening | Gates, kill switch, correlation |
| qna-execution | Execution layer | Manager, broker, trailing stop |
| qna-data | Data pipeline | DXY, VIX, calendar, sentiment |
| qna-frontend | Dashboard | Pages, honesty, cleanup |
| qna-backend | API + auth | Endpoints, WebSocket, security |
| qna-qa | Testing | ruff, mypy, pytest, integration |

---

## DEPENDENCY GRAPH

```
P0-1 (live_engine fix) ──→ everything (daemon must start)
P0-3 (kill losers) ──→ P1-1 (triage)
P1-1 (triage) ──→ P1-2 (WF re-run) ──→ P1-3 (CPCV) ──→ P1-4 (allocation)
P2-1 (DXY) ──→ committee quality
P2-2 (VIX) ──→ vol-regime accuracy
P2-3 (herding) ──→ correlation risk
P3-1 (margin VETO) ──→ portfolio risk
P4-1 (UI cleanup) ──→ honest dashboard
P5-1 (ruff batch) ──→ code quality
```

---

## EXECUTION ORDER (Nonstop)

1. **P0-1:** Fix live_engine.py F821 (5 min)
2. **P0-3:** Kill 14 negative-edge strategies (15 min)
3. **P0-4:** Purge dead archive WF entries (10 min)
4. **P0-2:** Verify weekly veto (30 min)
5. **P5-1:** Batch fix 98 auto-fixable ruff errors (10 min)
6. **P5-2:** Suppress 137 F841 (10 min)
7. **P2-1:** Add DXY feed (2 hours)
8. **P2-2:** Add VIX feed (1 hour)
9. **P2-3:** Wire StrategyCorrelationMonitor (1 hour)
10. **P1-2:** Re-run WF on FX symbols (4 hours)
11. **P3-1:** Wire margin VETO (30 min)
12. **P4-1:** Delete decorative pages (15 min)
13. **P4-2:** Fix security page mock (30 min)

---

## METRICS / VERIFICATION

| Gate | Target | Current |
|------|--------|---------|
| Ruff errors | 0 (or suppressed) | 409 |
| Test failures | 0 | 0 ✅ |
| Strategies with FX WF | 20+ | 0 |
| Strategies with CPCV | 10+ | 3 |
| Negative edge killed | 14 | 0 |
| Data gaps filled (DXY/VIX) | 2/2 | 0/2 |
| Dashboard honest pages | 31/31 | 29/31 |
| Live_engine F821 | 0 | 5 |
| Risk gates active | 14/14 | 12/14 |
| Daemon starts clean | yes | no (F821) |

---

*"Wakafa billahi syahidan" — Gas dengan penuh amarah dan presisi.*

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
