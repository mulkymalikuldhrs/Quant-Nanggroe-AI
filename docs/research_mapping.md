# RISET → QNA Research Mapping

**Date:** 2026-12-04
**Status:** Proposal register. No strategy promotion, no permission change,
no `GateEvidence`, no live authorization.
**Capital:** NO-GO.
**Inputs:** seven arXiv papers and nine local research notes under
`C:\Users\Hi\Desktop\RISET\`.
**Current QNA evidence base:** BTC-USD daily OHLCV, 1,825 bars,
2021-12-04 → 2026-12-02, `data/cached_ohlcv/BTC-USD_1d.tradeable.5y.csv`,
sha256 `bc0ae406c1760b9d18b2cd7fcdb770ac63e2e0c4253a40edf263b6a704b8b065`,
authenticity audit CLEAN (`data/strategy_campaign/audit5y.json`).

## Decision rule

A paper becomes a QNA experiment only when all four exist:

1. a falsifiable hypothesis with a null and a benchmark;
2. the input data in-repo, at a stated frequency and coverage;
3. a cost and execution model that can represent the paper's mechanism;
4. a pre-registered grid and a held-out window fixed before results.

Anything else stays a proposal. A paper's reported Sharpe is not a QNA result.

## Matrix

|Paper|Mechanism worth testing|Required data|QNA fit|Verdict|
|---|---|---|---|---|
|2610.22522 — Agentic AI in Automated Markets|Three reward-shaped archetypes (rational, manipulator, herd); stress frequency/persistence; SHAP attribution|Hourly OHLCV + volume; cross-asset returns|QNA has daily BTC only; no cross-section; RL training data thin|**PROPOSAL — feature proxy only**|
|2610.23749 — From Alpha to Execution|Sharpe-optimal execution horizon; concave impact; Hurst-scaled schedule; 10–17% envelope-cost saving vs TWAP|Order size, volume, impact proxy, forecast horizon; intraday fills for schedule|QNA has daily volume; no fills/impact calibration; execution is gateway-bound|**PROPOSAL — horizon model, not implementation**|
|2610.26456 — RegimeRank|Sector ranking on forward Sharpe; macro cross-attention; cross-sector self-attention|Weekly S&P 500 sector panel + macro factors, 2002–2024|QNA has no sector panel, no point-in-time fundamentals, no benchmark-relative mandate|**BLOCKED — data gap**|
|2610.28075 — GB electricity imbalance|Non-physical speculative imbalance and system cost|GB settlement-period data|Not a financial instrument QNA trades|**OUT OF SCOPE**|
|2610.30564 — When News Gets Old|Eight-week news-age filter vs age-aware policy; LLM extraction from SEC filings|Point-in-time SEC filings + publication/arrival timestamps + news pipeline|QNA has no news ingestion, no SEC filing store, no point-in-time archive|**BLOCKED — data gap**|
|2610.31074 — Directionally Correct Views|Black–Litterman-style view blending; Sharpe monotone and concave in view strength λ; simple Markowitz matches end-to-end ML after costs|Multi-asset return panel + covariance; views with timestamps|QNA can build the estimator, but current campaign is single-asset BTC|**PROPOSAL — portfolio module, not strategy**|
|2610.31141 — Intraday Forecasting / Liquidity Provision|Trader-flow predictability; passive vs aggressive P&L decomposition|Full LOB events with trader identity, five stocks, five days|QNA has no LOB, no trader IDs, no millisecond timestamps|**BLOCKED — data gap**|

## What is actually testable now

### 1. Execution-horizon diagnostic (2610.23749)

QNA cannot reproduce the paper's schedule without fills and impact data. It can
test the weaker, falsifiable claim on daily bars:

- **H-E1:** For a fixed signal and holding period, realized net Sharpe is flat
  over a wide range of assumed entry delays.
- **Null:** Sharpe is unchanged across delays.
- **Data:** existing BTC-USD daily bars and volume; delay modeled by shifting
  the entry bar, not by fabricating intraday fills.
- **Falsifier:** a monotone, economically large Sharpe loss outside the paper's
  predicted flat region.
- **Limit:** this tests sensitivity to delay, not the paper's optimal schedule.

Do not claim the 10–17% cost saving; that requires a schedule and impact model
QNA does not have.

### 2. View-strength monotonicity (2610.31074)

Testable only after QNA has a multi-asset panel. The estimator itself is
deterministic and small:

- **H-V1:** Blending a directionally correct view with weight λ raises
  realized Sharpe monotonically, with diminishing returns near λ = 1.
- **Null:** Sharpe is flat in λ.
- **Data gap:** at least two assets with a common calendar, returns after
  costs, and a covariance estimator. BTC-only cannot test it.
- **Negative control:** a deliberately anti-correlated view must reduce Sharpe.

No promotion follows from a monotone curve; the paper's own experiments use
future information to construct the view and say so.

### 3. Archetype attribution proxy (2610.22522)

The paper's RL agents need more data than QNA has. A cheaper proxy is a
descriptive feature set, not a trading strategy:

- daily momentum (24 h/7 d equivalent on daily bars),
- drawdown from 30-day peak,
- cross-asset return (needs a second asset),
- time-of-day is **not** available in daily bars.

Use SHAP only as a diagnostic on an existing model, never as evidence that an
archetype exists in QNA's market. Do not train a DQN on 1,825 daily bars and
call it the paper's result.

### 4. Local notes already aligned with QNA

`qna-strategy-research-synthesis.md` reaches the same conclusion as the
repository evidence: close safety/validity gaps before adding strategy
families. Its priority order (baseline allocation, trend/Tsmom, pairs only with
multi-leg support, FX carry only with swap data) is consistent with the
`CANDIDATE` lifecycle. `strategy-fundamental-liquidity-anomalies-gaps.md`
proposes fundamental, liquidity, anomaly, and gap modules; QNA already has
`liquidity_filter`, `value_factor`, `quality_factor`, `market_anomalies`, and
`gap_trading` modules in the campaign. Treat those as candidates under test,
not as validated edges.

`macro-signal-correlation-matrix.md` lists VIX, US10Y, DXY, and NYSE
relationships. Those are hypotheses with stated approximate correlations, not
measured QNA evidence. Any macro overlay needs a point-in-time feed and a
regime-transition test before it can filter a strategy.

## Ledger entries (wave W28, created 2026-12-04)

Created on the founder's RISET-integration mandate. Creating a task does not
authorize trading, promotion, or data acquisition:

- `X-R1` is `ready`; it uses the existing 5-year BTC series.
- `X-R2`..`X-R6` are `blocked` on the data gaps named in the matrix.
- No task may edit `paper_state/strategy_registry.json`,
  `data/trading_permission.json`, `GateEvidence`, risk policy, or a kill switch.

|Task|Title|Depends on|Acceptance|Evidence path|
|---|---|---|---|---|
|X-R1|Delay-sensitivity diagnostic on the 5-year BTC series|None (data exists)|Pre-registered delay grid; all trials reported; null and benchmark included|`plan/reports/X_R1_DELAY_2026-12-04.md`|
|X-R2|Multi-asset panel acquisition and provenance|Data source decision|≥2 assets, common calendar, documented gaps, authenticity audit|`data/cached_ohlcv/` sidecars|
|X-R3|View-strength monotonicity estimator|X-R2|Monotone/concave result or explicit falsification; anti-view negative control|`plan/reports/X_R3_VIEWS_2026-12-07.md`|
|X-R4|News-age filter feasibility|News pipeline + SEC archive|Point-in-time timestamps, no look-ahead, eight-week cutoff reproduced|blocked until data exists|
|X-R5|Sector-panel ranking feasibility|Sector panel + macro factors|Panel coverage and purged CV documented|blocked until data exists|
|X-R6|LOB liquidity-provision study|LOB events with trader IDs|Not feasible on current data|closed — data gap|

Blocked tasks stay blocked until the named data exists or the founder approves
acquisition; a blocked task is not waived by this register.

## Hard exclusions

- No synthetic news, sector, LOB, or macro data may stand in for missing
  history.
- No paper Sharpe ratio may be quoted as a QNA expectation.
- No archetype, view, or regime result may promote a strategy, edit
  `paper_state/strategy_registry.json`, change `data/trading_permission.json`,
  or clear a kill switch.
- The current campaign's long-only harness bias applies to every comparison
  here: `run_backtest` skips `target_dir == -1`, so short-side mechanisms are
  untested.

## Recommended order

1. Finish and document the 115-strategy campaign on the 5-year series.
2. Run X-R1 only if the founder wants a paper-derived experiment now; it uses
   existing data and needs no new pipeline.
3. Acquire X-R2 before any portfolio/view work. Without a second asset, the
   Black–Litterman mechanism is untestable.
4. Keep X-R4, X-R5, X-R6 closed until their data exists. State the gap; do not
   substitute.
