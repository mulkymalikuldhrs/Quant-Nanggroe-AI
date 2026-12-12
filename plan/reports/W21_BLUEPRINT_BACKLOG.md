# W21 Blueprint backlog — batch disposition (2026-11-30)

Source of truth: `docs/qna_strategy_research_implementation_blueprint.md` (§11 batches 0–7,
§3.9/§3.10 primitive catalogue). Batch 0 was executed 2026-11-28 and is recorded in
`plan/UNIFIED_MASTER_PLAN.md` §42 with artifacts under `plan/inventory/`. This file maps
every remaining batch to concrete ledger tasks or an explicit non-goal.

## Disposition per batch

| Batch | Disposition | Ledger task(s) | Blocked on |
|---|---|---|---|
| 0 — inventory & dedup | DONE 2026-11-28 (153 classes, 160 registrations, 96 live names). Residual: no family mapping. | T21.5 (pilot) | — |
| 1 — Priority A baselines (TSMOM, short-term mean reversion) | MAPPED — implementation, strictly behind contract + authenticity gate. | T21.3 → T21.4 | T21.2 |
| 2 — carry/relative value with real financing data | NON-GOAL now: no funding/swap/futures-curve dataset in the repo. Do not fabricate proxies. | none | founder data decision |
| 3 — microstructure (OFI/VPIN) | NON-GOAL: only OHLCV is held; order-book claims are forbidden until event data exists (blueprint §11.3). | none | founder data decision |
| 4 — fundamentals/events | NON-GOAL: no point-in-time fundamentals feed; COT proxy exists (`cot_strategy.py`) but with known provider-failure defects (T18.3, done as failure-path coverage only). | none | founder data decision |
| 5 — advanced ML/portfolio | PARTIAL: portfolio-constraint layer is engineering, not research, and is a prerequisite for any ensemble. ML baselines wait for Batch 1 evidence. | T21.4 | T21.1–T21.3 |
| 6 — specialized alternatives (options surface, Hawkes, SMC/ICT) | DEFERRED: options data absent; Hawkes/SMC modules exist (`hawkes_momentum.py`, ICT family) but need Batch-1-grade validation first. | none | T21.4 |
| 7 — rare primitives (§3.9/§3.10) | MAPPED as triage, not implementation. Existing modules: `hawkes_momentum`, `amihud_reversal`, `entropy_strategy`, `hurst_exponent`, `kalman_filter`, `ewma_vol` (strategies), `almgren_chriss` (execution). OHLCV-compatible metrics (#61 Yang-Zhang, #63 HAR-RV, #64 Bipower, #50 FracDiff, #96/#97 CUSUM/Page-Hinkley, #181–#183 PSR/PBO/Haircut) route to `engine/backtest/metrics.py` / `engine/risk/`, never `StrategyRegistry`. | triage artifact in W21 backlog scope (below) | T21.2 |

## Ledger tasks registered for this wave (W21)

- **T21.1** — this mapping file + `plan/UNIFIED_MASTER_PLAN.md` §44 section (the integration of record).
- **T21.2** — data-authenticity gate wired into the research/backtest path, fail-closed (`engine/data/authenticity.py` exists with unit tests but had no production caller at inspection 2026-11-30).
- **T21.3** — experiment-contract validator (blueprint §12 identity/hypothesis/data/trials).
- **T21.4** — portfolio hard-constraint layer as pure functions (blueprint §8), prerequisite for Batch 5.
- **T21.5** — family consolidation pilot on the `fibonacci_*` cluster (6 sibling modules, fan/retracement confirmed near-duplicates), alias-preserving.

## Explicit non-goals (this wave)

- No strategy is admitted, promoted, or added to `data/trading_permission.json`.
- No new strategy file per indicator; families only (blueprint §10).
- No implementation of Batch 2/3/4 data families without a founder-approved data decision.
- No implementation of Batch 7 primitives; only the routing rule and triage.
- Capital remains **NO-GO**; all outputs are research artifacts, not trading evidence.
