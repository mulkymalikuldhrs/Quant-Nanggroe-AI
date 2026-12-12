# Registry-wide Backtest & Walk-Forward — 2026-12-10

Branch `reconstruct_rust`, HEAD `a372ad989`, dirty worktree. Nothing committed.
`QNA_LIVE_TRADING=0` for every command. Capital remains **NO-GO**.

This is a **screen**, not admission evidence. The backtest gate applies no
commission, spread, slippage, funding, or market impact, and splits contiguous
equity; walk-forward covers four windows on one instrument. Admission still
requires `run_wf_validation.py --check-evidence` with schema-v2 OOS evidence,
and that currently admits **0/3** strategies.

## Commands

```bash
# Registry backtest screen (118 strategies)
QNA_LIVE_TRADING=0 .venv/Scripts/python.exe scripts/backtest_gate_all.py \
  > logs/backtest_all_2026-12-10.log 2>&1
# -> results/gate_status.json, BACKTEST_EXIT:0, 1191.84 s

# Registry walk-forward (115 strategies; 3 not runnable)
PYTHONPATH= QNA_LIVE_TRADING=0 .venv/Scripts/python.exe -c \
 "import json,sys; sys.path.insert(0,'.'); \
  from scripts.walkforward_runner import run_walkforward_campaign; \
  r=run_walkforward_campaign(synthetic=False,max_strategies=None); \
  open('results/walkforward_all_2026-12-10.json','w').write(json.dumps(r,indent=2,default=str)); \
  print('WF_EXIT',r.get('status'),len(r.get('results',[])))" \
  > logs/walkforward_all_2026-12-10.log 2>&1
# -> WF_EXIT COMPLETE 115, 836.77 s
```

- Backtest cache: `results/eurusd_m15_cache.csv` (EURUSD 15m, yfinance, 60 days).
- Walk-forward cache: `data/cached_ohlcv/BTC-USD_1h.tradeable.csv` (17,317 bars).
  Every other cache CSV was skipped because it lacks a `date` column:
  `Skipping …: Missing column provided to 'parse_dates': 'date'`.
- `walkforward_runner.py` has no argument parser; the campaign is driven from
  `-c` so `max_strategies=None` actually runs the registry. Its `__main__` path
  only accepts `--synthetic` and always caps at 5 strategies.
- `WalkForwardRegistry` is in-memory only (`_registry_impl.py:141-191`); a zero
  window is written as `0.0` in `results_summary` by
  `walkforward_runner.py:394-399`. `0.0` here means **no trades / no estimate**,
  never "flat Sharpe". Rows with train and test both `0.0` are marked
  NOT MEASURED below.

## Backtest screen — 118 strategies

`results/gate_status.json`: `n_registered: 118`, `n_evaluated: 118`,
`n_pass: 32`, `{status: no_trades: 49, ok: 69}`, `{pass: false: 86, true: 32}`.
The log's "31/118 pass" is a counting defect: its ` PASS ` line set and the
JSON `pass == true` set are identical (32; `comm -3` empty). Cite the JSON.

| Bucket | Count | Meaning |
|---|---:|---|
| Pass | 32 | Positive screen on contiguous equity; **not** admission |
| Fail | 37 | Measured, gate failed |
| No trades | 49 | **NOT MEASURED** — missing data/adapter, not a zero |
| Total | 118 | |

Statistically empty "passes" — do not cite these as evidence of edge:
`native_smc` (1 trade), `tradebobby_smc` (8), `adaptive_moving_average` (6).
`entropy` has 30 trades and Sharpe 0.774; it passes the gate but is marginal.

### Full table

