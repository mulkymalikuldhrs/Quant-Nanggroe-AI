> **⚠️ TIER 5 — read hearsay: a claim, not a measurement. Verify with `python scripts/verify_truth.py --check`; policy lives in `CANONICAL.md`.**

# Graphify Audit — Quant-Nanggroe-AI-worktree

Generated: 2026-11-12 (audit pass). Source of truth for measurements: `graphify-out/graph.json` (built_at_commit `d91046ea`, matches `git rev-parse HEAD`).

## TLDR

Graphify output is present and current (commit matches HEAD). Knowledge graph: 27,343 nodes / 50,277 links across 1,392 communities; 95% EXTRACTED, 5% INFERRED. Codebase-memory-mcp is separately indexed and ready (25,369 nodes / 146,268 edges). No `graph.html` is present. 215 degree-0 "orphan" nodes exist but are almost entirely generic stdlib/type labels and empty `__init__.py` files — noise, not real orphans.

## 1. Inventory

| Artifact | Present | Size |
|---|---|---|
| `graphify-out/graph.json` | yes | 24.6 MB |
| `graphify-out/GRAPH_REPORT.md` | yes | 384 KB |
| `graphify-out/manifest.json` | yes | 305 KB |
| `graphify-out/.graphify_labels.json` | yes | 52 KB |
| `graphify-out/.graphify_detect.json` | yes | 175 KB |
| `graphify-out/.graphify_ast.json` | yes | 29.3 MB |
| `graphify-out/graph.html` | **no** | — |
| `graphify-out/2026-11-12/` | yes (older snapshot) | graph.json 25.5 MB |
| `graphify-out/cache/` | yes | ast cache + stat-index |

Corpus: 1,737 files, ~1.82M words. Report verdict: corpus large enough that graph structure adds value.

## 2. Graph stats (graph.json)

- Nodes: 27,343
- Links: 50,277 (undirected, simple graph)
- Communities: 1,392 (215 are singletons; 325 have ≤3 nodes)
- File types: code 17,439; rationale 8,696; document 1,208
- Relation types: calls 10,956; contains 9,183; rationale_for 8,696; references 5,860; method 5,808; imports 3,812; imports_from 2,362; uses 1,882; inherits 962; indirect_call 520; re_exports 187; defines 49
- Confidence: EXTRACTED 47,508 (95%); INFERRED 2,769 (5%, avg 0.57)
- Extraction cost: 0 input / 0 output tokens
- Staleness: built_at_commit `d91046ea` == `git rev-parse HEAD` → **current, not stale**

## 3. God nodes (highest degree)

From `graph.json` degree count:

| # | Node | Degree | Source |
|---|---|---|---|
| 1 | `safe_div()` | 275 | `quant_nanggroe/engine/factors/base.py` |
| 2 | `BaseModel` | 270 | `quant_nanggroe/engine/models/base.py` |
| 3 | `datetime` | 262 | (stdlib, unlinked generic) |
| 4 | `StrategyParameters` | 217 | `quant_nanggroe/engine/strategies/base.py` |
| 5 | `api-client.ts` | 215 | `dashboard/src/lib/api-client.ts` |
| 6 | `ValueError` | 184 | (stdlib, unlinked generic) |
| 7 | `rank()` | 153 | `quant_nanggroe/engine/factors/base.py` |
| 8 | `ts_mean()` | 151 | `quant_nanggroe/engine/factors/base.py` |
| 9 | `KillSwitch` | 149 | `quant_nanggroe/engine/risk/kill_switch.py` |
| 10 | `TimeFrame` | 147 | `quant_nanggroe/types/market.py` |
| 11 | `RiskMixin` | 144 | `quant_nanggroe/engine/strategies/risk_mixin.py` |
| 12 | `ts_corr()` | 135 | `quant_nanggroe/engine/factors/base.py` |
| 13 | `OrderBook` | 132 | `quant_nanggroe/types/market.py` |
| 14 | `base.py` | 130 | `quant_nanggroe/engine/strategies/base.py` |
| 15 | `StrategyRegistry` | 126 | `quant_nanggroe/engine/strategies/registry.py` |

Relevance: god nodes are the core abstractions of the QNA money path (factors base, strategy base/registry, market types, kill switch, risk mixin, dashboard api-client). This matches the documented architecture (`engine/risk/kill_switch.py`, `engine/strategies/registry.py`, `types/market.py`). High connectivity confirms these are central hubs; changes here have wide blast radius.

## 4. Communities

1,392 total communities. Top 25 by node count:

| Size | Community id | Label |
|---|---|---|
| 229 | 1 | TimeFrame |
| 227 | 37 | QNA STRATEGY AUDIT REPORT |
| 218 | 0 | StrategyRegistry |
| 205 | 4 | qlib158_part1.py |
| 195 | 2 | autonomous.py |
| 189 | 57 | grid_executor.py |
| 182 | 29 | risk_config.py |
| 167 | 17 | .get_high_impact_events |
| 155 | 20 | _phase5_verify.py |
| 155 | 284 | TestAttribution |
| 146 | 38 | test_kill_switch_halt_visibility.py |
| 143 | 115 | UniverseBuilder |
| 133 | 11 | .__init__ |
| 129 | 64 | measure_oos_evidence.py |
| 129 | 258 | v8.0.2 — Candle Scheduler + Dashboard + Critical Fixes |
| 128 | 12 | .execute_order |
| 122 | 9 | ExecutionManager |
| 122 | 18 | _p5_diag.py |
| 108 | 619 | XGBoostAlpha |
| 106 | 25 | test_sse_route_streaming.py |
| 105 | 30 | test_journal_unresolved.py |
| 105 | 55 | test_zero_trade_metrics_not_zero.py |
| 105 | 7 | RiskManager |
| 105 | 41 | TradingGraph |
| 102 | 100 | state.py |

