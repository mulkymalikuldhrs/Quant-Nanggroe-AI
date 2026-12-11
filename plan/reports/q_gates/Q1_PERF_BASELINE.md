# Q1_PERF_BASELINE.md — Deterministic Behaviour and Timing Baseline

Generated: 2026-11-25

## Deterministic baseline

| Fact | Value |
|------|-------|
| Generator | `scripts/r0_baseline.py` |
| Baseline file | `plan/reports/r0_baseline.json` |
| SHA-256 | `fa4f9fa9439db3eaa7748f3fb9ef8c1726533ed4ca8512d32e49586bdb9d60a5` |
| Baseline sections | 9 (`backtest_engine`, `execution_simulator`, `factor_pipeline`, `factor_registry`, `performance_metrics`, `strategy_lifecycle`, `strategy_registry`, `trading_permission`, `metadata`) |
| Seed | `12648430` (`0xC0FFEE`) |
| Dataset | 250 daily bars × 3 synthetic symbols, UTC, 2024-01-01 |
| Precision | ratios 1e-6; prices/equity 1e-8; counts exact |
| `--check` result | **exit 0** — `OK: baseline matches` |
| Observed wall time | ~34.5 s (Windows, `.venv` Python 3.11.15) |

The baseline exercises the real engine entry points, not mocks: backtest engine,
execution simulator, performance metrics, factor pipeline/registry, strategy
registry/lifecycle, and the trading-permission evaluator.

## Factor warnings captured

`academic_carhart_mom` and `academic_hml` were skipped because their output was
>95% NaN (`nan_ratio=1.000`). The baseline still passes, but those factors are
non-functional in this synthetic run and must not be presented as live factors.

## Reproducibility limits

- Wall time is machine-dependent; only the JSON values are the contract.
- The baseline proves deterministic Python behavior, not trading edge.
- A Rust port must reproduce the JSON within the stated precision before any
  Q7 parity claim.

## Gate evidence
- Gate: Q1
- Generated: 2026-11-25
- Commands: `python scripts/r0_baseline.py --check`; `sha256sum plan/reports/r0_baseline.json`
- Result: PASS
