# Strategy Tuning — 2026-12-11

> Evidence report. No strategy parameter was changed, admitted, or promoted by
> this pass. Capital remains **NO-GO**.

## What the current measurement says

Source: `results/walkforward_all_2026-12-11.json` (116 strategies × 4 windows,
refreshed 2026-12-11). 29/116 have a positive average **test** Sharpe; 15/116
are positive on both train and test.

| Rank | Strategy | Avg train Sharpe | Avg test Sharpe | Windows |
|---|---|---|---|---|
| 1 | `cross_sectional_momentum` | 0.0050 | 0.4083 | 4 |
| 2 | `momentum_crash_protected` | 0.0050 | 0.4083 | 4 |
| 3 | `multi_timeframe` | 0.0492 | 0.4083 | 4 |
| 4 | `tsmom` | −0.0052 | 0.4083 | 4 |
| 5 | `opening_range_breakout` | 0.0221 | 0.3863 | 4 |
| 6 | `probability_distribution` | −0.0001 | 0.3498 | 4 |
| 7 | `market_profile` | 0.0544 | 0.2464 | 4 |
| 8 | `cci` | −0.0324 | 0.2447 | 4 |
| 9 | `dark_cloud_cover` | 0.0000 | 0.2244 | 4 |
| 10 | `camarilla_pivot` | 0.0147 | 0.1880 | 4 |

Four strategies sharing an identical test Sharpe to four decimals is not four
independent edges; it points to one shared signal path evaluated under four
names. Before tuning any of them, the signal series must be shown to differ
(`logs/`, per-trade lists), or they should be consolidated.

## Why no tuning was executed

1. **The ranking set is the evaluation set.** Choosing parameters because a
   strategy ranked well on these same four windows is selection bias. Tuning
   must be fitted on earlier windows and scored once on later windows that were
   never inspected. The current walk-forward runner does not expose that split
   as separate artifacts.
2. **The data is not admission-grade.** The OOS cache sidecar says
   `venue_provenance: UNVERIFIED`, `admission_eligible: false`. A better Sharpe
   on unverified data is still unverified.
3. **Tuning code is not wired to a durable, governed store.**
   - `scripts/auto_tune.py` writes `paper_state/tuned_params.json`, but no
     module imports it and the file does not exist. It is dead.
   - `AutonomousPipeline._auto_tune_top_strategies`
     (`engine/agentic/autonomous.py:4070`) builds a throwaway strategy object,
     tunes on the same frame it measures, and calls
     `strategy.parameters.update(...)` on that local object. Nothing is
     persisted, nothing reaches the registry, and the next call recreates the
     strategy. It logs "tuned" but changes no behaviour.
4. **No hypothesis is pre-registered.** A grid search without a stated null,
   benchmark, and expected effect is mining.

## Pre-registered grid (proposed, not run)

If tuning is authorized later, run exactly this and publish every trial:

| Item | Rule |
|---|---|
| Fit window | Walk-forward windows 1–2 only |
| Holdout | Windows 3–4, scored once, never used to choose a parameter |
| Grid | For each numeric parameter `v`: `{0.8v, 1.0v, 1.2v}`; at most 2 parameters per strategy, so ≤ 9 configs |
| Candidates | `cross_sectional_momentum`, `opening_range_breakout`, `market_profile`, `cci` — after duplicate-signal check |
| Objective | Net-of-cost Sharpe on the fit windows, with trade count ≥ 30 |
| Reporting | All configs, not the winner; PBO over the config matrix via `build_oos_evidence_v2.pbo_across_strategies` |
| Acceptance | Holdout Sharpe > 0 and no worse than the untuned baseline; otherwise keep the baseline |
| Refusal | Any tuning on the holdout, or any parameter chosen after seeing holdout results, is invalid |

## What would make a result admissible

- The signal is distinct from the other top-ranked names (per-trade list
  comparison, not correlation of summary metrics).
- The fit/holdout split is recorded with bar ranges and hashes.
- Costs, spread, and slippage are modeled (v5 evaluator already uses next-bar
  open; confirm cost model per run).
- PBO is measured, not `NOT_MEASURED`.
- The result survives with the same parameters on a second, venue-verified
  dataset.

None of these hold today, so the correct output of a tuning pass is the grid
above plus a refusal to pick a winner.

## Files

- `results/walkforward_all_2026-12-11.json` — ranking source.
- `scripts/auto_tune.py` — unused weekly grid tuner.
- `quant_nanggroe/engine/agentic/autonomous.py:4070-4172` — non-persistent
  autonomous tuner.
- `quant_nanggroe/engine/backtest/auto_tune.py` — `AutoTuner` used above.
- `data/cached_ohlcv/BTC-USD_1h.tradeable.csv.provenance.json` — data caveat.
