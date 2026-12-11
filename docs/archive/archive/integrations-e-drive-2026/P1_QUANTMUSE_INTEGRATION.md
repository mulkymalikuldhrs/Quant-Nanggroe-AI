ARCHIVED 2026-11-24 — superseded by plan/UNIFIED_MASTER_PLAN.md

# P1 QuantMuse Integration Plan

## 1. Source Audit Summary

### 1.1 Top-level structure: `E:\QuantMuse`
- `data_service/` — core Python library: strategies, backtest, realtime, fetchers, factors, dashboard, ai, ml, storage, api, processors
- `backend/` — C++ execution core: `strategy.cpp`, `risk_manager.cpp`, `order_executor.cpp`, `data_loader.cpp`
- `static/` — simple web dashboard assets (`index.html`, `js/app.js`, `css/style.css`)
- `examples/` — usage demos
- `tests/` — Python tests
- `README*.md` — module docs
- `LICENSE` — MIT

### 1.2 License
- `E:\QuantMuse\LICENSE` is MIT.
- No GPL/AGPL contamination detected in scanned files.
- Safe for adapter-layer reuse with attribution.

### 1.3 5 most reusable components
1. Strategy framework — `data_service/strategies/{strategy_base.py, strategy_registry.py, strategy_runner.py, builtin_strategies.py}`
2. Backtest engine — `data_service/backtest/{backtest_engine.py, performance_analyzer.py}`
3. WebSocket streaming — `data_service/realtime/{websocket_client.py, real_time_feed.py}`
4. Data fetchers — `data_service/fetchers/{binance_fetcher.py, yahoo_fetcher.py, alpha_vantage_fetcher.py}`
5. Risk management — `backend/src/risk_manager.cpp` + README claims VaR/CVaR/drawdown/leverage support; Python-side risk wrapper not present, so port risk as adapter with fail-closed stub if C++ backend is unavailable.

## 2. What to Port

### In scope
- Strategy interface + registry + runner behavior
- Backtest execution + performance metrics
- Realtime WebSocket client abstraction
- Fetcher interface shapes, not exact API keys/configs
- Risk-control interface and metrics calculations

### Out of scope
- QuantMuse web dashboard/UI
- C++ backend binary dependency
- QuantMuse AI modules unless explicitly needed later

## 3. Adapter Pattern

Use thin adapters that translate QuantMuse types into QNA domain types. No wholesale drops.

Rule: QuantMuse stays an external dependency path, not a package merge. If QuantMuse is missing, adapters MUST raise clear import-time/runtime errors and QNA MUST fail closed.

## 4. Proposed Adapter Files

### 4.1 Strategy adapter
- Target: `quant_nanggroe/engine/strategies/quantmuse_adapter.py`
- Shape:
  - `QuantMuseStrategyAdapter` wraps QuantMuse `StrategyBase`
  - Implements QNA strategy interface expected by `@StrategyRegistry.register`
  - Translates QNA `market snapshot` / `signal` contracts to QuantMuse `generate_signals(factor_data, price_data)`
  - Maps `StrategyResult.selected_stocks/weights` to QNA `Signal` model
  - Optional: import `strategy_registry` to auto-register QuantMuse builtins under QNA names

### 4.2 Dashboard panel
- Target: `dashboard/src/components/terminal/panels/QuantMusePanel.tsx`
- Shape:
  - Read-only panel showing QuantMuse strategy status, execution history, latest signal set
  - Consumes existing QNA API routes, not QuantMuse internal web server
  - Falls back to placeholder if P1 API not yet exposed

### 4.3 Risk adapter
- Target: `quant_nanggroe/engine/risk/quantmuse_risk.py`
- Shape:
  - `QuantMuseRiskAdapter` computes VaR/CVaR/drawdown from return series
  - If C++ `risk_manager` is unavailable, adapter uses pure-Python implementations with same metric names
  - Exposes `check(symbol, position, snapshot) -> RiskDecision` compatible with QNA risk fail-closed path

### 4.4 Backtest integration
- Target: reuse via `quant_nanggroe/engine/backtest/quantmuse_backtest.py`
- Shape:
  - Adapter converts QNA bar data to QuantMuse DataFrame contract
  - Runs `BacktestEngine`
  - Converts `_calculate_results` output into QNA `BacktestReport`

### 4.5 Data fetcher bridge
- Target: `quant_nanggroe/engine/data/quantmuse_fetchers.py`
- Shape:
  - Thin wrappers around `BinanceFetcher`, `YahooFetcher`, `AlphaVantageFetcher`
  - Normalizes output to QNA `OHLCV` schema
  - Fail-closed if optional deps missing

## 5. Implementation Plan

