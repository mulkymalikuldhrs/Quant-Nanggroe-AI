# Q4_STRATEGY_INVENTORY.md — Strategy Inventory and Lifecycle Truth

Generated: 2026-11-25

## Counts

| Measure | Value |
|---------|-------|
| Registered strategies (`list_strategies()`) | **96** |
| Walk-forward stats files (`data/strategy_stats_prefix_fix/*.json`) | 94 |
| `validation_status='validated'` | **20** |
| `ERROR_UNMEASURED` | 61 |
| `insufficient_trades_per_fold` | 6 |
| `oos_not_consistent` | 4 |
| `degenerate_oos` | 3 |
| `evidence='MEASURED'` | 20 |
| `evidence='NONE'` | 74 |
| Strategies with any trades | 45 |
| Strategies with a non-null Sharpe | 20 |
| Strategies with **positive** Sharpe | **1** |
| Strategies with positive average OOS Sharpe | **1** |
| Strategies permitted in `data/trading_permission.json` | **0** |
| OOS evidence files | 3 (`amihud_reversal`, `hawkes_momentum`, `vol_managed_momentum`) |
| OOS admission decisions | **3 × GATE_FAILED** |

## Lifecycle truth

```
registered (96)
  └─ measured in walk-forward (45 with trades)
       └─ validated status (20)
            └─ positive Sharpe (1)
                 └─ permitted to trade (0)
                      └─ human-admitted (0)
```

The 96 registrations are not 96 candidate strategies. They include indicator
wrappers, factor variants, and legacy names. Registration is not validation and
not admission.

`data/strategy_stats/` (the live path) has **0 files**; the 94 measured files
live in the deliberately separate `data/strategy_stats_prefix_fix/`. Nothing has
been promoted to the live path in this audit.

## Sample row

`adx.json`: Sharpe -8.24, avg OOS -8.24, win rate 0.1538, 26 trades, PnL
-3,870.97, max drawdown -0.4098, `validation_status=validated`,
`evidence=MEASURED`. A "validated" status here means the walk-forward procedure
ran and produced a verdict; it does **not** mean profitable. Negative Sharpe is
still validated measurement.

`adaptive_moving_average.json`: all metrics null, `wf_windows=0`,
`validation_status=ERROR_UNMEASURED`, `evidence=NONE`,
`full_sample:ALL_FLAT`. Unmeasured is not zero.

## Sources

- `quant_nanggroe/engine/strategies/registry.py::list_strategies`
- `data/strategy_stats_prefix_fix/*.json` (94 files)
- `data/oos_evidence/*.json` (3 files)
- `data/trading_permission.json` (0 strategies)

## Gate evidence
- Gate: Q4
- Generated: 2026-11-25
- Commands: `python -c "from quant_nanggroe.engine.strategies.registry import list_strategies; print(len(list_strategies()))"`; aggregate of 94 stats JSON files
- Result: PASS
