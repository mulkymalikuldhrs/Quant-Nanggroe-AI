# Registry-wide backtest and walk-forward — 2026-12-02

**Verdict: no strategy is capital-admissible. Capital remains NO-GO.** This report is research evidence, not a promotion, validation-for-live, or trading recommendation.

- Branch: `reconstruct_rust`
- HEAD during runs: `85f2a8f212530d7ef533ac2a8c1e04f801488bfd`
- Date: 2026-12-02 (runs generated 2026-12-01 23:09–23:33 UTC)
- Registered strategies (canonical `quant_nanggroe.engine.registry`): **99**
- Backtest gate: **27/99 pass the script's gate**, but that gate is not the admission gate.
- Admission-aligned walk-forward: **94 measured**, **0/94 pass the capital gate** (`PF >= 1.30` on `>= 200` OOS trades).
- Best measured PF: `kmeans_regime` **1.4246 on 58 OOS trades** — fails the 200-trade minimum.
- `hedge_fund_stat_arb`: PF **1.2186 on 54 OOS trades** — fails both clauses.
- Highest OOS trade count: `probability_distribution` **76** — still below 200, and its folds are not sign-consistent.

No threshold, permission, ledger, kill-switch, or `CANONICAL.md` value was changed. No promotion was made. Nothing was pushed.

## 1. Commands and results

### 1.1 Registry-wide backtest gate

```text
PYTHONPATH= .venv/Scripts/python.exe scripts/backtest_gate_all.py \
  --budget 7200 --interval 15m --period 60d --per 25
```

- Exit code: **0**
- Wall time: **899.9 s**
- Registered/evaluated: **99/99**
- Statuses: **55 `ok`**, **44 `no_trades`**, **0 instantiate errors**
- Gate: `Sharpe > 0.5` AND `return > 0%` AND `max drawdown > -25%`
- Passing: **27/99**
- Artifact: `results/gate_status.json`
- This is a 5-contiguous-segment equity split, **not** an IS/OOS walk-forward, and it applies **no commissions, spread, slippage, or swap**. It is a screen, not admission evidence.

### 1.2 Batch walk-forward (Sharpe/decay screen)

```text
PYTHONPATH= .venv/Scripts/python.exe - <<'PY'
from scripts.walkforward_runner import run_walkforward_campaign
res = run_walkforward_campaign(synthetic=False, max_strategies=None)
# stamped generated_at_utc + git_head, written to
# results/walkforward_all_20261202.json
PY
```

- Exit code: **0**
- Wall time: **387.3 s**
- Strategies: **96**; windows: **4**
- Evidence: **MEASURED**
- Data: `data/cached_ohlcv/BTC-USD_1h.tradeable.csv`, **17,317 bars** (the largest cache)
- Artifacts: `results/walkforward_all_20261202.json`, `results/walkforward_all_20261202.log`
- Positive average test Sharpe: **21/96**; best `multi_timeframe` and `tsmom` at **0.4083**.
- `market_profile` and `volume_delta`: **0 windows**.
- Not measured by this runner: profit factor, net OOS trade count, commissions beyond a 1 bp round-trip assumption.

### 1.3 Admission-aligned walk-forward (PF and trade count)

```text
WF_STATS_DIR=data/strategy_stats_prefix_fix_20261202 \
WF_REGISTRY_PATH=data/walk_forward_registry_prefix_fix_20261202.json \
PYTHONPATH= .venv/Scripts/python.exe scripts/run_wf_validation.py
```

- Exit code: **0**
- Wall time: **445 s**
- Strategies written: **94**
- Data: `data/cached_ohlcv/BTC-USD_1d.tradeable.csv`
  - **730 daily bars**, audit verdict **CLEAN**, no redownload
  - SHA-256 `999d7b2bfb6a7e7acd43f53fdf26d11d21995d706b0057fd69d1154ef3206d00`
  - 7-fold scheme where the history allows; train 252 / purge 5 / test 63
- Outputs (gitignored, not versioned):
  - `data/strategy_stats_prefix_fix_20261202/<strategy>.json` (94 files)
  - `data/walk_forward_registry_prefix_fix_20261202.json`

**Capital gate result: 0/94 pass.**

| Gate clause | Pass count |
|---|---:|
| PF >= 1.30 | 1 |
| OOS trades >= 200 | 0 |
| Both (capital gate) | **0** |

## 2. Backtest gate — all 99 registered strategies

