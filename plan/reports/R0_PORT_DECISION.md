# R0.4 Port / Keep Decision — Wave R

> **2026-12-04 addendum:** the founder authorized a bounded Wave R start. The
> execution scope is narrowed by `R0_Q6_3_DECISION_2026-12-04.md` and `R1_DRAWDOWN_PORT.md`.
> The directory matrix below remains the 2026-11-25 inventory; it is not a
> blanket authorization to port every `PORT` row.

**Generated:** 2026-11-25  
**Scope:** Top-level directories under `quant_nanggroe/`, `scripts/`, `dashboard/src/`  
**Evidence basis:** File/LOC counts, entry-point citations from `R0_RUST_BEHAVIOR.md`, importer analysis, R0.2 contract coverage

---

## Decision Rules

| Rule | Description |
|------|-------------|
| **R1 — Engine Core** | Directly cited in `R0_RUST_BEHAVIOR.md` with load-bearing behavior → **PORT** (must reproduce exact numeric outputs) |
| **R2 — High Importer Count** | ≥50 internal importers → infrastructure relied on widely → **PORT** (or thin FFI wrapper) |
| **R3 — Research/Notebook** | `research/` (129k LOC, 0 importers) → exploratory, not production → **KEEP** (Python) |
| **R4 — Thin Adapters** | 1-2 files, ≤100 LOC, bridging external libs → **KEEP** (Python) |
| **R5 — Dashboard/UI** | `dashboard/src/` (45k LOC, React/TypeScript) → frontend, not engine → **KEEP** (TypeScript) |
| **R6 — Scripts/CLI** | `scripts/` (42k LOC) → operational tooling, one-off runs → **KEEP** (Python) |
| **R7 — Contract Coverage** | Module has ≥1 behavior in `R0_RUST_BEHAVIOR.md` → **PORT** |
| **R8 — Zero Importers + Not Cited** | No internal deps, not in contract → **KEEP** or **ARCHIVE** |

---

## Directory Decisions

### quant_nanggroe/