| Strategy | Status | Trades | Sharpe | Return % | Max DD % | Gate |
|---|---|---:|---:|---:|---:|---|
| adaptive_moving_average | ok | 6 | 6.591 | 6.77 | -1.25 | PASS |
| adx | ok | 3694 | 3.246 | 3.97 | -1.54 | PASS |
| algebra | ok | 19 | 1.538 | 2.04 | -2.13 | PASS |
| alternative_data | no_trades | 0 | — | — | — | NOT MEASURED |
| amdx | ok | 716 | -4.533 | -5.16 | -3.02 | FAIL |
| amihud_reversal | no_trades | 0 | — | — | — | NOT MEASURED |
| animus | ok | 551 | 2.727 | 2.0 | -1.07 | PASS |
| aroon | ok | 2887 | 2.679 | 2.75 | -1.54 | PASS |
| atr_breakout | ok | 1373 | 3.908 | 4.63 | -1.91 | PASS |
| attention_factors_stat_arb | no_trades | 0 | — | — | — | NOT MEASURED |
| base_strategy | no_trades | 0 | — | — | — | NOT MEASURED |
| bayesian_ridge | ok | 1408 | -3.783 | -4.49 | -2.42 | FAIL |
| bollinger_mr | ok | 681 | -3.867 | -4.43 | -2.51 | FAIL |
| bollinger_squeeze | ok | 971 | 0.159 | 0.06 | -1.75 | FAIL |
| calendar_month_effect | ok | 1142 | -1.339 | -1.66 | -2.25 | FAIL |
| camarilla_pivot | ok | 1110 | -1.223 | -1.74 | -2.9 | FAIL |
| carry_trade | no_trades | 0 | — | — | — | NOT MEASURED |
| cci | ok | 564 | -3.71 | -4.1 | -2.19 | FAIL |
| choppiness_index | ok | 1477 | 1.173 | 1.26 | -2.25 | PASS |
| commodity_trend | ok | 5561 | -1.01 | -1.24 | -2.67 | FAIL |
| cot | no_trades | 0 | — | — | — | NOT MEASURED |
| cross_sectional_momentum | ok | 5349 | 0.716 | -0.22 | -3.32 | FAIL |
| crypto_funding | no_trades | 0 | — | — | — | NOT MEASURED |
| crypto_specific | no_trades | 0 | — | — | — | NOT MEASURED |
| dark_cloud_cover | ok | 632 | 6.45 | 6.66 | -1.25 | PASS |
| dark_pool_flow | no_trades | 0 | — | — | — | NOT MEASURED |
| deep_unified_mom | ok | 2623 | 3.036 | 3.37 | -1.64 | PASS |
| dema | no_trades | 0 | — | — | — | NOT MEASURED |
| dhaher_system | ok | 4541 | 1.368 | 1.52 | -1.41 | PASS |
| dmi | ok | 5362 | 0.078 | 0.76 | -1.77 | FAIL |
| doji_pattern | ok | 1045 | -5.23 | -5.57 | -3.51 | FAIL |
| donchian_trend | ok | 665 | 3.541 | 4.2 | -1.63 | PASS |
| dxy_momentum | no_trades | 0 | — | — | — | NOT MEASURED |
| elder_ray | ok | 2715 | 3.98 | 4.68 | -2.0 | PASS |
| elder_triple_screen | ok | 337 | -3.697 | -4.29 | -2.99 | FAIL |
| em_carry | no_trades | 0 | — | — | — | NOT MEASURED |
| ema_adx | ok | 2180 | 3.243 | 3.81 | -1.65 | PASS |
| engulfing_pattern | ok | 91 | 0.632 | 0.95 | -2.25 | PASS |
| entropy | ok | 30 | 0.774 | 0.21 | -2.19 | PASS |
| evening_star | ok | 213 | 6.464 | 6.67 | -1.25 | PASS |
| ewma_vol | no_trades | 0 | — | — | — | NOT MEASURED |
| factor_model_sdf | no_trades | 0 | — | — | — | NOT MEASURED |
| fibo | no_trades | 0 | — | — | — | NOT MEASURED |
| fibonacci | ok | 5656 | -2.45 | -2.33 | -2.12 | FAIL |
| fibonacci_arc | ok | 619 | -3.037 | -2.91 | -2.21 | FAIL |
| fibonacci_extension | no_trades | 0 | — | — | — | NOT MEASURED |
| fibonacci_fan | ok | 619 | -4.003 | -4.17 | -2.75 | FAIL |
| fibonacci_retracement | ok | 1047 | -3.796 | -4.31 | -2.8 | FAIL |
| fibonacci_time | no_trades | 0 | — | — | — | NOT MEASURED |
| freqtrade_adapter | no_trades | 0 | — | — | — | NOT MEASURED |
| fundamental | no_trades | 0 | — | — | — | NOT MEASURED |
| gap_trading | no_trades | 0 | — | — | — | NOT MEASURED |
| garch_vol | no_trades | 0 | — | — | — | NOT MEASURED |
| gold_inflation | no_trades | 0 | — | — | — | NOT MEASURED |
| half_life_mean_reversion | ok | 892 | -0.879 | -0.28 | -2.27 | FAIL |
| hammer_pattern | ok | 94 | -6.622 | -6.81 | -2.5 | FAIL |
| harami_pattern | ok | 274 | -6.467 | -6.7 | -2.51 | FAIL |
| hawkes_momentum | ok | 771 | 0.713 | 0.13 | -2.4 | PASS |
| hedge_fund_stat_arb | ok | 861 | -4.089 | null | null | FAIL |
| hull_ma | no_trades | 0 | — | — | — | NOT MEASURED |
| hurst_exponent | ok | 141 | 4.452 | 4.69 | -1.3 | PASS |
| ichimoku_cloud | ok | 4649 | 1.005 | 1.26 | -1.73 | PASS |
| ict_ote | ok | 1702 | -1.506 | -2.02 | -3.57 | FAIL |
| ict_strategy | no_trades | 0 | — | — | — | NOT MEASURED |
| inverted_hammer | ok | 114 | -6.449 | -6.68 | -2.51 | FAIL |
| kalman_filter | ok | 5063 | -0.385 | -0.35 | -2.33 | FAIL |
| kaufman_ama | ok | 1920 | 1.312 | 1.62 | -1.69 | PASS |
| kelly_optimal | ok | 348 | -7.027 | -7.19 | -3.0 | FAIL |
| keltner_squeeze | ok | 1992 | 3.354 | 3.96 | -1.43 | PASS |
| kmeans_regime | ok | 5596 | -3.389 | -3.95 | -3.42 | FAIL |
| kronos | no_trades | 0 | — | — | — | NOT MEASURED |
| kronos_ensemble | no_trades | 0 | — | — | — | NOT MEASURED |
| linear_regression_channel | ok | 794 | -0.831 | -0.87 | -2.1 | FAIL |
| liquidity_filter | no_trades | 0 | — | — | — | NOT MEASURED |
| low_vol_anomaly | ok | 1324 | -6.628 | -6.74 | -2.41 | FAIL |
| macd_trend | ok | 444 | 1.293 | 1.38 | -1.53 | PASS |
| macro_fx | ok | 4615 | 4.215 | 5.0 | -1.2 | PASS |
| market_anomalies | ok | 2679 | -0.751 | -1.12 | -2.45 | FAIL |
| market_maker | no_trades | 0 | — | — | — | NOT MEASURED |
| market_profile | no_trades | 0 | — | — | — | NOT MEASURED |
| mean_reversion | no_trades | 0 | — | — | — | NOT MEASURED |
| microstructure_alpha | no_trades | 0 | — | — | — | NOT MEASURED |
| momentum_breakout_strategy | no_trades | 0 | — | — | — | NOT MEASURED |
| momentum_crash_protected | ok | 5349 | 0.716 | -0.22 | -3.32 | FAIL |
| msnr | ok | 662 | 3.183 | 2.58 | -0.64 | PASS |
| msnr_alchemist_pro | ok | 106 | -0.025 | 0.03 | -0.23 | FAIL |
| multi_timeframe | ok | 4484 | 4.005 | 3.93 | -1.62 | PASS |
| native_smc | ok | 1 | 6.573 | 6.64 | -1.25 | PASS (1 trade) |
| opening_range_breakout | no_trades | 0 | — | — | — | NOT MEASURED |
| overnight_effect | no_trades | 0 | — | — | — | NOT MEASURED |
| pairs_trade | no_trades | 0 | — | — | — | NOT MEASURED |
| partial_moment_momentum | ok | 4161 | -3.237 | -3.74 | -3.29 | FAIL |
| probability_distribution | ok | 4819 | 0.0 | -0.07 | -2.51 | FAIL |
| qlib_adapter | no_trades | 0 | — | — | — | NOT MEASURED |
| quality_factor | ok | 1174 | -5.884 | -5.91 | -2.23 | FAIL |
| quantdinger_adapter | no_trades | 0 | — | — | — | NOT MEASURED |
| quantmuse_adapter | no_trades | 0 | — | — | — | NOT MEASURED |
| quarterly | ok | 428 | -5.622 | -6.42 | -3.12 | FAIL |
| residual_momentum | ok | 5391 | -5.49 | -6.16 | -3.84 | FAIL |
| rsi_reversal | ok | 612 | -2.0 | -2.25 | -2.4 | FAIL |
| scalping | no_trades | 0 | — | — | — | NOT MEASURED |
| smc | no_trades | 0 | — | — | — | NOT MEASURED |
| stat_arb | no_trades | 0 | — | — | — | NOT MEASURED |
| stat_arb_residual | ok | 1700 | 1.148 | 1.38 | -2.41 | PASS |
| statistical_arbitrage | no_trades | 0 | — | — | — | NOT MEASURED |
| tradebobby_smc | ok | 8 | 1.354 | 2.03 | -1.73 | PASS (8 trades) |
| trend_follow | ok | 1619 | -0.087 | -0.6 | -1.85 | FAIL |
| tsmom | ok | 5359 | 1.052 | 0.73 | -2.17 | PASS |
| unified_retail | no_trades | 0 | — | — | — | NOT MEASURED |
| value_factor | no_trades | 0 | — | — | — | NOT MEASURED |
| vol_managed_momentum | ok | 2412 | 1.441 | 0.79 | -2.58 | PASS |
| vol_risk_premium | ok | 2883 | 6.687 | 6.76 | -1.25 | PASS |
| volatility_breakout | no_trades | 0 | — | — | — | NOT MEASURED |
| volume_delta | no_trades | 0 | — | — | — | NOT MEASURED |
| wyckoff | no_trades | 0 | — | — | — | NOT MEASURED |
| x_trend_few_shot | ok | 3382 | 6.114 | 7.21 | -1.33 | PASS |
| xgboost_alpha | no_trades | 0 | — | — | — | NOT MEASURED |
| xgboost_alpha_ml | no_trades | 0 | — | — | — | NOT MEASURED |

