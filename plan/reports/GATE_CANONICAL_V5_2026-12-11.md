# Canonical Backtest Gate — Evaluator v5 (2026-12-11)

Measurement report only. It does not admit a strategy, change capital status, or authorize
execution. Capital remains **NO-GO**.

Supersedes [`GATE_CANONICAL_V4_2026-12-11.md`](GATE_CANONICAL_V4_2026-12-11.md) for every
published gate number. The v4 report is kept unchanged as the record of what v4 measured.

## Run identity

| Field | Value |
|---|---|
| Command | `QNA_LIVE_TRADING=0 .venv/Scripts/python.exe scripts/backtest_gate_all.py --cache data/cached_ohlcv/BTC-USD_1h.tradeable.csv --interval 1h --period 730d --budget 4800 --per 40` |
| Exit | 0 (wall time 2434.08 s) |
| Artifact | `results/gate_status.json` |
| Evaluator | `evaluator_version: 5` |
| Instrument | `symbol: "BTC-USD"` (derived from the cache filename) |
| Interval | `1h` → 8760 bars/year |
| Cost model | `cost_bps_per_side: 2.0` |
| Trade floor | `min_trades: 30` |
| Evaluated | 116 of 116 registered |

## Result

```
Backtest: 2/116 pass gate (evaluated 116)
```

| Status | Count |
|---|---|
| `ok` (measured, 59 fail the thresholds) | 61 |
| `budget_limited` | 24 |
| `no_trades` | 19 |
| `insufficient_trades` | 12 |

The two passing rows:

| Strategy | Sharpe | Return | Max DD | Trades | Entry signals | Cost |
|---|---|---|---|---|---|---|
| `msnr` | 0.606 | 34.36 % | −22.79 % | 898 | 1842 | 2.0 bps/side |
| `msnr_alchemist_pro` | 2.448 | 252.74 % | −14.42 % | 1108 | 4395 | 2.0 bps/side |

Both were `budget_limited` under v4 (unmeasured), so this is their first canonical
measurement, not an improvement over a prior number.

**Neither pass is an edge claim.** The pass rule is a screen
(`agg_shp > 0.5 ∧ total_ret > 0 ∧ agg_dd > −25 ∧ closed_trades ≥ 30`) evaluated on a cache
flagged `CORRUPT` (7 holes, 17 317 bars, `venue_provenance: UNVERIFIED`). `msnr_alchemist_pro`
returns +252.74 % with a −14.42 % drawdown over 1108 trades on a two-year hourly series;
that profile is a look-ahead / signal-reuse suspect and must be audited before it is cited
as anything but a gate row.

## What v5 changed

v4 filled entries at the same bar's close and marked stops on that same bar. v5:

1. **Lag one bar on decisions.** An entry/signal observed at bar $t$ is acted on at bar $t+1$.
2. **Fill at the next bar's open.** `backtest()` takes `open_` as a required keyword and fills
   at `open[t+1]`, not `close[t]`.
3. **Lag SL/TP with the decision.** Stops and targets attached to a signal apply from the
   fill bar, not the signal bar.
4. **Stops checked on bar close.** Documented residual optimism: an intrabar stop breach is
   not simulated; the exit still happens at the next open.

`EVALUATOR_VERSION = 5`. Regression coverage: `tests/test_backtest_gate_execution_lag.py`
(3 tests) plus the migrated `tests/test_backtest_gate_integrity.py`; the three gate test
files ran 15 passed.

## Consequence: the v4 pass was a fill artifact

| Strategy | v4 Sharpe | v5 Sharpe | v4 Return | v5 Return | v5 Max DD | Trades (v4 → v5) |
|---|---|---|---|---|---|---|
| `probability_distribution` | 0.785 | **−2.224** | +55.25 % | **−91.48 %** | −56.96 % | 4321 → 4409 |

The sign flip is the size of the same-bar bias for a mean-reversion strategy that trades the
bar it observes: under v4 it captured the move it was reacting to; once the fill moves to the
next open, the captured move is gone and 2 bps/side is paid 4409 times. The v3→v4 correction
(wrong annualization) and the v4→v5 correction (same-bar fill) are independent defects; v4
fixed only the first.

Rows that moved materially because they were previously unmeasured (`budget_limited` in v4)
include `mean_reversion` (v5 Sharpe 1.278, return +140.65 %, DD −43.94 % → fails on drawdown),
`msnr`, and `msnr_alchemist_pro`. Rows already measured barely moved:
`overnight_effect` 0.761 → 0.765 Sharpe.

## Gate identities

- 24 rows remain `budget_limited` under a 40 s/strategy budget
  (`adaptive_moving_average`, `adx`, `amihud_reversal`, `aroon`, `atr_breakout`,
  `attention_factors_stat_arb`, `cci`, `cot`, `deep_unified_mom`, `dema`, `dmi`, `ema_adx`,
  `factor_model_sdf`, `hedge_fund_stat_arb`, `hull_ma`, `hurst_exponent`, `kaufman_ama`,
  `market_profile`, `native_smc`, `trend_follow`, `unified_retail`, `volume_delta`,
  `x_trend_few_shot`, `xgboost_alpha`). `budget_limited` is not a loss; it is an unmeasured row.
- 19 rows produce zero entry signals under the v5 lag (`no_trades`), 12 produce fewer than 30
  closed trades (`insufficient_trades`). These are data/contract gaps, not verdicts.

## Non-claims

- This is a screen over one corrupt, unverified BTC-USD hourly cache with a 2-year window.
- No walk-forward, OOS, PBO, or DSR run backs these numbers. OOS admission remains 0/3.
- Gate pass ≠ admission. Strategy admission still needs `GateEvidence`, walk-forward, and
  independent review; capital remains **NO-GO**.