`trades` is the count of non-zero entry signals, not completed round trips. `nan` means the metric could not be computed and must not be read as zero.

| Strategy | Status | Entries | Sharpe | Return % | Max DD % | Gate |
|---|---|---:|---:|---:|---:|---|
| `adaptive_moving_average` | ok | 6 | 6.591 | 6.77 | -1.25 | PASS |
| `adx` | ok | 4031 | 3.526 | 4.28 | -1.54 | PASS |
| `algebra` | ok | 19 | 1.538 | 2.04 | -2.13 | PASS |
| `alternative_data` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `amdx` | ok | 716 | -4.533 | -5.16 | -3.02 | fail |
| `amihud_reversal` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `animus` | ok | 551 | 2.727 | 2.0 | -1.07 | PASS |
| `aroon` | ok | 3642 | 0.103 | -0.27 | -2.57 | fail |
| `atr_breakout` | ok | 1373 | 3.908 | 4.63 | -1.91 | PASS |
| `attention_factors_stat_arb` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `base_strategy` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `bayesian_ridge` | ok | 1408 | -3.783 | -4.49 | -2.42 | fail |
| `bollinger_squeeze` | ok | 971 | 0.159 | 0.06 | -1.75 | fail |
| `camarilla_pivot` | ok | 1110 | -1.223 | -1.74 | -2.9 | fail |
| `carry_trade` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `cci` | ok | 655 | 2.925 | 3.24 | -1.33 | PASS |
| `choppiness_index` | ok | 1477 | 1.173 | 1.26 | -2.25 | PASS |
| `commodity_trend` | ok | 5561 | -1.01 | -1.24 | -2.67 | fail |
| `cot` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `crypto_funding` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `crypto_specific` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `dark_cloud_cover` | ok | 632 | 6.45 | 6.66 | -1.25 | PASS |
| `dark_pool_flow` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `deep_unified_mom` | ok | 4413 | 2.222 | 2.41 | -2.21 | PASS |
| `dema` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `dhaher_system` | ok | 4541 | 1.368 | 1.52 | -1.41 | PASS |
| `dmi` | ok | 5632 | 1.32 | 2.07 | -1.77 | PASS |
| `doji_pattern` | ok | 1045 | -5.23 | -5.57 | -3.51 | fail |
| `dxy_momentum` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `elder_ray` | ok | 2715 | 3.98 | 4.68 | -2.0 | PASS |
| `elder_triple_screen` | ok | 337 | -3.697 | -4.29 | -2.99 | fail |
| `em_carry` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `ema_adx` | ok | 2733 | -1.757 | -1.71 | -2.04 | fail |
| `engulfing_pattern` | ok | 91 | 0.632 | 0.95 | -2.25 | PASS |
| `entropy` | ok | 30 | 0.774 | 0.21 | -2.19 | PASS |
| `evening_star` | ok | 213 | 6.464 | 6.67 | -1.25 | PASS |
| `ewma_vol` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `factor_model_sdf` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `fibo` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `fibonacci` | ok | 5656 | -2.45 | -2.33 | -2.12 | fail |
| `fibonacci_arc` | ok | 619 | -3.037 | -2.91 | -2.21 | fail |
| `fibonacci_extension` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `fibonacci_fan` | ok | 619 | -4.003 | -4.17 | -2.75 | fail |
| `fibonacci_retracement` | ok | 1047 | -3.796 | -4.31 | -2.8 | fail |
| `fibonacci_time` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `freqtrade_adapter` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `fundamental` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `garch_vol` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `gold_inflation` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `half_life_mean_reversion` | ok | 892 | -0.879 | -0.28 | -2.27 | fail |
| `hammer_pattern` | ok | 94 | -6.622 | -6.81 | -2.5 | fail |
| `harami_pattern` | ok | 274 | -6.467 | -6.7 | -2.51 | fail |
| `hawkes_momentum` | ok | 771 | 0.713 | 0.13 | -2.4 | PASS |
| `hedge_fund_stat_arb` | ok | 1055 | -4.089 | nan | nan | fail |
| `hull_ma` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `hurst_exponent` | ok | 141 | 4.452 | 4.69 | -1.3 | PASS |
| `ichimoku_cloud` | ok | 4649 | 1.005 | 1.26 | -1.73 | PASS |
| `ict_ote` | ok | 1702 | -1.506 | -2.02 | -3.57 | fail |
| `ict_strategy` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `inverted_hammer` | ok | 114 | -6.449 | -6.68 | -2.51 | fail |
| `kalman_filter` | ok | 5641 | 0.03 | 0.08 | -2.33 | fail |
| `kaufman_ama` | ok | 2343 | -4.332 | -4.51 | -2.19 | fail |
| `kelly_optimal` | ok | 348 | -7.027 | -7.19 | -3.0 | fail |
| `keltner_squeeze` | ok | 1992 | 3.354 | 3.96 | -1.43 | PASS |
| `kmeans_regime` | ok | 5596 | -3.737 | -4.18 | -3.09 | fail |
| `kronos` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `kronos_ensemble` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `linear_regression_channel` | ok | 794 | -0.831 | -0.87 | -2.1 | fail |
| `macro_fx` | ok | 4615 | 4.215 | 5.0 | -1.2 | PASS |
| `market_maker` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `market_profile` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `mean_reversion` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `microstructure_alpha` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `momentum_breakout_strategy` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `msnr` | ok | 662 | 3.183 | 2.58 | -0.64 | PASS |
| `msnr_alchemist_pro` | ok | 106 | -0.025 | 0.03 | -0.23 | fail |
| `multi_timeframe` | ok | 4484 | 4.005 | 3.93 | -1.62 | PASS |
| `native_smc` | ok | 1 | 6.573 | 6.64 | -1.25 | PASS |
| `pairs_trade` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `probability_distribution` | ok | 4819 | 0.0 | -0.07 | -2.51 | fail |
| `qlib_adapter` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `quantdinger_adapter` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `quantmuse_adapter` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `quarterly` | ok | 428 | -5.622 | -6.42 | -3.12 | fail |
| `scalping` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `smc` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `stat_arb` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `statistical_arbitrage` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `tradebobby_smc` | ok | 8 | 1.354 | 2.03 | -1.73 | PASS |
| `trend_follow` | ok | 2186 | 0.123 | -0.11 | -1.85 | fail |
| `tsmom` | ok | 5359 | 1.052 | 0.73 | -2.17 | PASS |
| `unified_retail` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `vol_managed_momentum` | ok | 2412 | 1.441 | 0.79 | -2.58 | PASS |
| `volatility_breakout` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `volume_delta` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `wyckoff` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `x_trend_few_shot` | ok | 5632 | 5.639 | 6.72 | -1.32 | PASS |
| `xgboost_alpha` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |
| `xgboost_alpha_ml` | no_trades | null | 0.0 | 0.0 | 0.0 | fail |

