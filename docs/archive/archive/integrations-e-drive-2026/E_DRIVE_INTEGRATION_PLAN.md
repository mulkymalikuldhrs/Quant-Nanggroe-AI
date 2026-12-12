ARCHIVED 2026-11-24 — superseded by plan/UNIFIED_MASTER_PLAN.md

# E-Drive Integration Plan

## Status
All 17 E:\ audits complete. This document now reflects concrete P0/P1/P2 integration mapping and immediate patch candidates.

## QNA Target Modules
- Execution Engine: `quant_nanggroe/engine/execution/`
- Backtest Engine: `quant_nanggroe/engine/backtest/`
- Strategy Registry: `quant_nanggroe/engine/strategies/`
- Risk Management: `quant_nanggroe/engine/risk/`
- Data Pipeline: `quant_nanggroe/engine/data/`
- Dashboard/UI: `dashboard/` + Obsidian vault sync

## Integration Priority Matrix

### P0 — Immediate QNA Strengthening
| Repo | Priority | Target Module | Effort | Risk |
|------|----------|---------------|--------|------|
| **freqtrade** | P0 | `engine/backtest/`, `engine/strategies/`, risk protections | Medium | GPLv3; adapt engine/strategy interfaces |
| **PyPortfolioOpt** | P0 | `engine/risk/` or new `engine/portfolio/optim/` | Low | Permissive; standalone lib |
| **open-bloomberg-terminal** | P0 | `dashboard/src/components/terminal/` | Medium | MIT/CC; Next.js panels |
| **openterm** | P0 | `engine/api/`, WebSocket layer | High | AGPL/CC; backend patterns |

### P1 — Near-Term Enhancements
| Repo | Priority | Target Module | Effort | Risk |
|------|----------|---------------|--------|------|
| **QuantDinger** | P1 | API server, strategy registry, PostgreSQL state | High | Apache 2.0; full stack |
| **QuantMuse** | P1 | Dashboard, strategy registry, backtest engine, risk controls | Medium | MIT |
| **QLib** | P1 | Data pipeline, backtest harness | High | MIT; dataset format coupling |
| **RD-Agent** | P1 | Agentic research loop, UI monitoring | Medium | MIT; Docker/Linux-first |
| **FinancePy** | P1 | Pricing models, curves/surfaces, risk | Medium | GPL-3.0; adapter needed |

### P1 Implementation Status — 2026-10-07

All five P1 E:-repo integrations are **IMPLEMENTED** (adapter-only, fail-closed,
optional-dependency gated; no upstream code drops).

| Repo | Commit | Delivered | Tests |
|------|--------|-----------|-------|
| **QuantMuse** | `abd0587d` | strategy/backtest/risk/fetchers/panel adapters; registered in `StrategyRegistry` | 6 passed |
| **QLib** | `abd0587d` | strategy + backtest adapters; registered in `StrategyRegistry` | 6 passed |
| **QuantDinger** | `6db36790` | strategy adapter, 8 canonical actions mapped, registered | 29 passed |
| **FinancePy** | `7efb15a2` + GPL lazy-import fix `3c1bdd62` | pricing/greeks/fetchers; FinancePy lazy-imported inside `require_*` functions (GPL boundary) | 6 passed, 4 skipped (fail-closed without optional dep) |
| **RD-Agent** | `aa6212ef` + `1d5d0699` | loop + factor adapters; lazy `require_rdagent()`, QNA-owned loop state | 27 passed (13 loop + 14 factor adapter; 41 incl. pre-existing contract tests) |

**P0 baseline** (committed earlier): PyPortfolioOpt optimizer
(`engine/portfolio/optimizer.py`), FreqTrade strategy adapter
(`engine/strategies/freqtrade_adapter.py`), quote/Markowitz dashboard
panels, and the WebSocket market-stream router (`engine/api/ws/`).

### P2 — Future Expansion
| Repo | Priority | Target Module | Effort | Risk |
|------|----------|---------------|--------|------|
| **FinceptTerminal** | P2 | Desktop UI patterns, analytics wrappers | Medium | Installed app; source limited |
| **tradingagents** | P2 | LLM agent orchestration, dataflows | Medium | License unknown; LangChain coupling |
| **Vibe-Trading** | P2 | Execution/risk overlays, quantlib | Medium | MIT |
| **TradeBobbyTerminal** | P2 | Terminal UX patterns, ICT/SMC strategies | Medium | MIT |
| **OpenAlice** | P2 | Execution broker patterns | Medium | AGPL-3.0 |
| **OpenStock** | P2 | Auth/alert/watchlist models | Low | AGPL-3.0 |
| **openticker** | P2 | Market data adapter patterns | Low | MIT |

### P3 — Reference Only
| Repo | Priority | Target Module | Effort | Risk |
|------|----------|---------------|--------|------|
| **puck** | P3 | Dashboard page composer | Low | MIT |

## Reusable Infrastructure Candidates
- Brokers: MT5 adapter, paper broker, vibe broker
- Data feeds: OHLCV loaders, CSV/cache layer
- Risk: kill switch, governance veto, drawdown monitors
- Backtest: execution simulators, cost models
- Strategies: momentum, mean reversion, volatility breakout

## Immediate P0 Integration Patches

