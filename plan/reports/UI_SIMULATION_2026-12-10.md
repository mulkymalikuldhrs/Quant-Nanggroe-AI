# UI Simulation, Charts, and Monte Carlo — 2026-12-10

> **Register, not a plan of record.** Execution tasks go in `plan/qna_plan.json`.

## What exists

- `dashboard/src/app/projection/page.tsx` already states the rule: a
  compounding projection runs only on a measured broker balance and a
  user-supplied rate. An absent balance renders "—" and projects nothing; the
  rate box starts empty. This is the template for every simulated view.
- `dashboard/src/app/backtest/page.tsx` drives real backtest endpoints.
- 46 pages exist; charts are local components.

## What must not change

A simulation is labelled a simulation at the point of display. It must never
read as a forecast, an expected return, or evidence for capital. Unknown stays
unknown: no synthetic price series, no filled-in performance, no Monte Carlo
that hides its seed or its assumption set.

## Work items

1. **Monte Carlo over a measured trade list, not a synthetic one.**
   Input: a real backtest/journalled trade sequence. Output: distribution of
   terminal equity with the seed, path count, resampling method, and cost model
   shown next to the chart. If the trade list is empty or unreconciled, the
   panel says so and draws nothing.
2. **Equity-curve and drawdown charts from the same measured series**, with
   the source endpoint named in the card subtitle.
3. **Scenario table, not a single "expected" line.** Show median, 5th/95th
   percentile, max drawdown, and ruin probability; state that these are
   properties of the sample, not of the future.
4. **Reconciliation badge.** If the journal rows behind the curve are not
   broker-reconciled, the chart carries the same warning the rest of the UI
   uses; performance from unreconciled rows is not an input to admission.
5. **Server-side computation.** Monte Carlo runs in one backend route with a
   bounded path count and timeout; the browser does not re-implement the model.
   Fail-closed: no data → 503/empty state, never fabricated paths.

## Gate

A simulation page ships when: the input is a real measured series, the seed and
assumptions are visible, an empty input renders an empty state, and a test
proves no synthetic data is generated when the source is missing.
