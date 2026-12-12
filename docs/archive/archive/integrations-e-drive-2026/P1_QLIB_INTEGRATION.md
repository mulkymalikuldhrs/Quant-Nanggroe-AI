ARCHIVED 2026-11-24 — superseded by plan/UNIFIED_MASTER_PLAN.md

# P1 QLib Integration Plan

## 1. Source Audit Summary

### 1.1 Top-level structure: `E:\qlib`
- `qlib/` — core Python library: `data/`, `backtest/`, `strategy/`, `workflow/`, `model/`, `utils/`
- `scripts/` — data dumpers/collectors (`dump_bin.py`, `dump_pit.py`, `data_collector/`)
- `examples/` — workflow demos, rolling/online examples, RL examples
- `tests/` — pytest coverage for workflow, backtest, strategies, data
- `docs/` — Sphinx docs
- `setup.py` / `pyproject.toml` — packaging
- `LICENSE` — MIT
- `Makefile` / `Dockerfile` — build/devops

### 1.2 License
- `E:\qlib\LICENSE` is MIT, copyright Microsoft Corporation.
- No GPL/AGPL contamination detected.
- Safe for adapter-layer reuse with attribution.

### 1.3 5 most reusable components
1. Dataset/data handler abstraction — `qlib/data/dataset/__init__.py` (`Dataset`, `DatasetH`, `TSDataSampler`, `TSDatasetH`)
2. Backtest harness — `qlib/backtest/__init__.py` (`backtest`, `get_strategy_executor`, `get_exchange`, `create_account_instance`)
3. Strategy base class — `qlib/strategy/base.py` (`BaseStrategy`, `RLStrategy`, `RLIntStrategy`)
4. Online/rolling inference manager — `qlib/workflow/online/manager.py` (`OnlineManager`)
5. Data utilities — `qlib/data/ops.py`, `qlib/data/dataset/handler.py`, `qlib/data/dataset/loader.py`

## 2. What to Port

### In scope
- Qlib data handler interfaces and dataset contracts, adapted to QNA data inputs
- Backtest execution flow and metrics via thin adapter to QNA `BacktestEngine`
- Strategy base behavior translated into QNA strategy lifecycle/registry
- Online manager concepts adapted to QNA rolling inference needs

### Out of scope
- Qlib binary dataset formats / `dump_bin.py` pipeline
- Cython/C++ kernels (`qlib/data/_libs/*.pyx`)
- Qlib model zoo (`qlib/model/*`) unless explicitly needed later
- Qlib RL stack (`qlib/rl/*`)

## 3. Adapter Pattern

Use thin adapters that translate Qlib types into QNA domain types. No wholesale drops.
Rule: Qlib stays an external dependency path, not a package merge. If Qlib is missing, adapters MUST raise clear import-time/runtime errors and QNA MUST fail closed.

## 4. Proposed Adapter Files

### 4.1 Dataset adapter
- Target: `quant_nanggroe/engine/data/qlib_dataset_adapter.py`
- Shape:
  - `QlibDatasetAdapter` wraps Qlib dataset concepts without requiring Qlib binary formats
  - Translates QNA bar/feature inputs into a schema Qlib-like handlers accept, or provides equivalent handler behavior without Qlib storage
  - Avoids `_libs/rolling*.pyx` and bin format dependencies

### 4.2 Backtest adapter
- Target: `quant_nanggroe/engine/backtest/qlib_backtest_adapter.py`
- Shape:
  - `QlibBacktestAdapter` converts QNA OHLCV/trade records into Qlib-compatible structures
  - Invokes Qlib backtest interfaces when available, otherwise falls back to QNA `BacktestEngine`
  - Maps outputs into QNA `TradeRecord` and `BacktestReport`

### 4.3 Strategy adapter
- Target: `quant_nanggroe/engine/strategies/qlib_strategy_adapter.py`
- Shape:
  - `QlibStrategyAdapter` implements QNA strategy interface expected by `@StrategyRegistry.register`
  - Delegates signal generation to Qlib `BaseStrategy.generate_trade_decision`-style behavior
  - Translates Qlib decisions into QNA signals/orders

### 4.4 Online inference adapter
- Target: `quant_nanggroe/engine/online/qlib_online_adapter.py`
- Shape:
  - `QlibOnlineAdapter` adapts Qlib `OnlineManager` concepts to QNA rolling inference workflow
  - Provides prepare/signal extraction hooks compatible with QNA live engine

