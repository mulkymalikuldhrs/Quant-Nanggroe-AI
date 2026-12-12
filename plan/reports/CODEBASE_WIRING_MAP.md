# CODEBASE WIRING MAP — quant_nanggroe/

- Generated: 2026-12-03T01:13:43
- Repo: `C:\qna_main` (branch `reconstruct_rust`, HEAD `4c05c543689e44f6debe688f5673443d8a3f207d`)
- Scope: read-only static wiring study of `quant_nanggroe/` Python files. No product source modified.
- Method: AST inventory script (`scratchpad/wiremap_scan.py`) over 1026 `.py` files + targeted reads of key wiring files. `graphify-out/` was stale vs HEAD and used only as secondary context.

## 1. Inventory Summary

- Files scanned: **1026**
- Total lines: **244023**
- Never-imported module candidates (static): **580**
- Duplicate-content groups (by hash): **2**

### By top-level package/file

| Area | Files |
|---|---:|
| `engine` | 636 |
| `agents` | 94 |
| `api` | 46 |
| `exchange` | 36 |
| `data` | 35 |
| `hedge_fund` | 29 |
| `core` | 27 |
| `tests` | 14 |
| `utils` | 13 |
| `database` | 9 |
| `strategies` | 9 |
| `types` | 9 |
| `memory` | 8 |
| `security` | 7 |
| `providers` | 6 |
| `research` | 5 |
| `backtest` | 4 |
| `connectors` | 4 |
| `skills` | 4 |
| `config` | 3 |
| `mcp` | 3 |
| `accounts` | 2 |
| `channels` | 2 |
| `db` | 2 |
| `llm` | 2 |
| `risk` | 2 |
| `__init__.py` | 1 |
| `auto_aware.py` | 1 |
| `config_manager.py` | 1 |
| `engine_bridge.py` | 1 |
| `engine_production_bridge.py` | 1 |
| `exceptions.py` | 1 |
| `execution.py` | 1 |
| `guardian_cli.py` | 1 |
| `live_engine.py` | 1 |
| `notifier.py` | 1 |
| `qna_config.py` | 1 |
| `services.py` | 1 |
| `skill_autogen.py` | 1 |
| `bridge` | 1 |
| `daemons` | 1 |

## 2. Runtime Entrypoints / Composition Roots

| File | Role (observed) | Evidence |
|---|---|---|
| `quant_nanggroe/api/app.py` | FastAPI app factory/lifespan, middleware, router mounting, services init hook | targeted read; imports routes/services/runtime controls |
| `quant_nanggroe/services.py` | Shared singleton services container in `app.state._services`; kill-switch/config helpers | targeted read; C5 shared kill-switch file comment |
| `quant_nanggroe/live_engine.py` | Live engine entry/composition; bridges production/engine bridge paths | targeted read; imports bridge modules |
| `quant_nanggroe/engine_bridge.py` | Engine bridge; imported by live engine/tests | scan importers: `live_engine.py`, `tests/test_engine_price_provider.py` |
| `quant_nanggroe/engine_production_bridge.py` | Production bridge; imported by live engine | scan importer: `live_engine.py` |
| `quant_nanggroe/hedge_fund/portfolio/main.py` | Hedge-fund portfolio main/orchestrator | scan importer: `hedge_fund/portfolio/__init__.py`; has execution imports |
| `quant_nanggroe/engine/qna_autonomous_loop.py` | Autonomous loop entry candidate (`has_main` in scan heuristics) | scan entry candidate |
| `quant_nanggroe/engine/strategy_audit_runner.py` | Strategy audit runner entry candidate | scan entry candidate |

**Not found by exact pattern check**: `quant_nanggroe/qna.py` (no exact match during probe).

## 3. API Wiring

- Central app: `quant_nanggroe/api/app.py` creates FastAPI app, wires middleware/CORS/auth/rate-limit/observability and mounts route modules.
- Route package: `quant_nanggroe/api/routes/__init__.py` lists mounted route modules; also contains unmounted/conditional notes (inspect file for current state).
- `quant_nanggroe/api/routes/whatsapp.py` defines/uses `WhatsAppGateway`-related behavior (registry class observed by scan).
- Static scan saw **route import references** (`api.routes`) from account/route modules; full mount table should be validated against `app.py` include_router calls before refactor.

## 4. Agent Wiring