### Phase 1: Core adapters
1. Add optional dependency group `quantmuse` in QNA packaging/config.
2. Implement `quantmuse_adapter.py` with strategy translation.
3. Implement `quantmuse_backtest.py` with data conversion.
4. Implement `quantmuse_fetchers.py` with schema normalization.

### Phase 2: Risk + realtime
5. Implement `quantmuse_risk.py` with Python fallback metrics.
6. Add `quantmuse_stream.py` adapter around `WebSocketClient` to publish into QNA event bus.

### Phase 3: Dashboard
7. Add `QuantMusePanel.tsx` once Phase 1 API routes exist.

## 6. Acceptance Criteria

- QNA strategy registry can instantiate at least 1 QuantMuse builtin via adapter.
- Backtest adapter produces a `BacktestReport` with equity curve, trades, and metrics equivalent to QuantMuse output.
- Fetcher adapters return normalized OHLCV for Binance public endpoints without API keys.
- Risk adapter returns VaR/CVaR/drawdown within tolerance of QuantMuse C++ backend when both are available.
- Missing QuantMuse install raises a clear error at adapter import or init, never silently falls back to fake behavior.
- New tests cover adapter boundaries and one negative test for missing dependency.

## 7. Test Strategy

- Unit tests for each adapter file:
  - input/output schema mapping
  - parameter translation
  - missing-dependency failure mode
- One backtest smoke test using `examples`-level data
- One WebSocket connect/subscribe/disconnect smoke test with mocked server or short-lived public stream
- Dashboard panel: render test only; no live QuantMuse dependency

## 8. Risks and Coupling Concerns

- **Version drift**: QuantMuse interfaces may change; pin dependency and add compatibility shim layer.
- **C++ backend coupling**: Avoid requiring QuantMuse C++ build; default to pure-Python adapters.
- **Schema drift**: QNA and QuantMuse `StrategyResult` shapes differ; keep mapping in adapter only.
- **License hygiene**: MIT is fine, but retain QuantMuse copyright notice in adapter file headers if copying non-trivial logic.
- **Dashboard duplication**: QuantMuse already has `static/index.html`; do not embed it. Reuse logic/services only.

## 9. Next Actions

1. Inspect QNA strategy registry signature to finalize adapter method names.
2. Verify QNA risk interface entry points for `quantmuse_risk.py`.
3. Add `quantmuse` extras group once interfaces are confirmed.

## 10. Verified QNA Interfaces for Adapter Binding

From `D:\repositories\Quant-Nanggroe-AI-worktree`:
- Strategy registry facade: `quant_nanggroe/engine/strategies/registry.py` — exposes `create_strategy(name, lifecycle=None, **kwargs)` and `list_strategies()`.
- Risk manager interface: `quant_nanggroe/engine/risk/manager.py` — imports `VaRCalculator`, `DrawdownMonitor`, `KellyCriterion`; adapters should expose equivalents with same metric names for drop-in comparison.
- Backtest report model: `quant_nanggroe/engine/backtest/report.py` — `BacktestReport` consumes `TradeRecord`; adapter must map QuantMuse trade/position outputs into QNA `TradeRecord` before reporting.

### 10.1 Concrete adapter shapes
- `quantmuse_adapter.py`
  - `class QuantMuseStrategyAdapter(Strategy): ...`
  - constructor loads QuantMuse `StrategyBase` subclass by registry name
  - `generate_snapshot(...)` or equivalent QNA lifecycle hook delegates to QuantMuse `generate_signals(factor_data, price_data)`
  - translate `StrategyResult.selected_stocks` + `weights` into QNA `Signal` list

- `quantmuse_backtest.py`
  - `def run_quantmuse_backtest(strategy_name: str, ohlcv: pd.DataFrame, params: dict) -> BacktestReport:`
  - convert QNA OHLCV to QuantMuse DataFrame schema
  - invoke QuantMuse backtest path
  - convert QuantMuse trade records into QNA `TradeRecord`
  - build `BacktestReport` from QNA reporting module

- `quantmuse_risk.py`
  - `class QuantMuseRiskAdapter:`
  - `compute_var(returns, horizon, confidence)` → delegates to QuantMuse logic or local numpy fallback
  - `compute_cvar(...)`, `compute_drawdown(equity_curve)` with same signatures as QNA risk module expectations
  - fail closed on missing optional QuantMuse modules

- `quantmuse_fetchers.py`
  - `class QuantMuseBinanceFetcher:`
  - methods: `fetch_ohlcv(symbol, interval, start, end) -> pd.DataFrame`
  - normalize to QNA column schema: `timestamp, open, high, low, close, volume`
  - optional dependency gate around `data_service.fetchers.binance_fetcher`

- `dashboard/src/components/terminal/panels/QuantMusePanel.tsx`
  - Server component or client component depending on dashboard routing
  - Props: `strategyName`, `limit`
  - Fetches via existing QNA API client; no direct QuantMuse process dependency

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
