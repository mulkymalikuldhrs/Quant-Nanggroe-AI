ARCHIVED 2026-11-24 — superseded by TRUTH.md

# Portfolio Allocation Recommendation — QNA Live Trading

> **Status:** Recommendation only — live trading requires MT5 identity resolution.
> See `TRUTH.md` capital verdict and `README.md` §Capital gate.

> **CORRECTION 2026-10-28 — the gate-status table below is 2026-10-19 history.**
> The four strategies it credits (`QuantmuseMomentumStrategy`,
> `hedge_fund_stat_arb`, `cci`, `probability_distribution`) were invalidated by
> the 2026-10-23 audit and removed from `data/trading_permission.json` by
> decision D1. **Admitted as of 2026-10-26: 1 strategy — `momentum`**, PF 1.530
> over 453 trades, v2 walk-forward evidence. The measured gate status is
> **1 strategy admitted, PF 1.530 / 453 trades — PASS on that one name only**;
> every other name in this file is denied `STRATEGY_NOT_IN_EVIDENCE`. The
> allocation recommendation itself is unchanged in form but now applies to one
> strategy instead of four, and the `cci` redundancy finding below is moot —
> `cci` is not admitted at all.

**Date:** 2026-10-19 · **Target asset:** BTC-USD (1d) · **Capital base:** $10,000 (STARTING_CAPITAL)

---

## 1. Gate status

| Gate | Required | Measured | Verdict |
|---|---|---|---|
| OOS profit factor | ≥ 1.30 (net) | 1.331 – 1.676 (4 strategies) | **PASS** |
| OOS trade count | ≥ 200 | 240 – 261 (4 strategies) | **PASS** |
| Strategies admitted | ≥ 1 | 4 | **PASS** |
| Kill switch | inactive | `level:0, is_active:false` | **PASS** |
| MT5 account identity | resolved | UNRESOLVED (`-10003`) | **BLOCKED** |
| Session gate | open (weekdays) | Weekend / no terminal | **BLOCKED** |

**All measurement gates PASS.** Real capital deployment is blocked solely by
MT5 account identity resolution — enforced fail-closed in code, not by policy.

---

## 2. Strategy exclusion: `cci`

**`cci` is redundant with `hedge_fund_stat_arb`.** Both strategies:

- Share identical parameters: CCI(5, overbought=28, oversold=-28, neutral=10)
- Share identical execution model: Valetax (commission 3e-05, slippage 1.0 bps)
- Share identical trade count: 240
- Share identical net P&L: $67,092.81
- Share identical win rate: 51.25%
- Share identical OOS profit factor: 1.330889 – 1.331

The only difference is the strategy name. Running both would double the CCI
exposure without adding diversification. **Recommendation: exclude `cci` from
the active portfolio.**

---

## 3. Recommended allocation (3 active strategies)

Allocation is weighted by Profit Factor, with the highest-PF strategy receiving
the largest allocation. Weights are normalized after excluding `cci`.

| Strategy | PF | Raw weight | Normalized | Allocation | Rationale |
|---|---|---|---|---|---|
| **QuantmuseMomentumStrategy** | 1.676 | 40.0% | 40.0% | 40% | Highest PF — momentum leader |
| **hedge_fund_stat_arb** | 1.331 | 30.0% | 30.0% (target) | 30% | CCI regime stat-arb |
| **probability_distribution** | 1.320 | 30.0% | 30.0% (target) | 30% | z-score mean-reversion |
| ~~cci~~ (excluded) | 1.331 | — | — | 0% | Redundant with hedge_fund_stat_arb |
| **Total** | — | — | — | **100%** | |

### Rationale

1. **QuantmuseMomentumStrategy (40%):** PF 1.676 is the highest by a wide margin
   (26% above the next strategy). Momentum strategies tend to dominate in strong
   trends, so overweighting is justified.

2. **hedge_fund_stat_arb (30%):** PF 1.331, 240 trades, 51.25% win rate. Provides
   diversification as a counter-cyclical/stat-arb leg against momentum.

3. **probability_distribution (30%):** PF 1.320, 257 trades, 54.1% win rate (highest
   win rate). z-score mean-reversion complements momentum.

