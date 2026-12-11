# Q6_INVENTORY.md — Inventory, LOC, and Measured Bottlenecks

Generated: 2026-11-25

## Code size (measured)

| Tree | Files (`.py` / `.ts` / `.tsx`) | Lines |
|------|-------------------------------|-------|
| `quant_nanggroe/` | 1,017 | 235,616 |
| `scripts/` | 157 | 41,136 |
| `tests/` | 180 | 50,159 |
| `dashboard/src/` | 271 | 45,340 |

## Deterministic baseline

```
python scripts/r0_baseline.py --check → OK: baseline matches, exit 0
```

- `plan/reports/r0_baseline.json`, SHA-256
  `fa4f9fa9439db3eaa7748f3fb9ef8c1726533ed4ca8512d32e49586bdb9d60a5`
- 9 sections; seed `0xC0FFEE`; 250 bars × 3 synthetic symbols.
- Real engine entry points, no mocks.
- Two factors are non-functional in the synthetic run:
  `academic_carhart_mom`, `academic_hml` (>95% NaN).

## Measured bottlenecks

### 1. Import graph dominates startup

```
python -X importtime -c "import quant_nanggroe.engine.backtest.walk_forward"
→ cumulative 7,416,754 µs (7.42 s)
   quant_nanggroe.engine.backtest.fama_french   4,204,228 µs
   quant_nanggroe.engine.backtest               7,416,196 µs
```

`fama_french` alone pulls scipy/statsmodels transitively for 4.2 s while the
import itself needs 8.8 ms.

### 2. Baseline is import- and filesystem-bound

```
python -m cProfile -s tottime scripts/r0_baseline.py --check
→ 4,302,961 calls in 22.384 s (profiled; 15.9 s unprofiled)
```

| Hotspot | tottime |
|---------|---------|
| `io.open_code` (2,516 calls) | 4.34 s |
| `nt.stat` (10,649 calls) | 1.85 s |
| `marshal.loads` (2,516) | 1.05 s |
| `importlib find_spec` cumulative | 2.42 s |

The synthetic backtest over 250 bars is not a measurable hotspot. The cost is
loading 1,000+ modules, not numerical work.

### 3. Strategy wiring

`WIRED 96/96 engine strategy providers` on every app/script start. Registration
is cheap individually; the aggregate import fan-out is not.

## What is *not* measured

- No production-scale backtest benchmark (millions of bars).
- No order-path latency under broker load.
- No memory profile.
- No database query profile (journal queries are small).
- No dashboard render benchmark.

Any Rust justification would need a compute-bound workload that this profile
does not show. The dominant cost is Python import/filesystem behavior, which a
selective port would only make worse by splitting the runtime.

## Gate evidence
- Gate: Q6
- Generated: 2026-11-25
- Commands: `python scripts/r0_baseline.py --check` (exit 0); `python -m cProfile -s tottime ...`; `python -X importtime ...`; line counts
- Result: PASS
