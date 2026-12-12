# Canonical Backtest Gate — Evaluator v4 (2026-12-11)

> **SUPERSEDED by [`GATE_CANONICAL_V5_2026-12-11.md`](GATE_CANONICAL_V5_2026-12-11.md).**
> Evaluator v5 fills at the next bar's open; v4 filled at the signal bar's close. Under v5 the
> single v4 pass (`probability_distribution`, Sharpe 0.785) flips to **Sharpe −2.224, return
> −91.48 %**, and two previously unmeasured rows pass (`msnr` 0.606, `msnr_alchemist_pro`
> 2.448). Do not cite any number on this page as current; it is kept as the record of the v4
> measurement.

Measurement report only. It does not admit a strategy, change capital status, or authorize
execution. Capital remains **NO-GO**.

## Run identity

| Field | Value |
|---|---|
| Command | `QNA_LIVE_TRADING=0 .venv/Scripts/python.exe scripts/backtest_gate_all.py --cache data/cached_ohlcv/BTC-USD_1h.tradeable.csv --interval 1h --period 730d --budget 4800 --per 40` |
| Exit | 0 (wall time 2716.02 s) |
| Artifact | `results/gate_status.json` |
| Evaluator | `evaluator_version: 4` |
| Instrument | `symbol: "BTC-USD"` (derived from the cache filename) |
| Interval | `1h` → 8760 bars/year |
| Cost model | `cost_bps_per_side: 2.0` |
| Trade floor | `min_trades: 30` |
| Evaluated | 116 of 116 registered |

The previous report label `GATE_CANONICAL_V3` is superseded: v3 applied the M15 annualization
constant (35 040) to an hourly cache and published the data under `EURUSD=X`.

## Result

```
Backtest: 1/116 pass gate (evaluated 116)
```

| Status | Count |
|---|---|
| `ok` | 56 |
| `budget_limited` | 28 |
| `no_trades` | 20 |
| `insufficient_trades` | 12 |

The only passing row:

| Strategy | Sharpe | Return | Max DD | Trades | Entry signals | Cost |
|---|---|---|---|---|---|---|
| `probability_distribution` | 0.785 | 55.25 % | −22.52 % | 4321 | 14853 | 2.0 bps/side |

`probability_distribution` previously reported Sharpe 1.571 under v3. The ratio is
$1.571 / 0.785 \approx 2.0 = \sqrt{4}$, exactly the 1h→M15 annualization inflation. The pass is
real under v4 (Sharpe > 0.5, trades > 30), but it is measured on a cache flagged corrupt and
`venue_provenance: UNVERIFIED`; it is **not** admission evidence.

## Defects corrected by v4

1. **Interval-independent annualization.** `ANN = 35040` (M15) was applied to a 1h cache,
   inflating every annualized Sharpe by $\sqrt{4}$. `BARS_PER_YEAR` now maps 1m/5m/15m/30m/1h/4h/1d;
   an interval absent from the map raises `GATE_INTERVAL_UNSUPPORTED` instead of guessing.
2. **Instrument mislabel.** The report symbol is now `--symbol` or the cache filename prefix
   (`BTC-USD_1h.tradeable.csv` → `BTC-USD`). A hardcoded `EURUSD=X` had published BTC
   measurements under the wrong instrument.
3. **Incomplete artifact.** v3 `results/gate_status.json` lacked `n_evaluated`, `n_pass`, `pass`,
   `cost_bps_per_side`, `min_trades`, and `evaluator_version` because the final `meta` write did
   not land. v4 carries all ten top-level keys, verified by re-reading the file.
4. **Mixed-version resume.** `EVALUATOR_VERSION = 4` invalidates every older record; all 116 rows
   now carry `evaluator_version: 4`.

## Regression test

`tests/test_backtest_gate_annualization.py` — 5 passed. Covers 15m/1h annualization, symbol
inference for BTC and EURUSD caches, explicit-symbol precedence, rejection of an unknown
interval, and `fold_metrics` Sharpe ratio 1h:15m = `pytest.approx(2.0, rel=1e-3)`.

## Tuning triage (screen-only, no tuning attempted)

The 116 rows split into causes that need different work; treating them as one
"55 failures" bucket would send effort to the wrong place.

| Group | Rows | What it means | Next action |
|---|---:|---|---|
| Pass | 1 | `probability_distribution`, DD −22.52 % | OOS on admissible data |
| `ok`, ≥200 trades | 40 | Evaluated; gate metric failed | Tuning candidates |
| `ok`, 30–199 trades | 15 | Above the 30-trade floor, thin sample | Not a tuning target |
| `insufficient_trades` | 12 | <30 closed trades | Cannot infer |
| `budget_limited` | 28 | 512-bar budget expired before evaluation | Re-run with a larger budget |
| `no_trades` | 20 | Zero entries on this symbol/interval | Wiring/data defect, not parameters |

Among the 40 adequate-sample failures, three are near the gate boundary:
`ict_ote` (Sharpe 0.603, return 39.04 %, DD −28.56 % — only DD fails),
`market_anomalies` (Sharpe 0.003, DD −30.65 %), and `camarilla_pivot`
(Sharpe −0.169, DD −37.58 %). Relaxing or re-tuning the DD threshold after
seeing these rows would be selection bias, so no threshold was changed and no
parameter grid was run. Tuning on the current cache would also produce
overfit numbers from data already flagged `CORRUPT`/`UNVERIFIED`; the
pre-registered grid must run on admissible data.

## Standing caveats

- Data cache `BTC-USD_1h.tradeable.csv` is recorded corrupt (7 holes, 17 317 bars) with
  `venue_provenance: UNVERIFIED`. Any Sharpe derived from it is a measurement, not independent
  reproduction.
- PBO has no producer; DSR at three trials collapses to PSR. Neither gate is satisfied.
- `budget_limited` (28) means the 512-bar evaluation budget truncated the sample, not that the
  strategy has no edge; those rows are unevaluated, not failures to be re-labelled.
- 1/116 passing rows is **not** a portfolio, a strategy admission, or a go-live signal.
- Rust was not compiled (disk below the 6.0 GB gate). Nothing was committed.
