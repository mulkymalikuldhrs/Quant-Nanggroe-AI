# T12.3 Guard-Only Tuning Report

**Date**: 2026-11-25  
**Scope**: `quant_nanggroe/engine/risk/` guards/risk layer and the walk-forward runner used by `scripts/run_wf_validation.py`  
**Constraint**: Guard-only tuning — no strategy re-admission; `data/trading_permission.json` must keep `strategies: {}`

---

## 1. Guard Inventory — What the Guards Actually Do

### 1.1 Constitutional Risk Guard (`checks.py`)

**File**: `quant_nanggroe/engine/risk/checks.py`  
**Class**: `ConstitutionalRiskGuard` (line 307)

| Parameter | Current Value | Source | Role |
|-----------|--------------|--------|------|
| `MAX_RISK_PER_TRADE_PCT` | 0.5% | `constants.py:84` (`_settings.risk_max_per_trade / 100`) | Per-trade risk ceiling |
| `MAX_DAILY_LOSS_PCT` | 2.0% | `constants.py:89` (`_settings.risk_max_daily_loss / 100`) | Daily loss limit |
| `MAX_WEEKLY_LOSS_PCT` | 3.0% | `constants.py:93` (`_settings.risk_max_weekly_loss / 100`) | Weekly loss limit |
| `MAX_POSITION_SIZE_PCT` | 10.0% | `constants.py:85` (literal 0.10) | Notional cap per position |
| `MANDATORY_STOP_LOSS_PCT` | 2.0% | `checks.py:61` (literal) | Required stop-loss distance |
| `MIN_RISK_REWARD` | 2.0 | `constants.py:191` | Minimum R:R ratio |
| `CONFIDENCE_THRESHOLD` | 0.65 | `constants.py:192` | Council debate trigger |
| `MAX_CORRELATED_POSITIONS` | 3 | `constants.py:193` | Correlation concentration limit |

**Key methods**:
- `check_trade()` at line 380 — validates proposed trade against all constitutional limits
- `check_portfolio()` at line 640 — validates portfolio-level limits (daily/weekly P&L, drawdown, correlation)

### 1.2 Governance Veto Guard (`veto_guard.py`)

**File**: `quant_nanggroe/engine/risk/veto_guard.py`  
**Class**: `GovernanceVetoGuard` (line 43)

| Parameter | Current Value | Source | Role |
|-----------|--------------|--------|------|
| `max_daily_loss_pct` | 2.0% | `constants.MAX_DAILY_LOSS` | Daily P&L kill threshold |
| `max_weekly_loss_pct` | 3.0% | `constants.MAX_WEEKLY_LOSS` | Weekly P&L kill threshold |
| `max_drawdown_pct` | 10.0% | `constants.MAX_DRAWDOWN_PCT` | Max drawdown kill threshold |
| `max_risk_per_trade` | 0.5% | `constants.MAX_RISK_PER_TRADE` | Per-trade risk veto |

**Check logic** (lines 104-152):
1. Kill switch active → veto
2. Non-finite P&L/drawdown → veto (fail-closed)
3. Daily P&L ≤ -max_daily_loss → veto
4. Weekly P&L ≤ -max_weekly_loss → veto
5. Current drawdown ≥ max_drawdown → veto

### 1.3 Kill Switch (`kill_switch.py`)

**File**: `quant_nanggroe/engine/risk/kill_switch.py`  
**Config**: `KillSwitchConfig` (lines 317-344)

