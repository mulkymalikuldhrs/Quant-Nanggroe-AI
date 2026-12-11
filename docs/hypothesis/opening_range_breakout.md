# Hypothesis — `opening_range_breakout_v1`

> Template: `docs/STRATEGY_DOSSIER_TEMPLATE.md`. Status: **UNMEASURED** — no
> evidence file exists, so nothing here is a performance claim. Every field is
> filled from the design, not from a backtest.

| field | value |
|---|---|
| `id` | `opening_range_breakout_v1` |
| `edge_definition` | On a daily bar, when the first-quarter range (bars 0-2 of the session) is broken to the upside with above-median volume, the continuation resolves in the breakout direction more often than the unconditional base rate. The claim is about *conditional frequency*, not magnitude. |
| `market_condition` | Trending or high-volatility sessions, measured by `adx` above its median and realised vol in the top tercile of the trailing 252 bars. The edge is **not** claimed in range-bound, low-volatility sessions. |
| `invalidating_condition` | Any of: (a) continuation frequency in the breakout direction <= unconditional base rate over 100+ measured sessions; (b) net PF < 1.0 after slippage + commission on both legs; (c) the effect disappears when the volume filter is removed, i.e. the volume filter was doing no work. |
| `measurement_plan` | Walk-forward, 252-bar train / 63-bar test, 5-bar purge, 7 anchored folds, `scripts/run_wf_validation.py`, net basis (slippage + commission both legs), gross reported alongside. Isolated run via `WF_STATS_DIR` / `WF_REGISTRY_PATH` / `WF_CACHE_DIR` so production evidence is untouched. |
| `kill_criteria` | Abandon if, after >= 200 OOS trades: net PF < 1.10, or the 3-fold-dispersion of fold PF has std > 0.5, or the sign of the effect flips between the first and second half of the sample. |

## Falsification order

1. Measure the unconditional base rate first. If the conditional frequency does
   not beat it, stop — no backtest is run.
2. Only then run the isolated walk-forward.
3. A **measured FAIL is a valid result** and is recorded as such
   (`plan/reports/T13_WALK_FORWARD_V2_MEASURED.md`); thresholds are never loosened
   to convert it into a pass.

## Provenance of this sheet

Design-only. No measurement exists on this machine for this strategy: the only
OHLCV available is `data/cached_ohlcv/BTC-USD_1d.tradeable.csv` (730 daily bars),
and `data/oos_evidence/` is empty. Admission, if ever, is exclusively via
`scripts/promote_strategy.py` (currently missing — see
`plan/reports/T13_WALK_FORWARD_V2_SPEC.md` §T13.4).