### 1. freqtrade strategy interface adapter
- **Action**: Port `freqtrade.strategy.IStrategy` interface pattern into QNA registry
- **Files**: `quant_nanggroe/engine/strategies/base.py`, `quant_nanggroe/engine/strategies/registry.py`
- **Why**: Unified strategy interface enables plug-and-play strategy deployment
- **Risk**: License contamination risk; adapter-only, no code copy

### 2. PyPortfolioOpt discrete allocation
- **Action**: Add optimizer wrapper under `quant_nanggroe/engine/risk/optim/`
- **Files**: new `quant_nanggroe/engine/risk/optim/pyportfolioopt_adapter.py`
- **Why**: Efficient frontier and discrete allocation directly strengthen portfolio construction
- **Risk**: Low; standalone lib with permissive license

### 3. open-bloomberg-terminal panel components
- **Action**: Port terminal dashboard panels into QNA `dashboard/src/components/terminal/`
- **Files**: new panel components under `dashboard/src/components/terminal/panels/`
- **Why**: Immediate UI/UX upgrade with quant-specific panels (Markowitz, CAPM, etc.)
- **Risk**: Medium; data-fetch patterns need QNA backend wiring

### 4. openterm WebSocket streaming pattern
- **Action**: Add WebSocket streaming service under `quant_nanggroe/engine/api/ws/`
- **Files**: new `quant_nanggroe/engine/api/ws/market_stream.py`
- **Why**: Real-time streaming enables live dashboard updates
- **Risk**: High; adapter/source coupling needs hardening

## Next Steps
1. Draft P0 adapter stubs in QNA codebase
2. Implement P0 wire-up with parallel sub-agents
3. Run tests after each adapter integration
4. Update docs and Obsidian
5. Re-test full suite and push

### 5. QuantMuse strategy/backtest/risk/fetcher adapters
- **Action**: Add thin adapters under `quant_nanggroe/engine/strategies/`, `backtest/`, `risk/`, `data/`
- **Files**:
  - `quant_nanggroe/engine/strategies/quantmuse_adapter.py`
  - `quant_nanggroe/engine/backtest/quantmuse_backtest.py`
  - `quant_nanggroe/engine/risk/quantmuse_risk.py`
  - `quant_nanggroe/engine/data/quantmuse_fetchers.py`
- **Why**: Strategy interface, backtest runner, risk metrics, and data normalization from QuantMuse
- **Risk**: Low; MIT license, adapter-only, optional dep gate

### 6. QLib strategy/backtest/dataset/online adapters
- **Action**: Add thin adapters under `quant_nanggroe/engine/strategies/`, `backtest/`, `data/`, `online/`
- **Files**:
  - `quant_nanggroe/engine/strategies/qlib_strategy_adapter.py`
  - `quant_nanggroe/engine/backtest/qlib_backtest_adapter.py`
  - `quant_nanggroe/engine/data/qlib_dataset_adapter.py`
  - `quant_nanggroe/engine/online/qlib_online_adapter.py`
- **Why**: Strategy interface, backtest harness, dataset schema, rolling inference from QLib
- **Risk**: Medium; MIT license but dataset format coupling; avoid Qlib binary formats

### 7. FinancePy pricing/greeks adapters
- **Action**: Add thin pricing adapters under `quant_nanggroe/engine/pricing/`
- **Files**:
  - `quant_nanggroe/engine/pricing/schedule_utils.py`
  - `quant_nanggroe/engine/pricing/financepy_curves.py`
  - `quant_nanggroe/engine/pricing/financepy_pricer.py`
  - `quant_nanggroe/engine/pricing/greeks.py`
- **Why**: Curve/surface building, vanilla/fixed-income/FX pricing, greeks computation
- **Risk**: High; GPL-3.0 license requires adapter-only runtime calls, no source copying

### 8. RD-Agent loop and factor adapters
- **Action**: Add RD-Agent core adapters under `quant_nanggroe/engine/agentic/` and `factors/`
- **Files**:
  - `quant_nanggroe/engine/agentic/rdagent_conf.py`
  - `quant_nanggroe/engine/agentic/rdagent_loop.py`
  - `quant_nanggroe/engine/factors/rdagent_factor_adapter.py`
- **Why**: Research loop orchestration, factor proposal/experiment feedback, hypothesis tracking
- **Risk**: Medium; MIT license but strong Qlib/Docker coupling in upstream; adapter must import only rdagent.core

---
## Cross-cutting adapter contract (house style for P1)

1. Mirror the upstream canonical vocabulary locally (never import
   the upstream stack at module load).
2. Lazy-import the optional dependency inside the require/compute
   function; fail closed with a typed error when absent.
3. Every failure mode (missing wrapped strategy, missing method,
   exception, invalid action, NaN confidence) returns a safe
   `HOLD` sentinel with actionable reasoning — never a fabricated
   result.
4. Adapters are adapter-only: no upstream source code is copied
   into QNA (FinancePy is GPL-3.0; the boundary is enforced by
   lazy runtime linkage only).

Registry wiring: `@StrategyRegistry.register` on
`quantmuse_adapter`, `qlib_adapter`, and `quantdinger_adapter`.
The strategies package auto-import loop
(`quant_nanggroe/engine/strategies/__init__.py`) fires the
decorators at package load, so all three resolve via
`StrategyRegistry.get(...)` and instantiate via
`create_strategy(...)`.

Verified at HEAD `3bbfb56f` (== `origin/master`): full engine
suite **105 passed, 4 skipped**.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