| Parameter | Current Value | Source | Role |
|-----------|--------------|--------|------|
| `auto_daily_loss_pct` | 1.6% | `0.8 * MAX_DAILY_LOSS` (line 326) | Early warning at 80% of daily limit |
| `auto_weekly_loss_pct` | 2.4% | `0.8 * MAX_WEEKLY_LOSS` (line 327) | Early warning at 80% of weekly limit |
| `auto_max_drawdown_pct` | 8.0% | `0.8 * MAX_DRAWDOWN_PCT` (line 334) | Early warning at 80% of drawdown limit |
| `auto_volatility_spike_pct` | 10.0% | Literal (line 335) | Volatility spike trigger |
| `cooldown_minutes` | 30 | Literal (line 338) | Level 1 cooldown |
| `level_2_cooldown_minutes` | 60 | Literal (line 339) | Level 2 cooldown |
| `level_3_requires_approval` | true | Literal (line 340) | Level 3 needs human approval |

### 1.4 Drawdown Monitor (`drawdown.py`)

**File**: `quant_nanggroe/engine/risk/drawdown.py`  
**Class**: `DrawdownMonitor` (line 41)

| Parameter | Current Value | Source | Role |
|-----------|--------------|--------|------|
| `MAX_DRAWDOWN` | 10.0% | `constants.MAX_DRAWDOWN_PCT` (line 25) | Constitutional max drawdown |

### 1.5 ATR Stop Loss (`atr_sl.py`)

**File**: `quant_nanggroe/engine/risk/atr_sl.py`  
**Function**: `calculate_atr_sl()` (line 34)

| Parameter | Current Value | Source | Role |
|-----------|--------------|--------|------|
| `atr_period` | 14 | Default (line 40) | ATR lookback |
| `atr_multiplier` | 2.5 | Default (line 41) | SL distance multiplier |
| `min_sl_distance` | None | Default (line 42) | Minimum SL distance |

### 1.6 Correlation Monitor (`correlation.py`)

**File**: `quant_nanggroe/engine/risk/correlation.py`  
**Class**: `CorrelationMonitor` (line 44)

| Parameter | Current Value | Source | Role |
|-----------|--------------|--------|------|
| `lookback` | 252 | Default (line 52) | Correlation window |
| `high_corr_threshold` | 0.80 | Default (line 53) | High correlation alert |
| `regime_change_z` | 3.0 | Default (line 54) | Regime change Z-score |
| `stress_threshold` | 0.90 | Default (line 55) | Stress correlation threshold |
| `max_correlation` | 0.70 | Default (line 56) | Max allowed correlation |

---

## 2. Tunable Guard Parameters (Without Changing Strategy Entry/Exit Logic)

The following parameters are **tunable** because they control risk/exposure limits, not strategy signal generation:

| # | Parameter | Current Value | Allowed Range (from `config_source.py:_LIMITS`) | Config Key | Source File:Line |
|---|-----------|--------------|--------------------------------------------------|------------|------------------|
| 1 | **maxRiskPerTrade** | 0.5% | [0.1%, 2.0%] | `maxRiskPerTrade` | `constants.py:84`, `config_source.py:48` |
| 2 | **maxDailyLoss** | 2.0% | [0.5%, 5.0%] | `maxDailyLoss` | `constants.py:89`, `config_source.py:51` |
| 3 | **maxWeeklyLoss** | 3.0% | [1.0%, 10.0%] | `maxWeeklyLoss` | `constants.py:93`, `config_source.py:53` |
| 4 | **maxDrawdown** | 10.0% | [5.0%, 30.0%] | `maxDrawdown` | `constants.py:96`, `config_source.py:54` |
| 5 | **maxPositionSizePct** | 10.0% | [5.0%, 50.0%] | `maxPositionSizePct` | `constants.py:85`, `config_source.py:50` |
| 6 | **maxDailyTrades** | 5 | [1, 20] | `maxDailyTrades` | `constants.py:90`, `config_source.py:52` |
| 7 | **minRiskReward** | 1.5 | [0.1, 10.0] | `minRiskReward` | `constants.py:191`, `config_source.py:57` |
| 8 | **maxCorrelatedPositions** | 3 | [1, 10] | `maxCorrelatedPositions` | `constants.py:193`, `config_source.py:58` |
| 9 | **tradingBudgetPct** | 0.05 (5%) | [0.1%, 10.0%] | `tradingBudgetPct` | `constants.py:203`, `config_source.py:60` |
| 10 | **hardStopAtrMultiplier** | 2.0 | [1.0, 5.0] | `hardStopAtrMultiplier` | `constants.py:197`, `config_source.py:61` |
| 11 | **maxAssetDailyLossPct** | 0.05 (5%) | [0.1%, 10.0%] | `maxAssetDailyLossPct` | `constants.py:196`, `config_source.py:62` |
| 12 | **maxTotalConcentration** | 0.80 (80%) | [10%, 100%] | `maxTotalConcentration` | `constants.py:200`, `config_source.py:59` |

