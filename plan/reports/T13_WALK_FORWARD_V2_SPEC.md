# T13 Walk-Forward v2 Spec

## T13.1 Hypothesis sheet per new strategy idea

Required fields (all mandatory; missing any = rejected):

- `edge_definition` — precise, testable claim of the edge (e.g. "opening range breakout continuation").
- `market_condition` — regime in which the edge is expected to work (trend/range/volatility band).
- `invalidating_condition` — what observation kills the premise (e.g. PF < 1.0 in trending regimes).
- `measurement_plan` — exact WF config, fold scheme, costs, asset/timeframe.
- `kill_criteria` — numeric thresholds and sample sizes that trigger abandonment.

Sheet lives at `docs/hypothesis/<id>.md`. A sheet is rejected if any field is missing, untestable, or asserts performance without evidence.

Worked example (strategy does not exist yet): `docs/hypothesis/opening_range_breakout.md` for `opening_range_breakout_v1` — edge: intraday opening-range breakout continuation on BTC-USD daily proxy; condition: trending days; invalidation: PF<1.0 in range days; measurement: 252/63 anchored folds net basis; kill: PF<1.10 over 100 trades.

## T13.2 Isolated micro-backtest

Isolation: separate data dir (`WF_CACHE_DIR`), separate stats dir (`WF_STATS_DIR`), separate registry (`WF_REGISTRY_PATH`), no writes to `data/strategy_stats_prefix_fix` (default refused unless `--overwrite`). Robustness-over-single-run: report per-fold dispersion, not single run.

Metrics to report: max drawdown, net-basis profit factor, trade count, per-fold dispersion (std of fold PF). Env vars in `scripts/run_wf_validation.py:83-87`: `WF_STATS_DIR`, `WF_REGISTRY_PATH`, `WF_CACHE_DIR`.

## T13.3 Walk-forward evidence v2 gate

Pass rule: PF >= 1.30, >= 200 trades, net basis (`scripts/run_wf_validation.py` backtest net metrics; `data/trading_permission.json` promotion_criteria).

A MEASURED FAIL is a valid, recordable outcome. It must be recorded as-is and must NOT be converted into a pass by loosening thresholds, substituting gross for net, or cherry-picking folds. Thresholds are fixed.

Exact command producing numbers:
`python scripts/run_wf_validation.py --overwrite` (with isolated env vars for micro-backtest; default run writes `data/strategy_stats_prefix_fix` / `data/walk_forward_registry_prefix_fix.json`).

JSON field names written: registry records per-strategy OOS fields; evidence JSON `oos_profit_factor`, `oos_trades`, `oos_profit_factor_basis` (see `data/trading_permission.json` withdrawn entries, schema v2).

## T13.4 promote only via promote_strategy.py

`scripts/promote_strategy.py` is MISSING (verified: not in worktree, not in `git log --all --diff-filter=D`). Required spec (do NOT write script):

CLI: `python scripts/promote_strategy.py <strategy_name> --evidence <path>` (proposed). Inputs: strategy name registered in WF registry, evidence JSON path under `data/oos_evidence/`, trade list with sha256. Validation order: (1) strategy registered; (2) evidence file exists and schema v2; (3) PF>=1.30 net, trades>=200; (4) trade_list_sha256 matches; (5) no duplicate. Invariant: `scripts/promote_strategy.py` is the ONLY writer of `data/trading_permission.json`. All other code reads it.