| Directory | Files | LOC | Importers | Contract Coverage | Decision | Rationale |
|-----------|-------|-----|-----------|-------------------|----------|-----------|
| **engine/** | 616 | 133,464 | 472 | **Full** (22 behaviors, 16 untested) | **PORT** | R1, R2, R7 — Core engine, all entry points cited, highest importer count |
| **factors/** (engine sub) | — | — | — | **Full** (6 behaviors, 3 untested) | **PORT** | R1, R7 — Factor registry, pipeline, NaN policy, cross-sectional z-score |
| **backtest/** (engine sub) | — | — | — | **Full** (12 behaviors, 7 untested) | **PORT** | R1, R7 — Engine, execution, metrics, walk-forward, CPCV |
| **strategies/** (engine sub) | — | — | — | **Full** (14 behaviors, 7 untested) | **PORT** | R1, R7 — Registry, lifecycle, trading_permission gate |
| **risk/** (engine sub) | — | — | — | Partial (trading_permission cited) | **PORT (partial)** | R7 — Only `trading_permission` in contract; rest can stay Python behind FFI |
| **agents/** | 93 | 23,093 | 39 | None | **KEEP** | R6 — Agent orchestration, not core engine; Python-native patterns |
| **api/** | 45 | 13,410 | 9 | None | **KEEP** | R6 — FastAPI routes, HTTP layer; not numeric contract |
| **data/** | 39 | 12,644 | 31 | None | **KEEP** | R6 — Data ingestion, DB loaders; IO-bound, not compute |
| **exchange/** | 33 | 17,115 | 29 | None | **KEEP** | R6 — Exchange connectors, CCXT adapters; network/IO |
| **research/** | 18 | 129,641 | 0 | None | **KEEP** | R3 — Notebooks, exploratory analysis; 0 importers |
| **security/** | 7 | 2,245 | 18 | None | **KEEP** | R8 — Auth/crypto helpers; small, specialized |
| **core/** | 27 | 2,661 | 33 | None | **KEEP** | R8 — Shared primitives (logging, config); low LOC |
| **config/** | 4 | 407 | 12 | None | **KEEP** | R8 — Config loading; thin |
| **types/** | 9 | 917 | 55 | None | **PORT (types only)** | R2 — 55 importers; Pydantic models needed by Rust via FFI schema |
| **utils/** | 9 | 1,346 | 18 | None | **KEEP** | R8 — Helpers; small |
| **providers/** | 6 | 794 | 3 | None | **KEEP** | R8 — External data providers; IO |
| **database/** | 11 | 1,806 | 5 | None | **KEEP** | R8 — DB schemas/migrations; not compute |
| **connectors/** | 3 | 684 | 5 | None | **KEEP** | R8 — Thin adapters |
| **hedge_fund/** | 32 | 4,558 | 23 | None | **KEEP** | R8 — Portfolio/accounting; business logic not in contract |
| **mcp/** | 3 | 1,477 | 1 | None | **KEEP** | R8 — MCP server; niche |
| **memory/** | 8 | 3,598 | 1 | None | **KEEP** | R8 — Vector memory; specialized |
| **llm/** | 2 | 49 | 0 | None | **KEEP** | R4 — Thin LLM client wrapper |
| **skills/** | 4 | 204 | 0 | None | **KEEP** | R4 — Skill definitions; tiny |
| **daemons/** | 1 | 6 | 0 | None | **ARCHIVE** | R8 — Dead code |
| **bridge/** | 1 | 3 | 0 | None | **ARCHIVE** | R8 — Dead code |
| **channels/** | 2 | 15 | 1 | None | **ARCHIVE** | R8 — Dead code |
| **db/** | 2 | 102 | 0 | None | **ARCHIVE** | R8 — Dead code (shadowed by `database/`) |

---

### scripts/

| Category | Files | LOC | Decision | Rationale |
|----------|-------|-----|----------|-----------|
| **All scripts/** | 174 | 42,376 | **KEEP** | R6 — Operational tooling, backtest runners, data prep, maintenance. Not part of numeric engine contract. `r0_baseline.py` itself stays Python as the reference oracle. |

**Key scripts (by LOC):**
- `scripts/backtest_strategies.py` — CLI runner
- `scripts/measure_oos_evidence.py` — OOS evidence generator
- `scripts/production_backtest.py` — Production backtest
- `scripts/run_wf_validation.py` — Walk-forward validation
- `scripts/r0_baseline.py` — **This script** (reference oracle, must stay Python)

---

### dashboard/src/

| Category | Files | LOC | Decision | Rationale |
|----------|-------|-----|----------|-----------|
| **All dashboard/src/** | 272 | 45,481 | **KEEP** | R5 — React/TypeScript frontend. Visualization, not computation. Communicates with engine via API (HTTP/WebSocket), not direct Rust FFI. |

---

## Port Surface Summary

### Must Port to Rust (R0.3 Contract Surface)

| Module | Entry Points | Key Behaviors |
|--------|--------------|---------------|
| `engine.factors.registry` | `FactorRegistry.get()`, `list()`, `get_meta()`, `get_default_registry()` | Static registration, metadata, compute dispatch |
| `engine.factors.pipeline` | `FactorPipeline.compute_panel()`, `combine_signals()` | Panel dict I/O, 6 combine methods, NaN/inf handling |
| `engine.factors.base` | Operators: `ts_*`, `rank`, `zscore`, `safe_div`, `signed_power` | Pure pandas ops with exact NaN semantics |
| `engine.backtest.engine` | `BacktestEngine.run()`, `BaseEngine.run()` | Bar loop, position tracking, equity snapshots |
| `engine.backtest.execution` | `ExecutionSimulator.execute()` | Commission, slippage, maker/taker, fill price |
| `engine.backtest.metrics` | `PerformanceMetrics.calculate()` | 22 metrics, exact formulas, empty-run None semantics |
| `engine.backtest.walk_forward` | `WalkForwardAnalyzer.analyze_strategy()` | Per-fold re-fit, purge gap, embargo |
| `engine.backtest.cpcv` | `CombinatorialPurgedCV.split()`, `evaluate_strategy()` | CPCV splits, PBO, DSR |
| `engine.strategies.registry` | `StrategyRegistry`, `StrategyLifecycleRegistry` | Registration, lifecycle transitions, evidence gates |
| `engine.risk.trading_permission` | `load_permission()`, `evaluate_permission()` | v2 schema, fail-closed, OOS profit factor gate |

### Can Stay Python (No Numeric Contract)

- All `quant_nanggroe/` directories except `engine/` and `types/` (schemas only)
- `scripts/` — entire directory
- `dashboard/src/` — entire directory

### Types Schema Export

`quant_nanggroe/types/` (9 files, 917 LOC, 55 importers) → Export Pydantic models as JSON Schema for Rust FFI boundary. Do not port logic; only data contracts.

---

## Migration Strategy

1. **Phase 1 (R0.3 baseline)**: `r0_baseline.py` — reference oracle, stays Python forever
2. **Phase 2 (R1-R2 crates)**: Port `engine/factors/`, `engine/backtest/`, `engine/strategies/`, `engine/risk/trading_permission.py` as independent crates
3. **Phase 3 (FFI boundary)**: `types/` → JSON Schema → Rust `serde` structs; Python calls Rust via `pyo3`/`maturin`
4. **Phase 4 (Integration)**: Replace Python entry points in `BacktestEngine`, `FactorPipeline`, etc. with Rust calls; keep `scripts/` and `dashboard/` unchanged
5. **Phase 5 (Validation)**: `r0_baseline.py --check` against Rust-backed engine; must pass

---

## Files Changed by This Decision

- `scripts/r0_baseline.py` — **Created/Modified** (R0.3 oracle)
- `plan/reports/r0_baseline.json` — **Created** (R0.3 baseline data)
- `plan/reports/R0_PORT_DECISION.md` — **This file** (R0.4 decision)

**No other files modified.**