## 5. Implementation Plan

### Phase 1: Core adapters
1. Add optional dependency group `qlib` in QNA packaging/config.
2. Implement `qlib_dataset_adapter.py` with schema translation.
3. Implement `qlib_backtest_adapter.py` with QNA engine fallback.
4. Implement `qlib_strategy_adapter.py` with registry compatibility.

### Phase 2: Online + risk
5. Implement `qlib_online_adapter.py` for rolling inference hooks.
6. Evaluate risk-model reuse paths; if any, add `qlib_risk_adapter.py`.

### Phase 3: Tests + docs
7. Add adapter unit tests and missing-dependency negative tests.
8. Document integration and limitations.

## 6. Acceptance Criteria

- QNA strategy registry can instantiate a strategy via Qlib adapter without importing unavailable Qlib internals when Qlib is absent.
- Backtest adapter produces a `BacktestReport` with equity curve, trades, and metrics equivalent to Qlib output when Qlib is present; otherwise uses QNA engine transparently.
- Strategy adapter exposes the same method names QNA expects (`generate_signal` / lifecycle hooks) and translates Qlib trade decisions into QNA orders.
- Online adapter exposes prepare/get-signals hooks compatible with QNA live engine.
- Missing Qlib install raises a clear error at adapter import or init, never silently falls back to fake behavior.
- New tests cover adapter boundaries and one negative test for missing dependency.

## 7. Test Strategy

- Unit tests for each adapter file:
  - input/output schema mapping
  - parameter translation
  - missing-dependency failure mode
- One backtest smoke test using QNA example-level data
- One strategy instantiation smoke test via `create_strategy`
- One online-adapter prepare/signals smoke test with mocked inputs

## 8. Risks and Coupling Concerns

- **Version drift**: Qlib interfaces may change; pin dependency and add compatibility shim layer.
- **Binary format coupling**: Avoid requiring Qlib binary datasets; use schema adapters.
- **Cython/C++ coupling**: Do not depend on `qlib/data/_libs/*.pyx`; keep adapters pure Python.
- **Schema drift**: QNA and Qlib strategy/backtest shapes differ; keep mapping in adapter only.
- **License hygiene**: MIT is fine, but retain Qlib copyright notice in adapter file headers if copying non-trivial logic.
- **Fail-closed semantics**: All optional Qlib imports must be guarded; missing dependency must abort initialization, not return stub data.

## 9. Verified QNA Interfaces for Adapter Binding

From `D:\repositories\Quant-Nanggroe-AI-worktree`:
- Strategy registry facade: `quant_nanggroe/engine/strategies/registry.py` — exposes `create_strategy(name, lifecycle=None, **kwargs)` and `list_strategies()`.
- Backtest engine: `quant_nanggroe/engine/backtest/engine.py` — `BacktestEngine` consumes config and produces results; adapter should either wrap Qlib backtest or delegate to this engine.
- Backtest report model: `quant_nanggroe/engine/backtest/report.py` — `BacktestReport` consumes `TradeRecord`; adapter must map Qlib trade/position outputs into QNA `TradeRecord` before reporting.

### 9.1 Concrete adapter shapes
- `qlib_dataset_adapter.py`
  - `class QlibDatasetAdapter:`
  - methods accept QNA-native inputs and expose Qlib-like dataset behavior without requiring Qlib binary storage
  - fail closed if optional Qlib data components are unavailable

- `qlib_backtest_adapter.py`
  - `def run_qlib_backtest(strategy_name: str, ohlcv: pd.DataFrame, params: dict) -> BacktestReport:`
  - convert QNA OHLCV to Qlib-compatible schema when Qlib is present
  - invoke Qlib backtest path or delegate to QNA `BacktestEngine`
  - convert outputs into QNA `TradeRecord`
  - build `BacktestReport` from QNA reporting module

- `qlib_strategy_adapter.py`
  - `class QlibStrategyAdapter(Strategy): ...`
  - constructor loads Qlib `BaseStrategy` behavior via optional Qlib import
  - `generate_signal(...)` delegates to Qlib strategy decision generation
  - translate Qlib decisions into QNA signal/order objects

- `qlib_online_adapter.py`
  - `class QlibOnlineAdapter:`
  - `prepare(...)` and `get_signals(...)` mirror Qlib `OnlineManager` behavior
  - fail closed if Qlib workflow components are unavailable

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