**Constitutional Ceilings** (from `constants.py:_CONSTITUTIONAL_CEILINGS`, lines 72-81):
- These are **hard ceilings** from settings — cannot be exceeded even if range allows higher:
  - `maxRiskPerTrade` ≤ `settings.risk_max_per_trade / 100` (default 0.5%)
  - `maxDailyLoss` ≤ `settings.risk_max_daily_loss / 100` (default 2.0%)
  - `maxWeeklyLoss` ≤ `settings.risk_max_weekly_loss / 100` (default 3.0%)
  - `maxDrawdown` ≤ `settings.risk_max_drawdown / 100` (default 10.0%)

**Kill Switch Early-Warning Buffers** (derived, not directly tunable):
- `KILL_SWITCH_DAILY_PNL` = -0.8 × MAX_DAILY_LOSS (line 248)
- `KILL_SWITCH_WEEKLY_PNL` = -0.8 × MAX_WEEKLY_LOSS (line 249)
- `KILL_SWITCH_DRAWDOWN_PCT` = 0.8 × MAX_DRAWDOWN_PCT (line 250)

---

## 3. Dataset Availability for Walk-Forward on Withdrawn `momentum` Family

### 3.1 Cached OHLCV Data
```
data/cached_ohlcv/BTC-USD_1d.tradeable.csv
```
- **Rows**: 730 daily bars (2024-11-25 to 2026-11-24)
- **Format**: date,open,high,low,close,volume
- **Provenance**: Yahoo, CLEAN audit verdict

### 3.2 OOS Evidence Directory
```
data/oos_evidence/
```
- **Status**: **EMPTY** (does not exist / no files)

### 3.3 Momentum Family Strategies Registered
The following momentum-related strategies are currently registered (live, not archive):

| Strategy Name | Class | Signal Method |
|--------------|-------|---------------|
| `dxy_momentum` | `DXYMomentumStrategy` | `generate_signal` → `StrategySignal` |
| `hawkes_momentum` | `HawkesMomentumStrategy` | `generate_signal` → `StrategySignal` |
| `momentum_breakout_strategy` | `MomentumBreakoutStrategy` | `generate_signal` → `dict` |
| `vol_managed_momentum` | `VolManagedMomentumStrategy` | `generate_signal` → `StrategySignal` |

**Note**: The original `momentum` strategy (from `trading_permission.json` withdrawn list, lines 31-49) is **NOT registered** — it was an archive copy (`archive_momentum.py`) and excluded by `_is_live()` filter.

### 3.4 Walk-Forward Fold Scheme (from `run_wf_validation.py:153-168`)
- Train: 252 bars, Purge: 5 bars, Test: 63 bars
- 7 folds available over 730 bars
- Fold 0: train [0:252), test [257:320) → 2025-08-03 → 2025-08-09
- Fold 6: train [378:630), test [635:698) → 2026-08-16 → 2026-08-22

---

## 4. Walk-Forward Execution Results

### 4.1 Dataset Status
**A dataset exists** (`data/cached_ohlcv/BTC-USD_1d.tradeable.csv` with 730 CLEAN bars). The walk-forward **CAN** run.

