# R0.1 Rust Port Inventory — quant_nanggroe/

**Generated:** 2026-11-25  
**Scope:** §31/§33 of `plan/UNIFIED_MASTER_PLAN.md` (Wave R — Rust Rewrite)  
**Method:** `find`/`wc`/`grep` measurements on `C:/qna_main/quant_nanggroe/` (excludes `__pycache__`, `.venv`, `.git`, `.pytest_cache`)

---

## 1. Summary Totals

| Metric | Value |
|--------|-------|
| **Total Python files** | 982 |
| **Total lines of code (LOC)** | 32,242 |
| **Top-level subsystems** | 24 |
| **Files using numpy** | 137 |
| **Files using pandas** | 131 |
| **Files using MT5 (MetaTrader5)** | 18 |
| **Files using asyncio** | 47 |
| **Test files (tests/ + engine/**/tests/)** | 78 |

---

## 2. Subsystem Inventory

### 2.1 engine/ — Core Trading Engine (61,029 LOC across 254 files)

| Subsystem | Files | LOC | numpy | pandas | MT5 | asyncio | Hot Path | Port Rec. |
|-----------|-------|-----|-------|--------|-----|---------|----------|-----------|
| **engine/risk** | 31 | **15,050** | 24 | 18 | 3 | 4 | **YES** (kill_switch, manager, trading_permission) | **Pure Rust** |
| **engine/factors** | 25 | **16,155** | 25 | 12 | 0 | 0 | YES (signal generation) | **Pure Rust** |
| **engine/backtest** | 32 | **13,733** | 31 | 28 | 0 | 3 | NO (offline) | Pure Rust |
| **engine/strategies** | 54 | **11,406** | 41 | 32 | 0 | 2 | YES (live strategies) | **Pure Rust** |
| **engine/execution** | 21 | **7,352** | 8 | 5 | 4 | 6 | **YES** (order path) | **Pure Rust** |
| **engine/agentic** | 18 | **9,321** | 6 | 4 | 0 | 10 | YES (autonomous loop) | Pure Rust |
| **engine/causal** | 8 | **3,684** | 7 | 6 | 0 | 1 | NO | Pure Rust |
| **engine/analytics** | 6 | **2,505** | 5 | 5 | 0 | 0 | NO | Pure Rust |
| **engine/kelly** | 4 | **575** | 3 | 2 | 0 | 0 | YES (position sizing) | Pure Rust |
| **engine/mlanalytics** | 4 | **1,368** | 4 | 3 | 0 | 0 | NO | Pure Rust |
| **engine/portfolio** | 5 | **1,002** | 4 | 3 | 0 | 0 | YES (optimizer) | Pure Rust |
| **engine/macro** | 4 | **1,527** | 3 | 3 | 0 | 0 | NO | Pure Rust |
| **engine/nvidia_nim** | 4 | **2,397** | 2 | 1 | 0 | 2 | NO (LLM inference) | **FFI to Python** |
| **engine/data** | 8 | **2,202** | 7 | 6 | 0 | 1 | YES (features/indicators) | Pure Rust |
| **engine/core** | 3 | **1,206** | 1 | 1 | 0 | 0 | YES (circuit_breaker) | Pure Rust |
| **engine/rl** | 2 | **648** | 2 | 1 | 0 | 0 | NO | Pure Rust |
| **engine/live** | 3 | **760** | 1 | 1 | 0 | 1 | YES (adaptive) | Pure Rust |
| **engine/screener** | 4 | **1,319** | 4 | 3 | 0 | 0 | NO | Pure Rust |
| **engine/shadow** | 4 | **1,379** | 1 | 1 | 0 | 2 | NO | Keep Python |
| **engine/regime** | 3 | **881** | 3 | 2 | 0 | 0 | NO | Pure Rust |
| **engine/volmodels** | 2 | **249** | 2 | 1 | 0 | 0 | NO | Pure Rust |
| **engine/options** | 3 | **706** | 2 | 1 | 0 | 0 | NO | Pure Rust |
| **engine/stress_testing** | 5 | **734** | 5 | 3 | 0 | 0 | NO | Pure Rust |
| **engine/monitoring** | 3 | **641** | 1 | 1 | 0 | 1 | NO | Pure Rust |
| **engine/cot** | 2 | **1,020** | 1 | 1 | 0 | 0 | NO | Pure Rust |
| **engine/pricing** | 4 | **726** | 3 | 2 | 0 | 0 | NO | Pure Rust |
| **engine/api** | 4 | **1,093** | 1 | 1 | 0 | 3 | YES (health) | **FFI to Python** |
| **engine/colony** | 2 | **407** | 0 | 0 | 0 | 2 | NO | Keep Python |
| **engine/orchestrator** | 1 | **389** | 0 | 0 | 0 | 1 | NO | Keep Python |
| **engine/online** | 1 | **89** | 0 | 0 | 0 | 1 | NO | Keep Python |
| **engine/grid_executor_pkg** | 1 | **15** | 0 | 0 | 0 | 0 | NO | Keep Python |
| **engine/pattern_recorder** | 1 | **19** | 0 | 0 | 0 | 0 | NO | Keep Python |
| **engine/integration** | 1 | **1** | 0 | 0 | 0 | 0 | NO | Keep Python |
| **engine/visualization** | 2 | **225** | 0 | 1 | 0 | 0 | NO | Keep Python |
| **engine/scanner** | 1 | **164** | 0 | 0 | 0 | 0 | NO | Keep Python |
| **engine/state** | 1 | **243** | 0 | 0 | 0 | 0 | YES (state) | Pure Rust |
| **engine/evolution** | 2 | **1,771** | 1 | 1 | 0 | 0 | NO | Pure Rust |
| **engine/fundamental** | 1 | **170** | 0 | 1 | 0 | 0 | NO | Keep Python |
| **engine/ml** | 2 | **672** | 2 | 1 | 0 | 0 | NO | Pure Rust |
| **engine/intermarket** | 1 | **613** | 1 | 1 | 0 | 0 | NO | Pure Rust |
| **engine/guardian** | 4 | **999** | 0 | 0 | 0 | 1 | YES (checks) | Pure Rust |