## Walk-forward — 115 strategies, 4 windows

`results/walkforward_all_2026-12-10.json`: `status: COMPLETE`,
`n_strategies: 115`, `n_windows: 4`, 112 strategies with 4 windows, 3 with 0.
Not run: `base_strategy` (base class), `freqtrade_adapter`, `xgboost_alpha_ml`.

Distribution of `avg_test_sharpe`: max **0.4083**, min **-0.4699**;
28 strategies positive, 87 zero or negative. **51 rows have train and test both
0.0** — no trades, so NOT MEASURED, not a flat Sharpe. `decay` is
train − test; negative decay means test exceeded train, which on 4 small
windows is noise, not robustness.

The top test values cluster at 0.4083 for `cross_sectional_momentum`,
`momentum_crash_protected`, `multi_timeframe`, `tsmom` — consistent with the
same underlying signal family being scored four times, not four independent
edges.

| Strategy | Windows | Train Sharpe | Test Sharpe | Decay |
|---|---:|---:|---:|---:|
| adaptive_moving_average | 4 | 0.0 | 0.0 | 0.0 |
| adx | 4 | 0.0051 | 0.0843 | -0.0792 |
| algebra | 4 | 0.0 | 0.0 | 0.0 |
| alternative_data | 4 | 0.0 | 0.0 | 0.0 |
| amdx | 4 | -0.0199 | -0.2675 | 0.2475 |
| amihud_reversal | 4 | 0.0 | 0.0 | 0.0 |
| animus | 4 | 0.0 | 0.0 | 0.0 |
| aroon | 4 | 0.022 | -0.1681 | 0.1902 |
| atr_breakout | 4 | 0.0272 | -0.0832 | 0.1104 |
| attention_factors_stat_arb | 4 | -0.0176 | 0.02 | -0.0377 |
| bayesian_ridge | 4 | -0.0324 | 0.0828 | -0.1152 |
| bollinger_mr | 4 | -0.0272 | 0.0828 | -0.11 |
| bollinger_squeeze | 4 | 0.0 | -0.1054 | 0.1054 |
| calendar_month_effect | 4 | 0.005 | -0.0832 | 0.0882 |
| camarilla_pivot | 4 | 0.0147 | 0.188 | -0.1733 |
| carry_trade | 4 | 0.0 | 0.0 | 0.0 |
| cci | 4 | -0.0324 | 0.2447 | -0.277 |
| choppiness_index | 4 | 0.0051 | 0.0 | 0.0051 |
| commodity_trend | 4 | 0.005 | -0.1262 | 0.1313 |
| cot | 4 | 0.0 | 0.0 | 0.0 |
| cross_sectional_momentum | 4 | 0.005 | 0.4083 | -0.4033 |
| crypto_funding | 4 | 0.0 | -0.0832 | 0.0832 |
| crypto_specific | 4 | 0.0 | 0.0 | 0.0 |
| dark_cloud_cover | 4 | 0.0 | 0.2244 | -0.2244 |
| dark_pool_flow | 4 | 0.0272 | 0.0 | 0.0272 |
| deep_unified_mom | 4 | 0.0299 | -0.1262 | 0.1562 |
| dema | 4 | 0.0 | 0.0 | 0.0 |
| dhaher_system | 4 | 0.0051 | -0.1262 | 0.1313 |
| dmi | 4 | 0.0345 | 0.0843 | -0.0498 |
| doji_pattern | 4 | 0.0 | 0.0 | 0.0 |
| donchian_trend | 4 | 0.0272 | -0.0832 | 0.1104 |
| dxy_momentum | 4 | 0.0051 | 0.1412 | -0.1361 |
| elder_ray | 4 | 0.0147 | -0.1621 | 0.1768 |
| elder_triple_screen | 4 | 0.0 | 0.0 | 0.0 |
| em_carry | 4 | 0.0 | 0.0 | 0.0 |
| ema_adx | 4 | 0.0051 | 0.0843 | -0.0792 |
| engulfing_pattern | 4 | 0.0 | -0.1054 | 0.1054 |
| entropy | 4 | 0.0 | 0.0 | 0.0 |
| evening_star | 4 | 0.0 | 0.0 | 0.0 |
| ewma_vol | 4 | 0.0 | 0.0 | 0.0 |
| factor_model_sdf | 4 | 0.0 | 0.0 | 0.0 |
| fibo | 4 | 0.0 | 0.0 | 0.0 |
| fibonacci | 4 | 0.0299 | 0.1052 | -0.0753 |
| fibonacci_arc | 4 | 0.0124 | 0.0 | 0.0124 |
| fibonacci_extension | 4 | 0.0 | 0.0 | 0.0 |
| fibonacci_fan | 4 | -0.0125 | 0.0 | -0.0125 |
| fibonacci_retracement | 4 | -0.0176 | 0.0 | -0.0176 |
| fibonacci_time | 4 | 0.0323 | -0.1262 | 0.1585 |
| fundamental | 4 | 0.0 | 0.0 | 0.0 |
| gap_trading | 4 | 0.0 | 0.0 | 0.0 |
| garch_vol | 4 | 0.0 | 0.0 | 0.0 |
| gold_inflation | 4 | 0.0 | 0.0 | 0.0 |
| half_life_mean_reversion | 4 | 0.0 | 0.0828 | -0.0828 |
| hammer_pattern | 4 | 0.0 | 0.0 | 0.0 |
| harami_pattern | 4 | 0.0051 | 0.1619 | -0.1568 |
| hawkes_momentum | 4 | 0.0198 | -0.0832 | 0.103 |
| hedge_fund_stat_arb | 4 | -0.0052 | 0.02 | -0.0252 |
| hull_ma | 4 | 0.0 | 0.0 | 0.0 |
| hurst_exponent | 4 | -0.0051 | 0.0 | -0.0051 |
| ichimoku_cloud | 4 | 0.0027 | -0.1262 | 0.129 |
| ict_ote | 4 | 0.0073 | 0.1052 | -0.0979 |
| ict_strategy | 4 | 0.0 | 0.0 | 0.0 |
| inverted_hammer | 4 | 0.0 | 0.0 | 0.0 |
| kalman_filter | 4 | 0.005 | -0.1262 | 0.1312 |
| kaufman_ama | 4 | 0.005 | -0.1262 | 0.1312 |
| kelly_optimal | 4 | -0.0051 | 0.0 | -0.0051 |
| keltner_squeeze | 4 | 0.0323 | -0.2452 | 0.2775 |
| kmeans_regime | 4 | -0.0052 | -0.1262 | 0.121 |
| kronos | 4 | 0.0 | 0.0 | 0.0 |
| kronos_ensemble | 4 | 0.0 | 0.0 | 0.0 |
| linear_regression_channel | 4 | -0.0272 | 0.0828 | -0.11 |
| liquidity_filter | 4 | 0.0323 | 0.0843 | -0.052 |
| low_vol_anomaly | 4 | 0.0124 | 0.0 | 0.0124 |
| macd_trend | 4 | 0.0 | 0.0 | 0.0 |
| macro_fx | 4 | 0.0175 | -0.0209 | 0.0383 |
| market_anomalies | 4 | 0.005 | -0.0832 | 0.0882 |
| market_maker | 4 | 0.0 | 0.0 | 0.0 |
| market_profile | 0 | 0.0 | 0.0 | 0.0 |
| mean_reversion | 4 | 0.0 | 0.0 | 0.0 |
| microstructure_alpha | 4 | 0.0 | 0.0 | 0.0 |
| momentum_breakout_strategy | 4 | 0.0 | 0.0 | 0.0 |
| momentum_crash_protected | 4 | 0.005 | 0.4083 | -0.4033 |
| msnr | 4 | 0.0272 | -0.0832 | 0.1104 |
| msnr_alchemist_pro | 4 | 0.0 | 0.0828 | -0.0828 |
| multi_timeframe | 4 | 0.0492 | 0.4083 | -0.359 |
| native_smc | 4 | 0.0 | 0.0 | 0.0 |
| opening_range_breakout | 4 | 0.0221 | 0.3863 | -0.3642 |
| overnight_effect | 4 | 0.0 | 0.0 | 0.0 |
| pairs_trade | 4 | 0.0 | 0.0 | 0.0 |
| partial_moment_momentum | 4 | -0.0097 | -0.4699 | 0.4602 |
| probability_distribution | 4 | -0.0001 | 0.3498 | -0.3499 |
| qlib_adapter | 4 | 0.0 | 0.0 | 0.0 |
| quality_factor | 4 | 0.0272 | -0.1054 | 0.1326 |
| quantdinger_adapter | 4 | 0.0 | 0.0 | 0.0 |
| quantmuse_adapter | 0 | 0.0 | 0.0 | 0.0 |
| quarterly | 4 | 0.0 | 0.0 | 0.0 |
| residual_momentum | 4 | -0.0052 | -0.1988 | 0.1936 |
| rsi_reversal | 4 | 0.0 | 0.0828 | -0.0828 |
| scalping | 4 | 0.0 | 0.0 | 0.0 |
| smc | 4 | 0.0 | 0.0 | 0.0 |
| stat_arb | 4 | 0.0 | 0.0 | 0.0 |
| stat_arb_residual | 4 | -0.0176 | 0.0828 | -0.1004 |
| statistical_arbitrage | 4 | 0.0 | 0.0 | 0.0 |
| tradebobby_smc | 4 | 0.0 | 0.0 | 0.0 |
| trend_follow | 4 | 0.0 | 0.0 | 0.0 |
| tsmom | 4 | -0.0052 | 0.4083 | -0.4135 |
| unified_retail | 4 | 0.0 | 0.0 | 0.0 |
| value_factor | 4 | 0.0 | 0.0 | 0.0 |
| vol_managed_momentum | 4 | 0.0147 | 0.0 | 0.0147 |
| vol_risk_premium | 4 | -0.0001 | -0.1621 | 0.162 |
| volatility_breakout | 4 | 0.0 | 0.0 | 0.0 |
| volume_delta | 0 | 0.0 | 0.0 | 0.0 |
| wyckoff | 4 | 0.0272 | 0.0 | 0.0272 |
| x_trend_few_shot | 4 | 0.0595 | 0.0843 | -0.0248 |
| xgboost_alpha | 4 | 0.0 | 0.0828 | -0.0828 |

## Conclusion

- The backtest screen has 32 passes, but only a minority have a usable trade
  count; three "passes" are single-digit trades.
- Walk-forward does not support any strategy: no strategy reaches a test
  Sharpe above 0.41 over four windows on one instrument, and 51 of 115 produce
  no measurable result.
- 49 backtest and 51 walk-forward rows are **NOT MEASURED**, not failures of
  edge; they need data adapters or the missing cache column before any verdict.
- Nothing here changes capital: **NO-GO**, 0/3 OOS strategies admitted.

## Scratch cleanup

`results/.bt_rows.md`, `results/.wf_rows.tsv`, `results/.pass_json.txt`,
`results/.pass_log.txt` are scratch and are deleted after this report.
