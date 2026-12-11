# Registry-wide measurement — 2026-12-11 (walk-forward 116/116)

Branch `reconstruct_rust`, HEAD `a372ad989`, dirty worktree. Nothing committed.
`QNA_LIVE_TRADING=0` for every command. Capital remains **NO-GO**.

This closes the walk-forward half of "every strategy is backtested and
walk-forwarded". The backtest half is `results/gate_status.json` (evaluator v5,
`n_evaluated: 116`); this report is the walk-forward half and the three defects
that had silently excluded rows.

## Commands

```bash
# Backtest screen (already recorded, v5)
QNA_LIVE_TRADING=0 .venv/Scripts/python.exe scripts/backtest_gate_all.py
# -> results/gate_status.json, evaluator_version 5, n_evaluated 116, n_pass 2

# Walk-forward campaign (116 registered strategies, 4 anchored windows)
PYTHONPATH= QNA_LIVE_TRADING=0 .venv/Scripts/python.exe -c \
 "import json,sys; sys.path.insert(0,'.'); \
  from scripts.walkforward_runner import run_walkforward_campaign; \
  r=run_walkforward_campaign(synthetic=False,max_strategies=None); \
  open('results/walkforward_all_2026-12-11.json','w').write(json.dumps(r,indent=2,default=str))"
# -> WF_EXIT COMPLETE 116, 318.8 s
```

- Data: `data/cached_ohlcv/BTC-USD_1h.tradeable.csv` (17 317 bars). The other
  cache CSVs are still skipped for a missing `date` column (measured in the log:
  8 `Skipping …: Missing column provided to 'parse_dates': 'date'`).
- `synthetic=False`; the synthetic branch is stamped `EVIDENCE: SYNTHETIC` and
  was not used.
- `n_windows` distribution after the fixes: **4 → 116** (was 4 → 113 and
  0 → 3 on the same code before the fix).

## Three defects that excluded strategies from measurement

All three raised inside `evaluate_strategy`, whose `except` logs at DEBUG and
returns `None`, so each window was dropped and the strategy was written as
`n_windows: 0` — indistinguishable from "no trades".

| Strategy | Exception | Root cause | Fix |
|---|---|---|---|
| `market_profile` | `AttributeError: 'StrategyParameters' object has no attribute 'num_bins'` | Strategy reads `self._params.num_bins`, but the framework hands a bare `StrategyParameters(params={})`; the override `__init__` accepted it without coercion | `coerce_parameters()` in `strategies/base.py`; both strategies now build their typed parameter model from the bare container and call `super().__init__` |
| `volume_delta` | `AttributeError: … 'delta_trend_period'` | Same | Same |
| `quantmuse_adapter` | `pydantic ValidationError: metadata — Extra inputs are not permitted` | `_hold()` passed a `metadata=` kwarg to `StrategySignal`, which sets `extra="forbid"`. Every fail-closed HOLD path raised instead of returning HOLD | Diagnostics moved to the allowed `indicators` dict |

Regression tests: `tests/test_strategy_param_coercion.py` (4 tests: coercion
honors overrides, already-typed instances pass through unchanged, an
unparsable override is refused with `ValidationError`, and the adapter's
no-wrapped-strategy path returns a HOLD `StrategySignal` rather than raising).

`quantmuse_adapter` now produces four windows but every Sharpe is `0.0`: it has
no wrapped QuantMuse strategy instance in this run, so it holds. `0.0` there
means **flat / no position**, not "not measured"; the `n_windows: 0` rows are
gone.

## Result — 116 strategies, 4 windows each

| Metric | Value |
|---|---|
| Rows | 116 (`n_strategies: 116`) |
| Windows per row | 4 × 116 |
| Max average test Sharpe | **0.4083** (`cross_sectional_momentum`, `momentum_crash_protected`, `multi_timeframe`, `tsmom`) |
| Min average test Sharpe | **−0.4699** |
| Positive average test Sharpe | 29 / 116 |
| Positive on train **and** test | 15 / 116 |
| `msnr` (gate pass) | train 0.0272 / test **−0.0832** |
| `msnr_alchemist_pro` (gate pass) | train 0.0 / test 0.0828 |
| `market_profile` (newly measured) | train 0.0544 / test 0.2464 |
| `volume_delta` (newly measured) | train 0.0 / test −0.0628 |

Artifact: `results/walkforward_all_2026-12-11.json`; log
`logs/walkforward_all_2026-12-11.log`. The 2026-12-10 artifact
(`results/walkforward_all_2026-12-10.json`) is left in place as history.

## What this does and does not prove

- It proves every registered strategy is now runnable through both the
  backtest screen and four anchored walk-forward windows on one instrument.
- It does **not** prove edge. The cache is `CORRUPT` (7 holes) with
  `venue_provenance: UNVERIFIED`; the walk-forward applies no commission,
  spread, slippage, funding, or market impact; the split is one instrument.
- `msnr` fails walk-forward (negative test Sharpe); `msnr_alchemist_pro` is
  positive on test with **train 0.0**, and an independent 2026-12-04 campaign
  record already reports 0 OOS trades for it
  (`data/strategy_stats_prefix_fix/msnr_alchemist_pro.json`). Neither is
  admissible. Conflicting records stay visible; they are not reconciled by
  choosing the flattering one.
- Admission still requires schema-v2 OOS evidence with `wf_refit_per_fold`,
  `trade_list`, `data_source.sha256`, PBO, and DSR, per
  `quant_nanggroe/engine/risk/trading_permission.py`. The ledger is empty;
  capital **NO-GO**.