Observations:
- Cohesion values in `GRAPH_REPORT.md` are low (0.01–0.29), typical for a large mixed codebase; communities are large and loosely coupled.
- Largest communities cluster by file/feature (strategies, factors, providers, tests), which matches the repo's module layout.
- 215 singleton communities correspond exactly to the 215 degree-0 orphan nodes (see below).

## 5. Orphans (degree-0 nodes)

Count: **215** (0.79% of 27,343). All are `file_type=code`.

Breakdown:
- 190 nodes with empty `source_file` — these are generic/unlinked labels: `BaseModel`, `AccountType`, `Position`, `Order`, `OrderSide`, `OrderType`, `Any`, `TimeFrame`, `OHLCV`, `Ticker`, `OrderBook`, `DataProvider`, `ABC`, `FastAPI`, `OrderRequest`, `PositionsResponse`, `RiskCheckResponse`, `KillSwitch`, `datetime`, `ValueError`, `ndarray`, etc. (stdlib/built-in type names extracted as nodes but never connected to a definition).
- 25 nodes tied to real files: empty `__init__.py` packages (`fedwatch`, `quant_nanggroe/agents/smc`, `channels`, `daemons`, `database/alembic/versions`, `engine/execution/brokers`, `engine/online`, `engine/pattern_recorder`, `engine/portfolio/tests`, `engine/risk/optim`, `engine/risk/tests`, `engine/smc`, `engine/strategies/tests`, `research`, `smc`), plus `dashboard/vitest.config.ts`, `pyproject.toml` (`quant-nanggroe-ai`), `quant_nanggroe/research/expansion_data.py`, `scratchpad/mt5_check.py`, `scripts/audit_wf_registry.py`.

Assessment: These are **not true code orphans** of live modules — they are extraction artifacts (unlinked type/stdlib labels and trivial `__init__.py` files). No live trading-path module is orphaned. The money-path abstractions (`KillSwitch`, `RiskManager`, `OrderBook`, `StrategyRegistry`) all have high degree (149, 105, 132, 126 respectively) and are well-connected.

## 6. Import cycles

`GRAPH_REPORT.md` lists 1-file cycles, all of the form `quant_nanggroe/<pkg>/__init__.py -> quant_nanggroe/<pkg>/__init__.py`. These are self-references of package `__init__` modules, not real circular imports between distinct modules. Not a correctness concern.

## 7. codebase-memory-mcp (separate index)

Indexed and ready:

- Project `D-repositories-Quant-Nanggroe-AI-worktree`: status `ready`, 25,369 nodes, 146,268 edges, root `D:/repositories/Quant-Nanggroe-AI-worktree`, branch `master`, HEAD `d91046ea428b2908ca8d64e294ab609af584aaf2`.
- Project `QNA-quant_nanggroe` (subtree `quant_nanggroe`): 14,579 nodes, 84,036 edges (worktree, same HEAD).

So the codebase is indexed in codebase-memory-mcp; graphify and codebase-memory-mcp are two separate knowledge graphs (graphify = `graphify-out/graph.json`; codebase-memory-mcp = SQLite property graph). Both are current with HEAD.

## 8. Relevance assessment

- The graph is current and covers the full repo (code + docs + rationale). It is useful for navigation: god nodes and communities point at the real core abstractions and the test clusters.
- The graph is large (27k nodes) with low cohesion and many small communities; treat community labels as navigation hints, not module boundaries.
- The 215 "orphans" are noise (generic type labels + empty `__init__.py`); do not interpret them as dead code. The repo's `find_orphans.py` / phantom gates are the authoritative dead-code signals, not this graph.
- No `graph.html` is shipped, so interactive exploration relies on `graph.json` + `GRAPH_REPORT.md` or codebase-memory-mcp tools (`search_graph`, `trace_path`, `get_code_snippet`).
- The inferred edge set (2,769, avg 0.57) is small (5%); most structure is EXTRACTED (95%), so the graph is mostly trustworthy. Spot-check inferred edges before relying on them for safety-critical claims.

## 9. Recommendations (no code changes made)

1. Regenerate with `graphify update .` after any code change; current graph matches HEAD, so it is fresh.
2. For interactive exploration, prefer codebase-memory-mcp (`search_graph`/`trace_path`) since `graph.html` is absent.
3. If cleaning the graph, filter out generic stdlib labels (`datetime`, `Any`, `ValueError`, `Order`, etc.) and empty `__init__.py` nodes; they dominate the orphan list without adding value.
4. Keep `graphify-out/` and `codebase-memory-mcp` in sync; both are currently aligned to `d91046ea`.

Report file: `plan/reports/GRAPHIFY_AUDIT.md`
