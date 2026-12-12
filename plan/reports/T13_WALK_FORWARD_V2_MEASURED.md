# T13.2 / T13.3 — Measured Walk-Forward Outcome (v2 gate)

**Date**: 2026-11-25
**Verdict**: **MEASURED FAIL** — no strategy reaches PF >= 1.30 on >= 200 trades, net basis.
**Capital**: stays **NO-GO**. `data/trading_permission.json` unchanged (`strategies: {}`).

---

## 1. Command and isolation (T13.2)

```bash
cd /c/qna_main && WF_STATS_DIR='C:/qna_tmp_t133/stats' \
  WF_REGISTRY_PATH='C:/qna_tmp_t133/reg.json' \
  PYTHONPATH= .venv/Scripts/python.exe scripts/run_wf_validation.py
```

Isolation proof — the production evidence tree was never written:

| path | before | after |
|---|---|---|
| `data/strategy_stats_prefix_fix/` | 94 files | 94 files |
| `data/walk_forward_registry_prefix_fix.json` | mtime 2026-11-25 00:02 | unchanged |
| `data/oos_evidence/` | empty | empty |

Runner output (verbatim tail):

```
DONE in 315s
stats files written: 94 -> C:\qna_tmp_t133\stats
validated (measured, fail-closed gates all passed): 19
registry saved: C:\qna_tmp_t133\reg.json (94 strategies)
```

Provenance (verbatim head):

```
Data: BTC-USD 730 daily bars 2024-11-25 .. 2026-11-24
Provenance: source=validated_cache file=C:\qna_main\data\cached_ohlcv\BTC-USD_1d.tradeable.csv audit=CLEAN redownload=False
Strategies registered: 94
WF folds: 7
```

Costs are **inside** the net leg: `scripts/run_wf_validation.py:660-670` applies
`apply_slippage` on entry and exit and subtracts `calc_commission` on both legs;
the gross leg (line 687) is reported separately so a reader can see what costs
removed. The `test_max_dd` / `oos_trades` figures below are therefore net.

## 2. Outcome distribution (94 strategies)

| status | count |
|---|---|
| `ERROR_UNMEASURED` | 61 |
| `validated` | 19 |
| `insufficient_trades_per_fold` | 6 |
| `oos_not_consistent` | 5 |
| `degenerate_oos` | 3 |

"validated" is the runner's fail-closed label (folds measured, no gate fault). It
is **not** admission: admission additionally requires PF >= 1.30 and >= 200
trades, and no strategy is close.

## 3. The best candidate, measured (T13.3 metrics)

`hedge_fund_stat_arb` — 7 folds, the only strategy with a positive average OOS
Sharpe (+1.2709):

| metric | measured | gate | verdict |
|---|---|---|---|
| OOS trades (sum of folds) | **54** | >= 200 | FAIL |
| OOS profit factor | **not computable as a pass** — per-fold OOS Sharpe signs are `[14.19, -5.31, -2.21, +0.53, -4.17, -0.79, +6.66]`, i.e. 3 of 7 folds positive | >= 1.30 | FAIL |
| net basis | yes (slippage + commission both legs) | required | PASS |
| worst fold drawdown | **-24.68%** (f1) | — | recorded |
| fold drawdown dispersion | `[-4.1, -24.7, -18.7, -13.4, -14.4, -9.9, -5.1]` % | — | recorded |

Full per-strategy table (all 32 non-`ERROR_UNMEASURED` strategies) is in
`plan/reports/T13_WALK_FORWARD_V2_MEASURED_TABLE.md`.

## 4. Why this is a real result and not a tuning failure

T12.3 (guard-only tuning) produced a **null diff** — see
`plan/reports/T12_3_GUARD_TUNING_MINIMAL_DIFF.md`. Nothing was loosened to make
this pass, and nothing will be: the thresholds are fixed at PF >= 1.30,
>= 200 trades, net basis. The binding constraint is **data**, not code:

- one asset (BTC-USD), 730 daily bars, 7 folds of 63 test bars;
- 54 OOS trades for the best strategy — the 200-trade gate needs roughly 4x the
  sample, which 730 bars cannot supply at this trade frequency;
- `data/oos_evidence/` is empty (T4.2 blocked), so no v2 evidence file exists to
  promote.

A measured FAIL is recorded here as the outcome. It is not converted into a pass
by loosening thresholds, substituting gross for net, or cherry-picking folds.

## 5. What would flip this

1. More OHLCV (multi-asset or higher timeframe) so a fold produces enough trades
   for >= 200 OOS — needs the MT5 backfill (T3.3 blocked) or a second data source.
2. Then `scripts/run_wf_validation.py` re-run, `data/oos_evidence/<name>_wf_v2.json`
   written, and only then `scripts/promote_strategy.py` (still missing — T13.4).