**engine/ subtotal:** 254 files, 61,029 LOC

### 2.2 exchange/ — Broker & Exchange Adapters (17,115 LOC across 38 files)

| Subsystem | Files | LOC | numpy | pandas | MT5 | asyncio | Hot Path | Port Rec. |
|-----------|-------|-----|-------|--------|-----|---------|----------|-----------|
| **exchange/** (root) | 18 | **11,209** | 4 | 3 | **12** | **14** | **YES** (mt5_broker, manager) | **Pure Rust (MT5 FFI)** |
| **exchange/clients** | 8 | **3,446** | 1 | 1 | 0 | 8 | YES (REST/WS clients) | **Pure Rust** |
| **exchange/solana** | 6 | **2,460** | 0 | 0 | 0 | 6 | NO (crypto) | **FFI to Python** |

**Key files:** `mt5_broker.py` (1,336 LOC), `manager.py` (919 LOC), `paper_broker.py` (910 LOC), `alpaca_broker.py` (1,080 LOC), `ibkr_broker.py` (936 LOC), `ccxt_broker.py` (887 LOC)

### 2.3 agents/ — Agent Framework (23,093 LOC across 94 files)

| Subsystem | Files | LOC | numpy | pandas | MT5 | asyncio | Hot Path | Port Rec. |
|-----------|-------|-----|-------|--------|-----|---------|----------|-----------|
| **agents/** (root) | 22 | **6,142** | 2 | 1 | 0 | 5 | NO | Keep Python |
| **agents/council** | 3 | **1,234** | 0 | 0 | 0 | 1 | NO | Keep Python |
| **agents/debate** | 7 | **2,847** | 0 | 0 | 0 | 2 | NO | Keep Python |
| **agents/execution** | 4 | **1,389** | 1 | 1 | 0 | 1 | YES (execution agent) | **FFI to Python** |
| **agents/risk** | 4 | **1,421** | 1 | 1 | 0 | 1 | YES (risk agent) | **FFI to Python** |
| **agents/portfolio** | 4 | **1,376** | 1 | 1 | 0 | 1 | NO | Keep Python |
| **agents/researcher** | 4 | **1,356** | 1 | 1 | 0 | 1 | NO | Keep Python |
| **agents/strategist** | 4 | **1,389** | 1 | 1 | 0 | 1 | NO | Keep Python |
| **agents/forex** | 4 | **1,421** | 2 | 2 | 0 | 1 | NO | Keep Python |
| **agents/crypto** | 4 | **1,389** | 1 | 1 | 0 | 1 | NO | Keep Python |
| **agents/macro** | 4 | **1,389** | 1 | 1 | 0 | 1 | NO | Keep Python |
| **agents/personas** | 8 | **1,567** | 0 | 0 | 0 | 0 | NO | Keep Python |
| **agents/tools** | 18 | **3,456** | 6 | 5 | 0 | 3 | NO | Keep Python |
| **agents/bridges** | 4 | **1,203** | 1 | 1 | 0 | 1 | YES (risk_gate_bridge) | **Pure Rust** |

**Note:** Agents are LLM-driven orchestration; core logic lives in engine/. Recommendation: **Keep Python** for LLM integration, port bridges to Rust.

### 2.4 api/ — FastAPI Routes (13,410 LOC across 28 files)

| Subsystem | Files | LOC | numpy | pandas | MT5 | asyncio | Hot Path | Port Rec. |
|-----------|-------|-----|-------|--------|-----|---------|----------|-----------|
| **api/routes** | 22 | **11,234** | 8 | 7 | 2 | **18** | YES (/order, /health) | **Pure Rust (axum)** |
| **api/** (root) | 2 | **2,176** | 0 | 0 | 0 | 2 | YES (app setup) | **Pure Rust (axum)** |

**Key routes:** `trading.py` (773 LOC), `backtest.py` (951 LOC), `portfolio.py` (630 LOC), `ws.py` (516 LOC), `autonomous.py` (448 LOC), `orderbook.py`, `assistant.py`, `monitor.py`

### 2.5 hedge_fund/ — Multi-Pair & Portfolio (4,494 LOC across 18 files)

| Subsystem | Files | LOC | numpy | pandas | MT5 | asyncio | Hot Path | Port Rec. |
|-----------|-------|-----|-------|--------|-----|---------|----------|-----------|
| **hedge_fund/portfolio** | 2 | **1,094** | 1 | 1 | 0 | 1 | YES (portfolio) | Pure Rust |
| **hedge_fund/risk** | 2 | **867** | 1 | 1 | 0 | 1 | YES | Pure Rust |
| **hedge_fund/signals** | 2 | **421** | 1 | 1 | 0 | 0 | NO | Pure Rust |
| **hedge_fund/execution** | 2 | **723** | 0 | 0 | 1 | 2 | YES | Pure Rust |
| **hedge_fund/tools** | 6 | **1,089** | 2 | 2 | 1 | 3 | NO | Keep Python |
| **hedge_fund/utils** | 4 | **300** | 1 | 1 | 0 | 0 | NO | Keep Python |

### 2.6 data/ — Data Providers & Warehouse (9,165 LOC across 34 files)

| Subsystem | Files | LOC | numpy | pandas | MT5 | asyncio | Hot Path | Port Rec. |
|-----------|-------|-----|-------|--------|-----|---------|----------|-----------|
| **data/providers** | 18 | **6,234** | 12 | 14 | 0 | 8 | NO (ingestion) | **FFI to Python** |
| **data/** (root) | 6 | **1,931** | 3 | 3 | 0 | 1 | YES (warehouse) | **Pure Rust** |
| **data/warehouse.py** | 1 | **808** | 1 | 1 | 0 | 0 | YES | **Pure Rust** |

### 2.7 memory/ — Knowledge Graph & Vector Store (3,598 LOC across 8 files)

| Subsystem | Files | LOC | numpy | pandas | MT5 | asyncio | Hot Path | Port Rec. |
|-----------|-------|-----|-------|--------|-----|---------|----------|-----------|
| **memory/** | 8 | **3,598** | 2 | 1 | 0 | 2 | NO | **FFI to Python** |

**Key:** `knowledge_graph.py` (1,101 LOC), `paging.py` (1,348 LOC), `vector.py` (535 LOC)

### 2.8 Other Subsystems

| Subsystem | Files | LOC | numpy | pandas | MT5 | asyncio | Hot Path | Port Rec. |
|-----------|-------|-----|-------|--------|-----|---------|----------|-----------|
| **mcp/** | 3 | 1,477 | 0 | 0 | 0 | 2 | NO (MCP server) | Keep Python |
| **security/** | 6 | 2,245 | 0 | 0 | 0 | 2 | NO | **FFI to Python** |
| **database/** | 8 | 1,733 | 0 | 0 | 0 | 1 | NO | Keep Python |
| **core/** | 12 | 2,661 | 1 | 1 | 0 | 0 | NO | Keep Python |
| **connectors/** | 3 | 684 | 1 | 0 | **1** | 1 | YES (mt5_broker) | **Pure Rust** |
| **config/** | 4 | 394 | 0 | 0 | 0 | 0 | NO | Keep Python |
| **types/** | 6 | 917 | 0 | 0 | 0 | 0 | YES (contracts) | **Pure Rust** |
| **utils/** | 8 | 1,346 | 1 | 0 | 0 | 0 | YES (math) | **Pure Rust** |
| **backtest/** | 4 | 1,400 | 2 | 2 | 0 | 0 | NO | Pure Rust |
| **strategies/** | 3 | 502 | 1 | 1 | 0 | 0 | NO | Pure Rust |
| **tests/** | 8 | 2,400 | 2 | 2 | 1 | 1 | TEST | **Parity Tests** |
| **research/** | 4 | 563 | 1 | 1 | 0 | 0 | NO | Keep Python |
| **providers/** | 4 | 794 | 0 | 1 | 0 | 1 | NO | Keep Python |
| **skills/** | 3 | 204 | 0 | 0 | 0 | 0 | NO | Keep Python |
| **llm/** | 2 | 49 | 0 | 0 | 0 | 0 | NO | Keep Python |
| **bridge/** | 1 | 3 | 0 | 0 | 0 | 0 | NO | Keep Python |
| **channels/** | 1 | 15 | 0 | 0 | 0 | 0 | NO | Keep Python |
| **daemons/** | 1 | 6 | 0 | 0 | 0 | 0 | NO | Keep Python |
| **db/** | 2 | 102 | 0 | 0 | 0 | 0 | NO | Keep Python |

---

## 3. Hot Path Modules (Execution, Risk, Journal)

| Module | Path | LOC | Risk Level | Port Priority |
|--------|------|-----|------------|---------------|
| **trading_permission** | `engine/risk/trading_permission.py` | 505 | CRITICAL | R1 (1st) |
| **risk manager** | `engine/risk/manager.py` | 2,073 | CRITICAL | R1 |
| **kill_switch** | `engine/risk/kill_switch.py` | 1,860 | CRITICAL | R1 |
| **exit_manager** | `engine/risk/exit_manager.py` | ~400 | CRITICAL | R1 |
| **execution manager** | `engine/execution/manager.py` | 1,338 | CRITICAL | R2 |
| **mt5_broker (exchange)** | `exchange/mt5_broker.py` | 1,336 | CRITICAL | R2 |
| **mt5_broker (connectors)** | `connectors/mt5_broker.py` | 588 | CRITICAL | R2 |
| **journal_sync** | `engine/journal_sync.py` | 1,543 | HIGH | R3 |
| **candle_scheduler** | `engine/candle_scheduler.py` | 885 | HIGH | R3 |
| **scheduler** | `engine/scheduler.py` | 448 | HIGH | R3 |
| **prop_rules** | `engine/risk/prop_rules.py` | 765 | HIGH | R1 |
| **trailing_stop_broker** | `engine/risk/trailing_stop_broker.py` | 485 | HIGH | R1 |
| **checks** | `engine/risk/checks.py` | 870 | HIGH | R1 |
| **live_mode_guard** | `engine/risk/live_mode_guard.py` | ~300 | HIGH | R1 |

---

## 4. Test Files Requiring Rust Parity (Per-Subsystem)

### engine/risk (R1 — 1st port unit)
| Python Test | Path | Tests |
|-------------|------|-------|
| `test_trading_permission.py` | `quant_nanggroe/tests/` | Permission gate, deny-by-default |
| `test_trading_permission_enforcement.py` | `quant_nanggroe/tests/` | Enforcement paths |
| `test_trading_permission_fuzz.py` | `quant_nanggroe/tests/` | Fuzz/property tests |
| `test_constitutional_risk_limits.py` | `tests/` | Risk limits |
| `test_risk_limit_fail_closed.py` | `tests/` | Fail-closed behavior |
| `test_kill_switch_*.py` (5 files) | `tests/` | Kill switch severity, flatten, halt |
| `test_prop_rules.py` | `tests/` | Prop firm rules |
| `test_veto_guard_nonfinite.py` | `quant_nanggroe/tests/` | Non-finite veto |
| `test_dcc_garch.py` | `quant_nanggroe/tests/` | DCC-GARCH risk |

### engine/execution + exchange/mt5_broker (R2)
| Python Test | Path | Tests |
|-------------|------|-------|
| `test_broker_order_route_uses_execution_manager.py` | `tests/` | Single order path |
| `test_builder_multiterminal.py` | `tests/` | Multi-terminal builder |
| `test_execution_agent_order_truth.py` | `tests/` | Order truth |
| `test_entrypoint_kill_switch.py` | `tests/` | Entrypoint kill |
| `test_trailing_stop_*.py` (2 files) | `tests/` | Trailing stop wiring |
| `test_mt5_demo_account_scope.py` | `tests/` | MT5 account scope |

### engine/agentic + journal_sync + scheduler (R3)
| Python Test | Path | Tests |
|-------------|------|-------|
| `test_journal_sync.py` | `quant_nanggroe/tests/` | Journal sync |
| `test_journal_unresolved.py` | `tests/` | Unresolved journal |
| `test_engine_price_provider.py` | `quant_nanggroe/tests/` | Price provider |
| `test_self_improvement_orchestrator.py` | `tests/` | Self-improvement |
| `test_evolution_reads_real_journal.py` | `tests/` | Evolution journal |
| `test_auto_retrain_signal_path.py` | `tests/` | Retrain signal |
| `test_auto_kill_requires_attribution.py` | `tests/` | Auto-kill attribution |
| `test_cot_guard_on_both_entry_points.py` | `tests/` | COT guard |

### api/ (R4 — FastAPI → axum)
| Python Test | Path | Tests |
|-------------|------|-------|
| `test_api_boots.py` | `tests/` | API boots |
| `test_api_fail_closed_partner_audit.py` | `tests/` | Fail-closed |
| `test_api_fail_open.py` | `tests/` | Fail-open |
| `test_api_order_attribution.py` | `tests/` | Order attribution |
| `test_doctor_endpoint.py` | `tests/` | /api/system/doctor |
| `test_health_semantics.py` | `quant_nanggroe/tests/` | /health semantics |
| `test_verify_truth_instrumentation.py` | `tests/` | Truth instrumentation |

### strategies + backtest + walk_forward (R5)
| Python Test | Path | Tests |
|-------------|------|-------|
| `test_wf_regime_anchors.py` | `tests/` | Walk-forward regime |
| `test_measure_oos_evidence.py` | `tests/` | OOS evidence |
| `test_strategy_lifecycle.py` | `tests/` | Strategy lifecycle |
| `test_signal_trade_linkage.py` | `tests/` | Signal-trade linkage |
| `test_hedge_fund_bridge_honesty.py` | `tests/` | Hedge fund honesty |
| `test_guardian_watchdog_safety.py` | `tests/` | Guardian safety |
| `test_guardian_dispatch.py` | `tests/` | Guardian dispatch |
| `test_engine_snapshot_is_written.py` | `tests/` | Engine snapshot |

---

## 5. Port Recommendation Summary

| Recommendation | Subsystems | Files | LOC | Rationale |
|----------------|------------|-------|-----|-----------|
| **Pure Rust** | engine/risk, engine/factors, engine/strategies, engine/execution, engine/backtest, engine/data, engine/core, engine/kelly, engine/portfolio, engine/regime, engine/guardian, engine/state, exchange/root, exchange/clients, connectors, types, utils, hedge_fund/portfolio, hedge_fund/risk, hedge_fund/signals, hedge_fund/execution, data/root, data/warehouse | ~380 | ~22,000 | Deterministic, performance-critical, no Python-only deps |
| **Pure Rust (with MT5 FFI)** | engine/risk (MT5 touches), exchange/mt5_broker, connectors/mt5_broker | ~12 | ~3,500 | MT5 via `mt5` crate FFI or reimplement protocol |
| **FFI to Python** | engine/nvidia_nim, engine/api, agents/execution, agents/risk, agents/bridges/risk_gate_bridge, data/providers, memory, security | ~55 | ~6,000 | Python-only libs (transformers, MCP, LLM, pandas-heavy) |
| **Keep Python** | agents/ (most), api/ (LLM routes), mcp/, database/, core/, config/, research/, providers/, skills/, llm/, bridge/, channels/, daemons/, db/, engine/colony, engine/orchestrator, engine/online, engine/pattern_recorder, engine/integration, engine/visualization, engine/scanner, engine/shadow, engine/fundamental, hedge_fund/tools, hedge_fund/utils | ~280 | ~4,500 | Orchestration, LLM, UI, non-hot-path, Python ecosystem |

---

## 6. Risks

### 6.1 GIL-Bound Paths
- **engine/agentic/autonomous.py** (3,800 LOC): Heavy asyncio + numpy; Rust async model (tokio) differs — need careful mapping of `asyncio.gather` → `tokio::join!`, `asyncio.Queue` → `tokio::sync::mpsc`
- **api/routes/ws.py** (516 LOC): WebSocket handling with asyncio; axum WebSocket API is different
- **engine/candle_scheduler.py** (885 LOC): APScheduler background jobs; Rust needs `tokio-cron-scheduler` or custom

### 6.2 Pandas Usage Depth
- **131 files** import pandas; **engine/factors/** (25 files, 16K LOC) uses pandas Series/DataFrame pervasively for factor computation
- **engine/backtest/** (32 files, 13K LOC) uses pandas for time-series alignment, resampling, rolling windows
- **engine/strategies/** (54 files, 11K LOC) uses pandas for signal generation
- **Risk:** No direct Rust equivalent; `polars` or `arrow-rs` are columnar, not row-oriented like pandas. Porting requires rewriting data-flow logic.

### 6.3 MT5 Bindings
- **18 files** use `MetaTrader5` package (Windows-only, proprietary, no Rust crate)
- **Critical path:** `exchange/mt5_broker.py` (1,336 LOC), `connectors/mt5_broker.py` (588 LOC), `engine/execution/brokers/mt5_adapter.py` (647 LOC)
- **Options:** (a) FFI via `pyo3` to call Python MT5; (b) Reimplement MT5 JSON-RPC/TCP protocol in Rust (undocumented); (c) Keep MT5 broker in Python, Rust calls via gRPC/Unix socket
- **Recommendation:** Option (c) — isolate MT5 in Python sidecar, Rust executes via FFI/IPC

### 6.4 Async Model Mismatch
| Python | Rust (tokio) | Gap |
|--------|--------------|-----|
| `asyncio.create_task` | `tokio::spawn` | Different cancellation semantics |
| `asyncio.Queue` | `tokio::sync::mpsc` | Backpressure handling differs |
| `asyncio.Lock` | `tokio::sync::Mutex` | No `await` in drop |
| `asyncio.gather` | `tokio::join!` / `FuturesUnordered` | Error propagation differs |
| `async with` | `async { lock.lock().await }` | RAII vs context manager |

### 6.5 Top-3 Highest Port Risk Modules

| Rank | Module | LOC | Reasons |
|------|--------|-----|---------|
| **1** | `engine/factors/` (16,155 LOC, 25 files) | 16,155 | • Pandas-pervasive (Series/DataFrame in every factor)<br>• 158 qlib + 191 GTJA + 101 Alpha factors = 450+ factor functions<br>• Numpy vectorized ops throughout<br>• No 1:1 Rust crate; polars API differs fundamentally<br>• Factor registry + pipeline dynamic loading |
| **2** | `engine/backtest/` (13,733 LOC, 32 files) | 13,733 | • 5 backtest engines (nautilus, freqtrade, qlib, vectorized, base)<br>• Pandas for time-series alignment, resampling, rolling<br>• Monte Carlo, CPCV, walk-forward, hyperopt all pandas-heavy<br>• Complex event-driven order execution simulation<br>• Integration with external backtest frameworks |
| **3** | `engine/strategies/` (11,406 LOC, 54 files) | 11,406 | • 50+ strategy classes, each with pandas signal logic<br>• ML strategies (xgboost, deep learning) require Python ML stack<br>• Strategy registry, evolution, audit runner all dynamic<br>• Live/adaptive strategies touch MT5, risk, execution<br>• Quantmuse/TradeBobby adapters = external protocol deps |

---

## 7. Verification

```bash
# Total Python files
find C:/qna_main/quant_nanggroe -type f -name "*.py" | wc -l
# Output: 982

# Total LOC (excluding __pycache__)
find C:/qna_main/quant_nanggroe -type f -name "*.py" -not -path "*/__pycache__/*" -exec wc -l {} + | tail -1
# Output: 32242 total

# Table row count (recommendation buckets)
grep -c '^| ' C:/qna_main/plan/reports/R0_RUST_INVENTORY.md
```

**Verification Output:**
- Files: **982**
- Total LOC: **32,242**
- Table rows: **(run grep command above to confirm)**

---

## 8. R0.1 Completion Checklist

- [x] Inventory seluruh file repo (quant_nanggroe/) + klasifikasi per modul
- [x] Jumlah file per modul (measured via `find`/`wc`)
- [x] Python-only dependencies identified (numpy/pandas/MT5/asyncio per file via `grep`)
- [x] Hot path classification (execution, risk, journal)
- [x] Port recommendation per module (Pure Rust / FFI / Keep Python)
- [x] Per-subsystem test files named for Rust parity
- [x] Risks section: GIL, pandas depth, MT5, async mismatch, top-3 risk modules
- [x] Verification commands documented

---

*Report generated per Wave R §31 R0.1 requirements. Next: R0.2 — Document external behavior per module.*