### Data provenance and quality (backtest)

- File: `results/eurusd_m15_cache.csv`
- Source: yfinance `EURUSD=X`, interval `15m`, period `60d`
- Bars: **5,665**, `2026-09-09 00:00` → `2026-12-01 23:00`
- Volume zero: **100%** (normal for this Yahoo FX series; volume-based strategies cannot be evaluated on it)
- Flat OHLC bars: **1.06%**
- Missing values: **none**
- No FX/equity intraday cache other than this file; no synthetic data was used.

## 3. Admission-aligned walk-forward — all 94 measured strategies

`validation_status` is the harness's own label. **Do not read `validated` as capital-admissible:** all 20 rows carrying that label have `capital_gate.pass = false`; several have negative PF and negative Sharpe. The authoritative field is `capital_gate.pass`, and it is `FAIL` for every row.

| Strategy | Harness status | OOS PF | OOS trades | Avg OOS Sharpe | Capital gate |
|---|---|---:|---:|---:|---|
| `adaptive_moving_average` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `adx` | validated | 0.3461 | 21 | -8.24 | FAIL |
| `algebra` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `alternative_data` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `amdx` | validated | 0.6679 | 35 | -3.9206 | FAIL |
| `amihud_reversal` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `animus` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `aroon` | oos_not_consistent | null | 31 | null | FAIL |
| `atr_breakout` | degenerate_oos | null | 6 | null | FAIL |
| `attention_factors_stat_arb` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `bayesian_ridge` | validated | 0.3093 | 13 | -9.8916 | FAIL |
| `bollinger_squeeze` | insufficient_trades_per_fold | null | 0 | null | FAIL |
| `camarilla_pivot` | validated | 0.6743 | 11 | -3.241 | FAIL |
| `carry_trade` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `cci` | oos_not_consistent | null | 31 | null | FAIL |
| `choppiness_index` | insufficient_trades_per_fold | null | 0 | null | FAIL |
| `commodity_trend` | validated | 0.678 | 25 | -4.0124 | FAIL |
| `cot` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `crypto_funding` | validated | 0.3684 | 36 | -11.3677 | FAIL |
| `crypto_specific` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `dark_cloud_cover` | ERROR_UNMEASURED | null | 6 | null | FAIL |
| `dark_pool_flow` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `deep_unified_mom` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `dema` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `dhaher_system` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `dmi` | validated | 0.608 | 51 | -4.464 | FAIL |
| `doji_pattern` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `dxy_momentum` | validated | 0.11 | 26 | -15.4186 | FAIL |
| `elder_ray` | validated | 0.5655 | 20 | -4.8065 | FAIL |
| `elder_triple_screen` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `em_carry` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `ema_adx` | validated | 0.4555 | 22 | -11.4688 | FAIL |
| `engulfing_pattern` | ERROR_UNMEASURED | null | 7 | null | FAIL |
| `entropy` | ERROR_UNMEASURED | null | 6 | null | FAIL |
| `evening_star` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `ewma_vol` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `factor_model_sdf` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `fibo` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `fibonacci` | degenerate_oos | null | 5 | null | FAIL |
| `fibonacci_arc` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `fibonacci_extension` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `fibonacci_fan` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `fibonacci_retracement` | ERROR_UNMEASURED | null | 5 | null | FAIL |
| `fibonacci_time` | validated | 0.7784 | 54 | -3.9305 | FAIL |
| `fundamental` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `garch_vol` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `gold_inflation` | validated | 0.1821 | 19 | -13.7879 | FAIL |
| `half_life_mean_reversion` | insufficient_trades_per_fold | null | 5 | null | FAIL |
| `hammer_pattern` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `harami_pattern` | insufficient_trades_per_fold | null | 0 | null | FAIL |
| `hawkes_momentum` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `hedge_fund_stat_arb` | validated | 1.2186 | 54 | 1.2709 | FAIL |
| `hull_ma` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `hurst_exponent` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `ichimoku_cloud` | validated | 0.6409 | 11 | -8.4917 | FAIL |
| `ict_ote` | validated | 0.8485 | 26 | -3.0313 | FAIL |
| `ict_strategy` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `inverted_hammer` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `kalman_filter` | validated | 0.8021 | 63 | -3.7181 | FAIL |
| `kaufman_ama` | validated | 0.5901 | 47 | -7.0073 | FAIL |
| `kelly_optimal` | oos_not_consistent | null | 23 | null | FAIL |
| `keltner_squeeze` | degenerate_oos | null | 5 | null | FAIL |
| `kmeans_regime` | validated | 1.4246 | 58 | 0.5013 | FAIL |
| `linear_regression_channel` | insufficient_trades_per_fold | null | 6 | null | FAIL |
| `macro_fx` | validated | 0.5287 | 34 | -7.7135 | FAIL |
| `market_maker` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `market_profile` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `mean_reversion` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `microstructure_alpha` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `momentum_breakout_strategy` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `msnr` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `msnr_alchemist_pro` | ERROR_UNMEASURED | null | 7 | null | FAIL |
| `multi_timeframe` | validated | 0.1698 | 11 | -13.3859 | FAIL |
| `native_smc` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `pairs_trade` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `probability_distribution` | oos_not_consistent | null | 76 | null | FAIL |
| `qlib_adapter` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `quantdinger_adapter` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `quantmuse_adapter` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `quarterly` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `scalping` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `smc` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `stat_arb` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `statistical_arbitrage` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `tradebobby_smc` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `trend_follow` | insufficient_trades_per_fold | null | 7 | null | FAIL |
| `tsmom` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `unified_retail` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `vol_managed_momentum` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `volatility_breakout` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `volume_delta` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `wyckoff` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `x_trend_few_shot` | ERROR_UNMEASURED | null | 0 | null | FAIL |
| `xgboost_alpha` | ERROR_UNMEASURED | null | 0 | null | FAIL |

