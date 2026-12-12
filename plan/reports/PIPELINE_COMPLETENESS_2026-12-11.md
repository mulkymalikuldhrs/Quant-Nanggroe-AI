# Pipeline Completeness — 2026-12-11

> Evidence report, not a plan. Read-only measurement of the intended lifecycle
> in `AGENTS.md` §4 against the current worktree at `reconstruct_rust`
> (`a372ad989`, dirty). Status words mean: **LIVE** = reachable from a runtime
> entry point and measured; **PARTIAL** = reachable with a known gap; **ABSENT**
> = no implementation. This report does not authorize capital. **NO-GO.**

## Lifecycle table

| # | Stage | Implementation | Measured evidence | Status |
|---|---|---|---|---|
| 1 | Data intake | `quant_nanggroe/data/providers/`, `data_manager.py`, `scripts/fetch_real_ohlcv.py`, `data/cached_ohlcv/` | 11 cache CSVs load after the loader normalisation (`tests/test_walkforward_cache_loader.py`, 4 passed). `fetch_real_ohlcv.py` injects random volume into the "observed" cache. | PARTIAL |
| 2 | Quality / provenance | `quant_nanggroe/engine/data/authenticity.py`, `*.provenance.json` sidecars, `audit_ohlcv` | `BTC-USD_1h.tradeable.csv.provenance.json`: sha256 matches, 17,317 rows, `venue_provenance: UNVERIFIED`, `synthetic_volume: UNKNOWN`, `admission_eligible: false`. | PARTIAL |
| 3 | Research / hypothesis | `quant_nanggroe/research/experiment_contract.py`, `lers_research.py`, `engine/factors/rdagent_factor_adapter.py`, agentic adapters | Contract module exists; no enforced registry requires a pre-registered hypothesis before a strategy joins the registry. | PARTIAL |
| 4 | Experiment | `engine/backtest/engine.py`, `hyperopt.py`, `auto_tune.py`, `scripts/backtest_gate_all.py` | 116 strategies evaluated; `results/gate_status.json` `n_evaluated 116`, `n_pass 2` (v5, next-bar-open). | LIVE |
| 5 | Backtest | `engine/backtest/backtester.py`, `metrics.py`, `execution.py` | Same evaluation run; in-sample screen only. | LIVE |
| 6 | Walk-forward / OOS | `scripts/walkforward_runner.py`, `scripts/build_oos_evidence_v2.py`, `run_walk_forward_evidence.py` | Fresh 2026-12-11 run: 116/116 strategies × 4 windows, `results/walkforward_all_2026-12-11.json`, 318.8 s. 29/116 positive test Sharpe; best 0.4083. | LIVE |
| 7 | Independent validation | `scripts/check_validation.py`, `walk_forward_validator.py`, `promote_strategy.py` | 0/3 OOS candidates admissible; stored evidence `GATE_FAILED`, no `trade_list`, no DSR, no PBO value. | PARTIAL |
| 8 | Strategy review | `engine/council_integration.py`, `/api/council/*`, `engine/tautology_gate.py` | Council routes are mounted; no admission decision is written by the council. Review is advisory. | PARTIAL |
| 9 | Human admission | `engine/strategies/registry.py` lifecycle ledger (`CANDIDATE`→`PAPER`→`LIVE`), `data/trading_permission.json` | 96 CANDIDATE rows, 0 admitted; permission map `BLOCKED_ALL`. | PRESENT, unused |
| 10 | Portfolio / risk allocation | `engine/portfolio/` (`risk_budget.py`, `covariance_risk.py`, `optimizer.py`), `engine/risk/` | `optimizer.py` raises on import (`pypfopt` undeclared); allocation is not in any order path today. | PARTIAL |
| 11 | Execution | `engine/execution/manager.py`, `order_gateway.py`, `connectors/mt5_broker.py`, `connectors/mt5x_broker.py` | Gateway re-proves kill switch, admission, permission and `RiskManager` at `order_gateway.py:638-651`. `reduce_only` provenance closed 2026-12-11 (`tests/test_reduce_only_provenance.py`, 2 passed). Raw `mt5.order_send` outside sanctioned path: zero (`scripts/order_send_gate.py`, `ALLOWED={}`). `exchange/mt5_broker.py` remains a separate adapter with cached `account_type`. | PARTIAL |
| 12 | Broker reconciliation | `engine/journal_sync.py`, `engine/evolution/trade_journal_source.py` | No broker deal id is stored; `broker_reconciled` now means "every closed row has non-zero measured PnL", not reconciliation. 24/146 rows unresolved. | PARTIAL |
| 13 | Journal | `quant_nanggroe/data/qna_trade_journal.db` (canonical), `data/qna_trade_journal.db` (0-byte decoy) | 146 rows; `canonical_journal_path()` refuses the decoy. Split-brain remains on disk. | LIVE (canonical only) |
| 14 | Monitoring | `engine/monitoring/trade_monitor.py`, `engine/monitor_hub.py`, `quant_nanggroe/observability/` | Modules import; no measured alert-delivery evidence in this window. | PARTIAL |
| 15 | Evaluation / evolution | `engine/evolution/` (`performance_scanner.py`, `weight_updater.py`, `strategy_disabler.py`), `engine/agentic/autonomous.py` | Evolution cycles persist (`tests/test_evolution_cycle_persists.py`); weight changes gate on `broker_reconciled`, which is now stricter. No autonomous promotion. | PARTIAL |

## What is genuinely end-to-end

Only stages 4–6 have a measured, current run this campaign: evaluation,
backtest, and walk-forward. Every later stage is either advisory, unwired, or
blocked on evidence. The chain cannot admit a strategy today: the best
walk-forward test Sharpe is 0.4083, OOS admission is 0/3, and the only two
gate-passing rows are in-sample screens (`msnr`, `msnr_alchemist_pro`), the
second of which is a look-ahead suspect.

## Gaps that break the intended chain

1. **No hypothesis gate.** A strategy can be registered without a falsifiable
   hypothesis, null, benchmark, or pre-registered grid; `experiment_contract.py`
   exists but is not a required step in `registry.py`.
2. **Data provenance is self-declared.** The sidecar labels the OOS cache
   `UNVERIFIED` and `admission_eligible: false`; the loader still accepts it.
3. **Validation cannot produce admissible evidence.** The v2 builder writes no
   `trade_list` and stores no DSR/PBO value for the three candidates.
4. **Allocation is not in the order path.** Portfolio modules are libraries;
   `optimizer.py` is import-broken because `pypfopt` is undeclared.
5. **Reconciliation is not reconciliation.** No broker deal id, no per-deal
   match; 24 rows are unresolved and must stay unresolved.
6. **Autonomy stops at advice.** Autonomous loops may propose weight changes
   and disable strategies; they cannot promote, widen risk, or clear a halt.

## Verification

- `results/gate_status.json` (v5, 2026-12-11), `results/walkforward_all_2026-12-11.json`.
- `tests/test_walkforward_cache_loader.py` (4 passed),
  `tests/test_reduce_only_provenance.py` (2 passed),
  `tests/test_evolution_broker_reconciled.py` (negative controls included).
- `data/oos_evidence/*.json` read directly with `jq` for schema and verdicts.
- `data/cached_ohlcv/BTC-USD_1h.tradeable.csv.provenance.json` and `sha256sum`
  compared byte-for-byte.

Capital remains **NO-GO**. Nothing here is an admission, a readiness claim, or
authorization to trade.