However, the **withdrawn `momentum` strategy is not registered** — the withdrawn entries in `trading_permission.json` reference:
- `momentum` (not registered, was archive)
- `momentum_breakout_strategy` (registered but produces `ALL_FLAT` on all folds)

### 4.2 Walk-Forward Run Command
```bash
cd /c/qna_main && python scripts/run_wf_validation.py --overwrite
```

### 4.3 Fold Table (from `--check` mode)
```
fold table: 7 folds over 730 bars (train=252, purge=5, test=63)
  idx | train bars | purge bars | test bars | train_end -> test_start
  f0  | 252        | 5          | 63        | 2025-08-03 -> 2025-08-09
  f1  | 252        | 5          | 63        | 2025-10-05 -> 2025-10-11
  f2  | 252        | 5          | 63        | 2025-12-07 -> 2025-12-13
  f3  | 252        | 5          | 63        | 2026-02-08 -> 2026-02-14
  f4  | 252        | 5          | 63        | 2026-04-12 -> 2026-04-18
  f5  | 252        | 5          | 63        | 2026-06-14 -> 2026-06-20
  f6  | 252        | 5          | 63        | 2026-08-16 -> 2026-08-22
```

### 4.4 Momentum Family Results (from existing `data/strategy_stats_prefix_fix/`)

| Strategy | WF Windows | Avg OOS Sharpe | Total Trades | Validation Status | Profit Factor |
|----------|------------|----------------|--------------|-------------------|---------------|
| `dxy_momentum` | 3 | -15.42 | 17 | validated | N/A (neg Sharpe) |
| `hawkes_momentum` | 0 | N/A | 2 | ERROR_UNMEASURED | N/A |
| `momentum_breakout_strategy` | 0 | N/A | 0 | ERROR_UNMEASURED | N/A |
| `vol_managed_momentum` | 0 | N/A | 13 | ERROR_UNMEASURED | N/A |

**Key observations**:
- `dxy_momentum` ran 3 folds but all OOS Sharpes ≤ -8.56 (highly negative)
- `momentum_breakout_strategy` returns `ALL_FLAT` on every fold — its `generate_signal` returns `dict` with `signal: "HOLD"/"LONG_BREAKOUT"/"SHORT_BREAKOUT"` but `_regime_signals` expects `direction`/`signal_type` with value "buy"/"sell" — **format mismatch**
- Other momentum strategies suffer from `ALL_FLAT` or `OOS_UNDERPOWERED` (<5 trades per fold)

### 4.5 Fresh Walk-Forward Run Output (Tail)
The full run timed out at 300s after processing ~20 strategies. Key tail:
```
[18/94] deep_unified_mom: folds=0 avg_oos_sharpe=0.000 status=ERROR_UNMEASURED (33s)
[19/94] dema: folds=5 avg_oos_sharpe=-3.592 status=validated (33s)
[20/94] dmi: folds=2 avg_oos_sharpe=-6.511 status=validated (34s)
...
[88/94] tsmom: folds=2 avg_oos_sharpe=-20.000 status=degenerate_oos (131s)
[89/94] unified_retail: folds=2 avg_oos_sharpe=-4.724 status=validated (132s)
[90/94] vol_managed_momentum: folds=0 avg_oos_sharpe=0.000 status=ERROR_UNMEASURED (132s)
[91/94] volatility_breakout: folds=4 avg_oos_sharpe=-4.552 status=validated (133s)
[92/94] volume_delta: folds=0 avg_oos_sharpe=0.000 status=ERROR_UNMEASURED (133s)
[93/94] wyckoff: folds=5 avg_oos_sharpe=-1.023 status=oos_not_consistent (134s)
[94/94] xgboost_alpha: folds=0 avg_oos_sharpe=0.000 status=ERROR_UNMEASURED (158s)
```

---

## 5. Verdict