### Published status counts

| Status | Count |
|---|---:|
| `validated` (OOS-measured, **not** capital-admitted) | 20 |
| `ERROR_UNMEASURED` | 61 |
| `insufficient_trades_per_fold` | 6 |
| `oos_not_consistent` | 4 |
| `degenerate_oos` | 3 |
| **Capital gate pass** | **0** |

Failure causes for the 61 `ERROR_UNMEASURED` records: `ALL_FLAT` 52, `NO_TRADES` 6, `NO_SIGNAL_COLUMN` 3. These are missing-signal or missing-input failures, not measured zero returns.

### Top measured outcomes

| Strategy | PF | OOS trades | Avg OOS Sharpe | Why it fails |
|---|---:|---:|---:|---|
| `kmeans_regime` | 1.4246 | 58 | +0.5013 | 58 < 200 trades |
| `hedge_fund_stat_arb` | 1.2186 | 54 | +1.2709 | PF < 1.30 and 54 < 200 |
| `ict_ote` | 0.8485 | 26 | -3.0313 | PF < 1.30 and 26 < 200 |
| `kalman_filter` | 0.8021 | 63 | -3.7181 | PF < 1.30 and 63 < 200 |
| `fibonacci_time` | 0.7784 | 54 | -3.9305 | PF < 1.30 and 54 < 200 |

