# Strategy Research Backlog — 2026-12-10

> **Register, not a plan of record.** Executable work belongs in
> `plan/qna_plan.json`; narrative lives in `plan/UNIFIED_MASTER_PLAN.md`.

Source: `plan/reports/CAMPAIGN_2026-12-10.md` (115 strategies, BTC-USD daily,
single asset, long-only).

## Why this list is short

The campaign produced 3 candidates with OOS PF ≥ 1.30 and 6 more with positive
OOS Sharpe below that PF bar. 56 strategies traded fewer than 10 holdout trades
on this sample. Adding strategy files is not the bottleneck; pre-registered
hypotheses and multi-asset data are.

## Priority 1 — pre-register the three candidates

Each must be registered before new parameters are tried:

| Candidate | Hypothesis | Falsifier |
|---|---|---|
| `market_anomalies` | Calendar/anomaly effects persist out of sample on BTC daily | OOS PF < 1.30 on a second asset or a later window |
| `opening_range_breakout` | First-hour range breakout has positive expectancy after costs | OOS PF < 1.30 on 1h data with venue-verified feed |
| `calendar_month_effect` | Month-boundary effect is stable, not a single-year artifact | Effect absent in ≥ 50 % of yearly splits |

Rules: the full grid is declared up front; every variant is reported; the
holdout is touched once. A candidate that fails stays a candidate.

## Priority 2 — close the evidence blockers

1. Venue-verified, gap-free 1h feed. `data/cached_ohlcv/BTC-USD_1h.tradeable.csv`
   is CORRUPT (7 holes) and `admission_eligible: false`; no admission run may
   use it. The daily 5y file is CLEAN but single-asset.
2. CSCV/PBO producer (F-06). Without it, no strategy can pass `PBO_REQUIRED`.
3. Per-fold refit for walk-forward (WF_REFIT_PER_FOLD_REQUIRED). Frozen
   parameters are a robustness check, not an OOS refit.
4. Deflated DSR: map the real trial count, not the placeholder 3.
5. OOS sample floor: 200 trades. Current candidates have 52–154.

## Priority 3 — data breadth before strategy breadth

- Add a second and third asset with the same provenance contract.
- Add regime labels and test the three candidates per regime.
- Only then consider reviving the 56 inert strategies with the inputs they
  actually require (multi-symbol, fundamentals, news).

## Explicit non-goals

- No new strategy module until the three candidates have a registered
  hypothesis and the data blockers above have an owner.
- No tuning on the holdout.
- No profitability or admission claim from this campaign. Capital remains
  **NO-GO**.