- Registry/factory: `quant_nanggroe/agents/registry.py` defines `AgentRegistry` and `AgentFactory` (targeted read).
- Agent modules importing registry (scan): `agents/crypto/agent.py`, `agents/execution/agent.py`, `agents/forex/agent.py`, `agents/graph.py`, `agents/macro/agent.py`, `agents/portfolio/agent.py`, `agents/researcher/agent.py`, `agents/risk/agent.py`, `agents/strategist/agent.py`, `agents/trader/agent.py`.
- Bridge layer present: `agents/aihf_bridge.py::AIHFBridge`, `agents/bridges/kelly_bridge.py::KellyBridge`, `agents/bridges/risk_gate_bridge.py::RiskGateBridge`, `agents/hedge_fund_bridge.py::HedgeFundBridge`, `engine/kelly/backtest_integration.py::KellyBacktestBridge`, `engine/mcp_bridge.py::MCPBridge/FOMOBridge/HNBridge/PapersBridge`.
- Risk: multiple bridge concepts overlap; confirm runtime ownership before porting.

## 5. Strategy Wiring

- Primary registry: `quant_nanggroe/engine/strategies/registry.py` defines `StrategyRegistry` and lifecycle registry classes (targeted read).
- Heavy importer fan-in: 40+ strategy modules import `engine.strategies.registry` (scan sample includes adaptive/adx/algebra/alternative_data_signals/amdx/archive/* etc.).
- Secondary/parallel registries observed: `engine/strategies/quantmuse/registry.py::StrategyRegistry`, `engine/registry.py::AutoRegistry`, `engine/strategy/_registry_impl.py::WalkForwardRegistry`, `engine/factors/registry.py::FactorRegistry`, `skills/registry.py::SkillRegistry`.
- API strategy route imports strategy registry: `quant_nanggroe/api/routes/strategy.py`.
- Data contract: strategies generally depend on `engine.strategies.base` (164 imports) and `engine.strategies.risk_mixin` (65 imports), indicating base-class/mixin contract concentration.

## 6. Exchange / Broker Wiring

- Factory: `quant_nanggroe/exchange/factory.py` defines `ExchangeFactoryConfig`, `ExchangeFactoryError`, `ExchangeFactory` (targeted read).
- Related factory/registry: `exchange/quantdinger_factory.py::QuantDingerFactory`, `exchange/broker_pack.py::BrokerPackRegistry`, `exchange/clients/__init__.py::_LazyClientRegistry`.
- Adapters/clients live under `exchange/` (36 files total); static scan indicates adapter selection likely centralized in factory but runtime path requires call tracing from services/live engine.
- No static importers were detected for `quant_nanggroe.exchange.factory` by normalized module key; verify dynamic import/string-based loading or alternate import forms before concluding dead.

## 7. Execution / Gateway / Order Wiring

- Execution gateway: `quant_nanggroe/engine/execution/order_gateway.py` (targeted read). Static importers: `engine/risk/cot_position_guard.py`, `engine/risk/pending_orders.py`, `exchange/mt5_broker.py`, `hedge_fund/execution/orders.py`, `hedge_fund/multipair.py`, `hedge_fund/portfolio/main.py`.
- Execution manager: `engine/execution/execution_manager.py` exists (scan found) but no static importers by normalized key; inspect dynamic/runtime wiring.
- Order models/contracts: `engine/execution/order.py` imported by `engine/execution/manager.py`; `engine/state/order_tracker.py` imported by `engine/state/__init__.py`; `hedge_fund/execution/orders.py` imported by `hedge_fund/execution/__init__.py` and `hedge_fund/portfolio/main.py`.
- State ownership signal: multiple order representations (`engine.execution.order`, `hedge_fund.execution.orders`, state tracker) suggest split domain contracts; map canonical order DTO before Rust port.

## 8. State Ownership / Data Contracts (Observed)

| State/Contract | Owner/Location | Notes |
|---|---|---|
| App service singletons | `quant_nanggroe/services.py` via `app.state._services` | shared process-local service container; kill-switch configured for cross-worker sharing |
| Kill-switch state/file | `services.py`/kill-switch module wiring | C5 indicates shared file across API worker/daemon/bridge; verify filesystem path & atomicity |
| Strategy registration/lifecycle | `engine/strategies/registry.py` (+ parallel registries) | high fan-in; possible duplicate registration systems |
| Agent registration/factory | `agents/registry.py` | agents register/import registry directly |
| Execution order flow | `engine/execution/order_gateway.py`, `engine/execution/*`, `hedge_fund/execution/orders.py` | split between engine and hedge_fund packages |
| Market/order/position types | `quant_nanggroe/types/*` | imported broadly (`types.market`, `types.orders`, `types.positions`) |
| Provider/data abstractions | `data/providers/base.py`, `engine/data/provider_registry.py`, `data/provider_registry.py` | duplicate provider registry naming across packages |

## 9. Duplicate / Orphan / Parallel-Structure Candidates

### Duplicate-content groups (scan hash)
- `quant_nanggroe/accounts/__init__.py`, `quant_nanggroe/engine/risk/tests/__init__.py`
- `quant_nanggroe/channels/__init__.py`, `quant_nanggroe/database/alembic/versions/__init__.py`, `quant_nanggroe/engine/api/ws/__init__.py`, `quant_nanggroe/engine/online/__init__.py`, `quant_nanggroe/engine/portfolio/tests/__init__.py`, `quant_nanggroe/engine/smc/__init__.py`, `quant_nanggroe/engine/strategies/tests/__init__.py`, `quant_nanggroe/engine/tests/__init__.py`, `quant_nanggroe/research/__init__.py`

### Never-imported candidates (static, top areas)

| Area | Never-imported count |
|---|---:|
| `engine` | 373 |
| `api` | 42 |
| `agents` | 34 |
| `exchange` | 27 |
| `data` | 25 |
| `tests` | 14 |
| `hedge_fund` | 9 |
| `utils` | 8 |
| `memory` | 7 |
| `providers` | 6 |
| `research` | 5 |
| `database` | 4 |
| `security` | 4 |
| `accounts` | 2 |
| `channels` | 2 |
| `strategies` | 2 |
| `types` | 2 |
| `auto_aware.py` | 1 |
| `bridge` | 1 |
| `config` | 1 |
| `config_manager.py` | 1 |
| `core` | 1 |
| `daemons` | 1 |
| `db` | 1 |
| `execution.py` | 1 |
| `guardian_cli.py` | 1 |
| `live_engine.py` | 1 |
| `llm` | 1 |
| `mcp` | 1 |
| `services.py` | 1 |
| `skill_autogen.py` | 1 |

**Caveat**: static "never imported" does not prove dead code. Dynamic imports, plugin registration, CLI entrypoints, tests, reflection, and string-based loading can be runtime-live.

## 10. Key Risks / Unknowns

- **Dynamic wiring blind spot**: factory/registry modules with zero static importers (`services`, `live_engine`, `api.app`, `exchange.factory`, `execution_manager`) may be loaded by CLI/framework/string import.
- **Parallel registries/bridges**: multiple registry and bridge implementations increase drift risk; define canonical owner per domain before port.
- **Split execution domains**: engine execution and hedge_fund execution both define order/execution concepts; verify contract parity.
- **API mount truth**: route files existing != route mounted; confirm with `app.py` include_router and runtime OpenAPI.
- **Stale graph artifacts**: `graphify-out` commit hash mismatch; do not treat as current wiring truth.
- **Missing qna.py**: expected CLI/module name not found at root of package; confirm actual CLI entrypoint (`pyproject.toml`, scripts, launcher).

## 11. Recommended Next Trace (before Rust port)

1. Build runtime call graph from actual entrypoints (`uvicorn quant_nanggroe.api.app:app`, live engine launcher, hedge fund main) with import hooks/tracing.
2. Confirm canonical registries/factories by resolving all instantiations of `*Registry`, `*Factory`, `*Gateway`, `*Bridge`.
3. Extract execution path: signal -> risk -> gateway -> broker adapter -> journal/order state -> reconciliation.
4. Diff parallel/duplicate modules and mark canonical/deprecated with evidence.
5. Produce port boundaries: keep Python orchestration/LLM, isolate deterministic execution/risk kernels as Rust candidates behind narrow contracts.

## 12. Key Module Importers (static scan)

| Module | Static importer count (sampled) | Sample importers |
|---|---:|---|
| `quant_nanggroe.services` | 0 |  |
| `quant_nanggroe.live_engine` | 0 |  |
| `quant_nanggroe.engine_bridge` | 2 | `live_engine.py`, `tests/test_engine_price_provider.py` |
| `quant_nanggroe.engine_production_bridge` | 1 | `live_engine.py` |
| `quant_nanggroe.api.app` | 0 |  |
| `quant_nanggroe.api.routes` | 1 | `accounts/connections.py` |
| `quant_nanggroe.agents.registry` | 10 | `agents/crypto/agent.py`, `agents/execution/agent.py`, `agents/forex/agent.py`, `agents/graph.py`, `agents/macro/agent.py`, `agents/portfolio/agent.py` |
| `quant_nanggroe.engine.strategies.registry` | 40 | `api/routes/strategy.py`, `engine/strategies/adaptive_moving_average.py`, `engine/strategies/adx_strategy.py`, `engine/strategies/algebra.py`, `engine/strategies/alternative_data_signals.py`, `engine/strategies/amdx.py` |
| `quant_nanggroe.exchange.factory` | 0 |  |
| `quant_nanggroe.engine.execution.order_gateway` | 6 | `engine/risk/cot_position_guard.py`, `engine/risk/pending_orders.py`, `exchange/mt5_broker.py`, `hedge_fund/execution/orders.py`, `hedge_fund/multipair.py`, `hedge_fund/portfolio/main.py` |
| `quant_nanggroe.engine.execution.execution_manager` | 0 |  |
| `quant_nanggroe.hedge_fund.portfolio.main` | 1 | `hedge_fund/portfolio/__init__.py` |
| `quant_nanggroe.engine.execution.order` | 1 | `engine/execution/manager.py` |
| `quant_nanggroe.engine.state.order_tracker` | 1 | `engine/state/__init__.py` |
| `quant_nanggroe.hedge_fund.execution.orders` | 2 | `hedge_fund/execution/__init__.py`, `hedge_fund/portfolio/main.py` |

## 13. Entry Candidates / `has_main` (static)


- `quant_nanggroe/agents/coder.py`
- `quant_nanggroe/engine/agentic/loop_base.py`
- `quant_nanggroe/engine/browser_tester.py`
- `quant_nanggroe/engine/edge_automation.py`
- `quant_nanggroe/engine/options/black_scholes.py`
- `quant_nanggroe/engine/options/implied_vol.py`
- `quant_nanggroe/engine/options/ssvi.py`
- `quant_nanggroe/engine/qa_server.py`
- `quant_nanggroe/engine/qna_autonomous_loop.py`
- `quant_nanggroe/engine/qna_final_integration.py`
- `quant_nanggroe/engine/risk/tests/test_expected_returns.py`
- `quant_nanggroe/engine/risk/tests/test_experiment_feedback.py`
- `quant_nanggroe/engine/risk/tests/test_objective_functions.py`
- `quant_nanggroe/engine/risk/tests/test_result_wrapper.py`
- `quant_nanggroe/engine/risk/tests/test_risk_models_psd.py`
- `quant_nanggroe/engine/risk/tests/test_wave_e10_margin_suspend.py`
- `quant_nanggroe/engine/strategy_audit_runner.py`
- `quant_nanggroe/engine/tests/test_pricing_context.py`
- `quant_nanggroe/engine/uacc_automation.py`
- `quant_nanggroe/research/experiment_contract.py`
- `quant_nanggroe/tests/test_journal_sync.py`
- `quant_nanggroe/tests/test_new_modules.py`

## 14. Registry/Factory/Gateway/Bridge Classes (scan)

| File | Class |
|---|---|
| `agents/aihf_bridge.py` | `AIHFBridge` |
| `agents/bridges/kelly_bridge.py` | `KellyBridge` |
| `agents/bridges/risk_gate_bridge.py` | `RiskGateBridge` |
| `agents/hedge_fund_bridge.py` | `HedgeFundBridge` |
| `agents/registry.py` | `AgentRegistry` |
| `agents/registry.py` | `AgentFactory` |
| `api/routes/whatsapp.py` | `WhatsAppGateway` |
| `backtest/strategy_factory.py` | `StrategyFactory` |
| `data/provider_registry.py` | `ProviderRegistry` |
| `engine/data/provider_registry.py` | `ProviderRegistry` |
| `engine/factors/registry.py` | `FactorRegistry` |
| `engine/kelly/backtest_integration.py` | `KellyBacktestBridge` |
| `engine/mcp_bridge.py` | `FOMOBridge` |
| `engine/mcp_bridge.py` | `HNBridge` |
| `engine/mcp_bridge.py` | `PapersBridge` |
| `engine/mcp_bridge.py` | `MCPBridge` |
| `engine/registry.py` | `AutoRegistry` |
| `engine/risk/margin_suspend.py` | `SuspensionRegistry` |
| `engine/risk/tests/test_experiment_feedback.py` | `TestCreateFeedbackFactory` |
| `engine/risk/tests/test_wave_e10_margin_suspend.py` | `TestSuspensionRegistry` |
| `engine/risk/tests/test_wave_e10_margin_suspend.py` | `TestGlobalRegistry` |
| `engine/strategies/quantmuse/registry.py` | `StrategyRegistry` |
| `engine/strategies/registry.py` | `LifecycleRegistryError` |
| `engine/strategies/registry.py` | `StrategyLifecycleRegistry` |
| `engine/strategies/registry.py` | `StrategyRegistry` |
| `engine/strategy/_registry_impl.py` | `_RegistryEncoder` |
| `engine/strategy/_registry_impl.py` | `WalkForwardRegistry` |
| `engine/visualization/chart_factory.py` | `ChartFactory` |
| `engine/visualization/charts.py` | `ChartFactory` |
| `exchange/broker_pack.py` | `BrokerPackRegistry` |
| `exchange/clients/__init__.py` | `_LazyClientRegistry` |
| `exchange/factory.py` | `ExchangeFactoryConfig` |
| `exchange/factory.py` | `ExchangeFactoryError` |
| `exchange/factory.py` | `ExchangeFactory` |
| `exchange/quantdinger_factory.py` | `QuantDingerFactory` |
| `skills/registry.py` | `SkillRegistry` |