## 4. Coverage gaps

- Admission walk-forward covered **94** of **99** registry names. Absent: `base_strategy`, `freqtrade_adapter`, `kronos`, `kronos_ensemble`, `xgboost_alpha_ml`.
  - `kronos` / `kronos_ensemble` are excluded by live-registry filtering.
  - `xgboost_alpha` / `xgboost_alpha_ml` cannot train because `xgboost` is not installed; they produce no trades. This is unmeasured, not zero.
  - `base_strategy` and `freqtrade_adapter` are non-live/base entries.
- Batch walk-forward covered **96** names; `market_profile` and `volume_delta` produced zero windows.
- Every admission walk-forward uses **one BTC-USD daily series** for all strategies, including FX, fundamental, and cross-asset strategies. This is a cross-asset mismatch, not an instrument-specific validation.
- Backtest gate uses **one EURUSD 15m series** for all strategies. Volume-based and multi-asset strategies cannot be validly evaluated on it.
- No strategy was evaluated on its intended instrument, session, cost model, or regime set. Results are screens, not deployable performance.

## 5. Reporting defect in `run_wf_validation.py`

`scripts/run_wf_validation.py` prints:

```text
validated (measured, fail-closed gates all passed): 20
```

That sentence is false for this run. `validation_status = "validated"` means "OOS Sharpe was measured and sign-consistent with enough folds"; it does **not** include the capital gate. All 20 such records have `capital_gate.pass = false`, and most have PF below 1.0. The authoritative admission field is `capital_gate.pass`, which is `false` for 94/94.

The script's own comment at the gate says a strategy "may only be called validated when it clears PF >= 1.30 on >= 200 pooled OOS trades", but the `measured` predicate omits `capital_gate`. This is a reporting defect that can make an operator read "validated" as "admitted". It must be fixed before this status is surfaced in any UI or decision packet. No threshold was changed in this session.

Separately, the backtest's high Sharpes with 1–6 entries (`native_smc` 6.573 on 1 entry, `adaptive_moving_average` 6.591 on 6 entries) are small-sample artifacts of the annualization and 5-segment split, not evidence of edge.

## 6. Evidence index

| Path | Contents | Tracked |
|---|---|---|
| `results/gate_status.json` | 99 backtest rows, 27 pass | gitignored |
| `results/walkforward_all_20261202.json` | 96 batch-WF rows, 4 windows | gitignored |
| `results/walkforward_all_20261202.log` | full batch-WF log | gitignored |
| `data/strategy_stats_prefix_fix_20261202/*.json` | 94 admission-WF records with PF, trades, folds, provenance | gitignored |
| `data/walk_forward_registry_prefix_fix_20261202.json` | 94-entry WF registry | gitignored |
| `plan/reports/BACKTEST_ALL_2026-12-02.md` | this report | committed |

The per-strategy JSON is the primary audit record. This report carries every numeric result needed to reproduce the verdict without relying on the gitignored files.

## 7. Final determination

- **0/99** strategies meet the admission gate. No strategy has both PF >= 1.30 and >= 200 net OOS trades.
- **0/94** admission-WF records pass `capital_gate.pass`.
- The best PF, `kmeans_regime` 1.4246, has only 58 OOS trades and a backtest-gate Sharpe of -3.737 on EURUSD 15m. It is not admissible.
- Capital remains **NO-GO**. No promotion, permission change, risk-limit change, or live execution was performed.