This 40/30/30 split provides:
- **Diversification:** momentum + stat-arb + mean-reversion
- **Risk balance:** weighted by demonstrated edge (PF), not equal-weight
- **Concentration control:** no single strategy exceeds 40%

---

## 4. Risk alignment to constants

Per-trade risk budget from `quant_nanggre/engine/risk/constants.py`:

| Constant | Value | Tier |
|---|---|---|
| `MAX_RISK_PER_TRADE` | 0.5% of capital | TIER 1 (constitutional) |
| `MAX_DAILY_LOSS` | 2.0% of capital | TIER 1 (constitutional) |
| `MAX_WEEKLY_LOSS` | 3.0% of capital | TIER 1 (constitutional) |
| `MAX_DRAWDOWN_PCT` | 10.0% of capital | TIER 1 (constitutional) |
| `MAX_DAILY_TRADES` | 5 trades/day | TIER 2 (runtime-editable) |
| `MAX_POSITION_SIZE_PCT` | 10% notional | TIER 2 |
| `MAX_LEVERAGE` | 3.0x | TIER 2 |
| `MIN_RISK_REWARD` | 2.0 (1:2 min R:R) | TIER 3 |
| `MAX_CORRELATED_POSITIONS` | 3 | TIER 3 |
| `MAX_TOTAL_CONCENTRATION` | 80% | TIER 3 |

### Kill switch thresholds (80% of constitutional limits)

| Threshold | Triggers at | Buffer |
|---|---|---|
| Daily P&L | -1.6% loss | 0.4% below 2.0% MAX_DAILY_LOSS |
| Weekly P&L | -2.4% loss | 0.6% below 3.0% MAX_WEEKLY_LOSS |
| Drawdown | 8.0% | 2.0% below 10.0% MAX_DRAWDOWN_PCT |

---

## 5. Live readiness checklist

| # | Check | Status | Evidence / Notes |
|---|---|---|---|
| 1 | 4 strategies pass OOS gate (PF ≥ 1.30, trades ≥ 200, net) | ✅ PASS | `data/trading_permission.json` |
| 2 | Kill switch inactive | ✅ PASS | `data/kill_switch_state.json`: `level:0, is_active:false` |
| 3 | Trading permission enforced fail-closed | ✅ PASS | `trading_permission.py` — deny-by-default |
| 4 | Risk constants loaded from `constants.py` | ✅ PASS | TIER 1/2/3 documented above |
| 5 | Portfolio attribution fixed | ✅ PASS | `journal_sync.py` — comment-based attribution, no 888888 fallback |
| 6 | Account policy enforced | ✅ PASS | `account_policy.py` — 214157 + fundedelite denied |
| 7 | Session gate (weekend close) | ❌ BLOCKED | `MarketType.CRYPTO` sets `weekends=True` — see `README.md` §Prop-firm |
| 8 | MT5 account identity resolved | ❌ BLOCKED | `live_mode_guard.py` — `QNA_EXPECTED_ACCOUNT` not connected |
| 9 | Kill switch flatten on session close | ⚠️ PARTIAL | Implemented but cannot fire if broker unreachable (`positions_open` stays `None`) |
| 10 | Live readiness UTC deadline | ⏳ MONDAY 22:00 UTC | Next trading window after identity resolution |

---

## 6. Activation sequence

Once MT5 account identity resolves (the sole remaining blocker):

1. Confirm `data/kill_switch_state.json` reads `level:0, is_active:false`
2. Confirm `LiveModeGuard` passes account identity check
3. Confirm `MarketType` session gate allows trading (weekday, not within 30 min of 21:00 UTC close)
4. Deploy with `40/30/30` allocation across the 3 active strategies
5. Monitor: kill switch daily P&L (-1.6% trigger), weekly P&L (-2.4%), drawdown (8.0%)
6. Max `MAX_DAILY_TRADES=5` per day enforced by risk manager

---

## 7. Disclaimer

This document is a **recommendation** based on measured OOS evidence. It does not
override the fail-closed trading permission gate or the MT5 identity block. Real
capital deployment requires explicit human operator confirmation and a successful
`LiveModeGuard` check. See `CANONICAL.md` §3 for policy.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
