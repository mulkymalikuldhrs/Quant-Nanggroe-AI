# Q4_METRICS.md — Risk/Return Metrics, Multiple Testing, Robustness

Generated: 2026-11-25

## What the artifacts actually contain

The 94 `data/strategy_stats_prefix_fix/*.json` files contain: Sharpe,
in-sample Sharpe, average OOS Sharpe, gross OOS Sharpe, win rate, total trades,
total PnL, equity, max drawdown, purge bars, fold counts, faults, and data
provenance. They do **not** contain profit factor, DSR, PBO, or a trade-list
hash.

Aggregate:

| Measure | Result |
|---------|--------|
| Validated | 20 |
| Measured (`evidence=MEASURED`) | 20 |
| Any trades | 45 |
| Non-null Sharpe | 20 |
| Positive Sharpe | **1** |
| Trades ≥ 200 (capital-gate minimum) | **0** |
| Strategies with PF/DSR/PBO recorded | **0** |
| `trading_permission.json` admitted | **0** |
| OOS evidence decisions | 3 × `GATE_FAILED` |

## The only positive Sharpe

`hedge_fund_stat_arb`: Sharpe 1.2709, avg OOS 1.2709, in-sample Sharpe
**-1.0516**, 33 trades, win rate 0.1818, total PnL **-1,647.38**, max drawdown
-0.3266, seven OOS folds `[14.19, -5.31, -2.21, 0.53, -4.17, -0.79, 6.66]`.

It is not admissible:

- 33 trades < 200;
- total PnL is negative despite a positive Sharpe (small-sample compounding
  and a handful of large winners);
- in-sample and OOS Sharpe have opposite signs;
- fold dispersion is extreme;
- no DSR/PBO exists to correct for the 96-strategy search.

The runner's own capital gate (`PF >= 1.30` on `>= 200` trades, net) is not met
by any strategy.

## Multiple testing

The repo has DSR implementations
(`quant_nanggroe/engine/analytics/deflated_sharpe.py`,
`quant_nanggroe/engine/backtest/psr.py`, `engine/deflated_sharpe.py`) and the
permission gate requires `deflated_sharpe_ratio` and `pbo` fields
(`trading_permission.py:336,346`). **None of the 94 WF artifacts contain either
field**, so the gate has no basis to admit anything. This is fail-closed and
correct, but it also means multiple-testing correction has not been run on the
actual search.

## Robustness findings

1. 61/94 strategies were unmeasurable (`ERROR_UNMEASURED`), mostly
   `ALL_FLAT` — an unmeasured strategy is not a neutral strategy.
2. 6 insufficient trades/fold, 4 OOS inconsistent, 3 degenerate OOS.
3. Several validated strategies have tiny trade counts (2–33) and Sharpe
   values clamped at -20.0, indicating fold-level underpowering.
4. The single positive result is out-of-sample-inconsistent and
   PnL-negative; treating its Sharpe as evidence would be cherry-picking.

## Tests

```
python -m pytest tests/test_wf_null_train_reference.py \
  tests/test_wf_per_fold_fit.py tests/test_wf_regime_anchors.py \
  tests/test_wf_status_null_honesty.py tests/test_no_fabricated_oos_evidence.py -q
74 passed, 13 warnings in 22.53s
```

## Gate evidence
- Gate: Q4
- Generated: 2026-11-25
- Commands: 74-test WF suite; aggregation of 94 stats JSON files; `permission_evidence_gate.py`
- Result: PASS