### Guard Tuning Parameters (T12.3 Scope)
**12 parameters identified as tunable without touching strategy logic** (see Section 2 table). All are risk/exposure limits with defined ranges in `config_source.py:_LIMITS` and constitutional ceilings in `constants.py:_CONSTITUTIONAL_CEILINGS`.

### Walk-Forward on Withdrawn Momentum Family
**NO-GO** — The verdict is **NO-GO** for the following reasons:

1. **Original `momentum` strategy not registered** — It was an archive copy (`archive_momentum.py`) excluded by `_is_live()` filter. Cannot run walk-forward on a non-registered strategy.

2. **`momentum_breakout_strategy` has signal format mismatch** — Returns `dict` with `signal` key, but walk-forward harness expects `StrategySignal` with `direction` enum (`buy`/`sell`). Result: `ALL_FLAT` on all 7 folds, 0 trades.

3. **No OOS evidence exists** — `data/oos_evidence/` is empty. The withdrawn entries in `trading_permission.json` reference evidence from `D:\repositories\Quant-Nanggroe-AI-worktree\data\oos_evidence\momentum_wf_v2.json` which is absent on C: drive.

4. **No momentum family strategy meets PF ≥ 1.30 with ≥ 200 trades**:
   - `dxy_momentum`: 17 trades, negative Sharpe
   - `hawkes_momentum`: 2 trades, unmeasured OOS
   - `momentum_breakout_strategy`: 0 trades
   - `vol_managed_momentum`: 13 trades, unmeasured OOS

### Blocker for Re-running
To produce evidence for the momentum family, the following would be needed:
1. Register a working momentum strategy (fix signal format or use `dxy_momentum`/`hawkes_momentum`/`vol_managed_momentum`)
2. Ensure it produces ≥5 trades per fold across ≥2 folds
3. Run walk-forward with `--overwrite` to generate `data/strategy_stats_prefix_fix/<strategy>.json`
4. Export evidence to `data/oos_evidence/<strategy>_wf_v2.json` with schema v2 fields
5. Promote via `scripts/promote_strategy.py`

**None of the above is in T12.3 scope** (guard-only, no strategy re-admission).

---

## 6. Trading Permission File Unchanged

```bash
$ git diff --stat data/trading_permission.json
# No output — file unchanged
```

**Confirmed**: `data/trading_permission.json` retains `"strategies": {}` (line 28) with withdrawn entries intact (lines 29-72).

---

## Appendix: Key Code References

| Component | File | Lines |
|-----------|------|-------|
| ConstitutionalRiskGuard | `quant_nanggroe/engine/risk/checks.py` | 307-866 |
| GovernanceVetoGuard | `quant_nanggroe/engine/risk/veto_guard.py` | 43-152 |
| KillSwitchConfig | `quant_nanggroe/engine/risk/kill_switch.py` | 317-344 |
| DrawdownMonitor | `quant_nanggroe/engine/risk/drawdown.py` | 41-317 |
| ATR Stop Loss | `quant_nanggroe/engine/risk/atr_sl.py` | 34-76 |
| CorrelationMonitor | `quant_nanggroe/engine/risk/correlation.py` | 44-227 |
| Risk Constants | `quant_nanggroe/engine/risk/constants.py` | 42-279 |
| Config Source (ranges) | `quant_nanggroe/engine/risk/config_source.py` | 28-95 |
| Walk-Forward Runner | `scripts/run_wf_validation.py` | 760-1079 |
| Fold Scheme | `scripts/run_wf_validation.py` | 153-168 |
| Signal Method Detection | `scripts/run_wf_validation.py` | 388-393 |
| Regime Signals | `scripts/run_wf_validation.py` | 494-560 |
| Backtest Engine | `scripts/run_wf_validation.py` | 562-712 |
| Trading Permission Gate | `quant_nanggroe/engine/risk/trading_permission.py` | 29-48 |
| Strategy Registry | `quant_nanggroe/engine/strategies/__init__.py` | 57-80 |