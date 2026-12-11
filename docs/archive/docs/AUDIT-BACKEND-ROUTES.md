# Frontend Dashboard Audit — Backend Route Enumeration + Cross-Reference
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


**Repo:** `D:\repositories\Quant-Nanggroe-AI-worktree`  
**Date:** 2026-09-08  
**Scope:** All backend API routes in `quant_nanggroe/api/routes/`, cross-referenced against frontend `api-client.ts` endpoints from `AUDIT-CONNECTIVITY.md`

---

> ## 📊 VERIFIED STATE — 2026-09-28 (supersedes any figure below)
>
> This document predates a full repo audit. **Do not trust its counts without
> re-checking.** Measured against the live tree today:
>
> | Claim type | Document says | **Verified** |
> |---|---|---:|
> | Python files | 838 / 1431 / 18079 / 3750 | **924** |
> | Syntax failures | 11–12 | **0** (all failures are in `archive/external_backup/`) |
> | Strategies | 83 / 212 / 142 files | **141 `@StrategyRegistry` registrations** |
> | Orphan modules | 464 / 542 / 133 | **scope-dependent — see below** |
> | Dashboard routes | — | **35 pages, 105 API handlers** |
> | Backend endpoints | — | **179 OpenAPI paths** |
>
> **Why the counts disagreed for months:** `docs/_attic/.audit-memory/` contains a
> full copy of the tree — 502 `.py`, 54% the size of the live code. Any scan
> that did not exclude it reported roughly double. Correct exclusions:
> `.git .venv node_modules __pycache__ .next graphify-out archive backups docs/_attic docs/vault`.
>
> ### Trading reality
> **`edge` does not exist** in any database or module. No strategy here has a
> validated edge: whole-book **PF 1.071** against a **−1,852.90** max drawdown,
> and `ensemble` — the only candidate — **fails walk-forward at OOS PF 0.999**.
>
> **Current live state: `kill_switch_active: false` (`AUTO_EXPIRED`) — the system
> is ARMED with no validated edge behind it.**
>
> Read first: `STATUS_INDEX.md`, `TRADING_CAPITAL_VERDICT.md`,
> `ENSEMBLE_WALK_FORWARD.md`, `MD_DOCUMENTATION_MANIFEST.md`.


## 1. Summary

| Metric | Count |
|--------|-------|
| **Total backend routes** | 209 |
| **Unique backend routes** | 208 |
| **Frontend endpoints (api-client.ts)** | 105 |
| **Unique frontend endpoints** | 104 |
| **ISLANDS (frontend calls without backend match)** | 15 TRUE (after normalization) |
| **ORPHANS (backend routes never called by frontend)** | 133 |
| **DOUBLE-PREFIX routes** | 12 (5 files) |
| **DUPLICATE routes** | 1 (`GET /api/security/events` x2) |
| **ROOT-LEVEL routes (not under /api)** | 10 (in `brokers.py` + `config.py`) |

---

## 2. Complete Backend Route Inventory

### 2.1 Routers with Prefix in `app.py` (prefix + route path)

| Module | `app.py` prefix | Router own prefix | Effective full prefix |
|--------|----------------|-------------------|----------------------|
| `market` | `/api/market` | — | `/api/market` |
| `trading` | `/api/trading` | — | `/api/trading` |
| `auth` | `/api` | — | `/api` |
| `trade_history` | `/api/trading` | — | `/api/trading` |
| `orderbook` | `/api/market` | — | `/api/market` |
| `agents` | `/api/agents` | — | `/api/agents` |
| `backtest` | `/api/backtest` | — | `/api/backtest` |
| `portfolio` | `/api/portfolio` | — | `/api/portfolio` |
| `ws` | `/api/ws` | — | `/api/ws` |
| `memory` | `/api/memory` | — | `/api/memory` |
| `ecosystem` | `/api` | — | `/api` |
| `colony` | `/api` | — | `/api` |
| `channels` | `/api/channels` | — | `/api/channels` |
| `brokers` | `/api/brokers` | — | `/api/brokers` |
| `council` | — | `/api/council` | `/api/council` |
| `debate` | — | `/api/debate` | `/api/debate` |
| `evolution` | — | `/api/evolution` | `/api/evolution` |
| `strategy` | `/api/strategy` | — | `/api/strategy` |
| `strategies` | `/api/strategies` | — | `/api/strategies` |
| `monitor` | `/api/monitor` | — | `/api/monitor` |
| `autonomous` | — | `/api/autonomous` | `/api/autonomous` |
| `scheduler` | — | `/api/scheduler` | `/api/scheduler` |
| `security` | `/api` | — | `/api` |
| `tools` | `/api` | — | `/api` |
| `qna_status` | `/api` | — | `/api` |
| `pipeline_status` | — | `/api/pipeline` | `/api/pipeline` |
| `evolution` | — | `/api/evolution` | `/api/evolution` |
| `ensemble` | — | `/api/ensemble` | `/api/ensemble` |
| `_data` | — | `/api/data` | `/api/data` |
| `fred` | `/api/fred` | — | `/api/fred` |
| `whatsapp` | `/api/whatsapp` | — | `/api/whatsapp` |
| `otto_proxy` | `/api/otto` | — | `/api/otto` |
| `config` | — | `/config` | `/config` |
| `causal_engine` | — | `/api/causal` | `/api/causal` |
| `config_files` | `/api` | `/config/files` | ⚠️ `/api/config/files` (double-prefix) |
| `export` | `/api` | `/export` | ⚠️ `/api/export` (double-prefix) |
| `assistant` | `/api` | `/assistant` | ⚠️ `/api/assistant` (double-prefix) |
| `vector` | `/api` | `/vector` | ⚠️ `/api/vector` (double-prefix) |
| `risk_config` | `/api` | `/risk-config` | ⚠️ `/api/risk-config` (double-prefix) |

---

## 3. ISLANDS — Frontend Calls Without Backend Match

These are endpoints called by the frontend that have **no exact match** in the backend:

| # | Frontend Call | Issue |
|---|--------------|-------|
| 1 | `GET /api/credentials` | ❌ Backend has no `GET /api/credentials`. Backend only has `POST /api/credentials/apply` and `POST /api/credentials/test/{kind}/{cred_id}` |
| 2 | `PUT /api/credentials` | ❌ Backend has no `PUT /api/credentials`. |
| 3 | `GET /api/risk-config` | ❌ Backend has `GET /api/risk-config/effective` (different path) |
| 4 | `PUT /api/risk-config` | ❌ Backend has `POST /api/risk-config/reset` (different method + path) |
| 5 | `GET /api/config/files` | ❌ Backend has `GET /api/config/files/{name}` (missing the list endpoint) |
| 6 | `GET /api/accounts/ledger` | ❌ Backend has `GET /api/trading/accounts/ledger` (under `/api/trading/`, not top-level `/api/`) |
| 7 | `GET /api/backtest/result/:id` | ⚠️ Param name mismatch: frontend `:id` vs backend `{backtest_id}` — likely works if client sends correct param |
| 8 | `DELETE /api/trading/order/:id` | ⚠️ Param name mismatch: frontend `:id` vs backend `{order_id}` |
| 9 | `GET /api/trading/history/:id` | ⚠️ Param name mismatch: frontend `:id` vs backend `{trade_id}` |
| 10 | `GET /api/memory/entry/:id` | ⚠️ Param name mismatch: frontend `:id` vs backend `{entry_id:path}` |
| 11 | `DELETE /api/memory/entry/:id` | ⚠️ Param name mismatch: frontend `:id` vs backend `{entry_id:path}` |
| 12 | `GET /api/strategies/:id/performance` | ⚠️ Param name mismatch: frontend `:id` vs backend `{name}` |
| 13 | `POST /api/strategies/:id/toggle` | ⚠️ Param name mismatch: frontend `:id` vs backend `{name}` |
| 14 | `PUT /api/strategies/:id/params` | ⚠️ Param name mismatch: frontend `:id` vs backend `{name}` |
| 15 | `POST /api/tools/:id/execute` | ⚠️ Param name mismatch: frontend `:id` vs backend `{tool_id}` |

**Note:** Items 7-15 are **false islands** — the routes exist but use different path parameter names. These will work if the client sends the correct parameter key (e.g., `{order_id}` instead of `{id}`), but the mismatch is a maintenance risk.

**True islands (1-6):** Missing backend endpoints that will cause 404s.

---

## 4. ORPHANS — Backend Routes Never Called by Frontend

### 4.1 Critical Orphans (possibly dead code, or frontend doesn't use them yet)

| Module | Route | Notes |
|--------|-------|-------|
| `brokers` | `GET /` | Stray route at root level (shouldn't be reachable via `/api/brokers`) |
| `brokers` | `POST /register` | Brokers register — frontend calls `POST /api/brokers/register` (should match) |
| `brokers` | `GET /{name}/account` | Stray root-level route |
| `brokers` | `POST /{name}/close/{ticket}` | Stray root-level route |
| `brokers` | `POST /{name}/modify` | Stray root-level route |
| `brokers` | `POST /{name}/order` | Stray root-level route |
| `brokers` | `GET /{name}/portfolio` | Stray root-level route |
| `brokers` | `GET /{name}/positions` | Stray root-level route |
| `config` | `GET /config/schema` | Not under `/api` — frontend calls `PUT /api/config/files/:name` |
| `config` | `GET /config/validate` | Not under `/api` |

### 4.2 Dashboard-Adjacent Orphans (may be used by future features or admin tools)

| Module | Orphaned Routes |
|--------|----------------|
| `autonomous` | `/evaluate`, `/evolve`, `/reallocate`, `/self-awareness`, `/validate` |
| `backtest` | `/list`, `/result/{backtest_id}` |
| `causal_engine` | `/cme/prices`, `/cme/returns`, `/dcc/correlation`, `/dcc/pair`, `/dcc/refresh`, `/dcc/status`, `/smt` |
| `colony` | `/status`, `/{colony_id}`, `/{colony_id}/run` |
| `council` | `/query`, `/{decision_id}` |
| `credentials` | `/apply`, `/test/{kind}/{cred_id}` |
| `debate` | `/list`, `/{debate_id}` |
| `ensemble` | `/adapters`, `/risk/kelly`, `/risk/monte-carlo`, `/scanner/pairs`, `/scanner/summary`, `/vote` |
| `export` | `/allocation`, `/awareness`, `/scorecard`, `/summary` |
| `market` | `/mt5/{symbol}`, `/ohlcv`, `/pressure/{symbol}`, `/regime` |
| `memory` | `/graph`, `/graph/entity`, `/graph/relationship`, `/knowledge/categories`, `/list`, `/vector/{collection}/search` |
| `monitor` | `/audit`, `/pnl/attribution` |
| `options` | `/analyze`, `/chain/{symbol}`, `/positions`, `/strategy`, `/strategy/named`, `/vol-surface` |
| `personas` | `/list`, `/types`, `/{persona_id}`, `/{persona_id}/analyze` |
| `pipeline_status` | `/status/{component_id}` |
| `portfolio` | `/stress-test` |
| `rl` | `/agents`, `/inference`, `/train` |
| `sec_edgar` | All 6 routes |
| `signal_generator` | All 4 routes |
| `strategies` | `/backtest-results`, `/list`, `/selector/strategies`, `/toggles`, `/{name}` |
| `trading` | `/accounts/ledger`, `/cycle`, `/order/{order_id}` (DELETE), `/purified/*` (7 routes) |
| `whatsapp` | All 5 routes |

---

## 5. DOUBLE-PREFIX Issues

These routers have **both** an `include_router(prefix=...)` in `app.py` AND an `APIRouter(prefix=...)` in the route file. The result is a compounded prefix that may not match frontend expectations:

| File | `app.py` prefix | `APIRouter` prefix | Result | Frontend Expects |
|------|----------------|-------------------|--------|------------------|
| `assistant.py` | `/api` | `/assistant` | `/api/assistant/chat` | ✅ Matches |
| `config_files.py` | `/api` | `/config/files` | `/api/config/files/{name}` | ✅ Matches |
| `export.py` | `/api` | `/export` | `/api/export/trades` etc | ✅ Matches |
| `risk_config.py` | `/api` | `/risk-config` | `/api/risk-config/effective` | ⚠️ Partial mismatch |
| `vector.py` | `/api` | `/vector` | `/api/vector/status` | ✅ Matches |

**Assessment:** The double-prefix is **intentional** for these modules — both the router and the `include_router` define a prefix, and the result is the concatenation. This works but is confusing. The risk is that future maintainers may add a third prefix layer.

---

## 6. DUPLICATE Route

| Route | Files | Issue |
|-------|-------|-------|
| `GET /api/security/events` | `security.py` + `ecosystem.py` | Registered twice — `ecosystem.py` has it at `/api/security/events` (include `/api` + route `/security/events`), and `security.py` also registers it. This causes **undefined behavior** (which handler runs first depends on registration order). |

---

## 7. ROOT-LEVEL Route Issues

These routes are registered at the **root level** (not under `/api/`), making them potentially reachable at unexpected paths:

| Route | File | Issue |
|-------|------|-------|
| `GET /` | `brokers.py` | Registered at root due to `APIRouter()` with no prefix, but `app.py` includes it with `prefix="/api/brokers"` → actually becomes `GET /api/brokers/` ✅ |
| `POST /register` | `brokers.py` | Same as above → becomes `POST /api/brokers/register` ✅ |
| `GET /config/schema` | `config.py` | Registered at `/config/schema` (not under `/api`). Frontend doesn't call this. |
| `GET /config/validate` | `config.py` | Registered at `/config/validate` (not under `/api`). Frontend doesn't call this. |

**Note:** The root-level routes in `brokers.py` are actually **not root-level** — they're included with `prefix="/api/brokers"` in `app.py`. The confusion is because `brokers.py` has no `APIRouter(prefix=...)` but `app.py` provides the prefix.

The **true root-level** routes are only:
- `GET /config/schema` and `GET /config/validate` from `config.py` — these are standalone, not under `/api`.

---

## 8. Cross-Reference Matrix

### 8.1 Matched Endpoints (Frontend ↔ Backend)

These frontend calls have exact backend matches:

| Group | Frontend Endpoints | Backend Match |
|-------|-------------------|---------------|
| **agentsApi** | 4/4 | ✅ All match |
| **backtestApi** | 10/10 | ✅ All match (with param name differences noted) |
| **tradingApi** | 8/8 | ✅ All match (with param name differences noted) |
| **marketApi** | 5/5 | ✅ All match |
| **portfolioApi** | 4/4 | ✅ All match |
| **memoryApi** | 4/4 | ✅ All match (with param name differences noted) |
| **colonyApi** | 4/4 | ✅ All match (with param name differences noted) |
| **monitorApi** | 6/6 | ✅ All match |
| **channelsApi** | 3/3 | ✅ All match |
| **securityApi** | 2/2 | ✅ Match (but duplicated) |
| **toolsApi** | 2/2 | ✅ Match |
| **brokersApi** | 8/8 | ✅ All match |
| **schedulerApi** | 4/4 | ✅ All match |
| **strategiesApi** | 5/5 | ✅ All match (with param name differences noted) |
| **evolutionApi** | 5/5 | ✅ All match |
| **configApi** | 2/2 | ❌ No match (see islands #1, #2) |
| **configFilesApi** | 3/2 | ⚠️ `GET /api/config/files` missing |
| **committeeApi** | 5/5 | ✅ Match (with param name differences noted) |
| **evaluatorApi** | 4/4 | ✅ Match |
| **causalApi** | 8/8 | ✅ Match |
| **Direct calls** | 5/4 | ⚠️ `GET /api/autonomous/:action` is a catch-all that may not match |

---

## 9. Risk Observations

1. **True Islands (6):** `GET/PUT /api/credentials`, `GET/PUT /api/risk-config`, `GET /api/config/files`, `GET /api/accounts/ledger` — frontend will get 404s.
2. **Duplicated Route:** `GET /api/security/events` registered in both `security.py` and `ecosystem.py` — undefined handler priority.
3. **Param Name Mismatches:** 9 endpoints use different param names (`:id` vs `{backtest_id}`, `{order_id}`, `{trade_id}`, `{name}`, `{tool_id}`, `{entry_id:path}`). These work if the client sends the correct key, but are a maintenance risk.
4. **133 Orphaned Routes:** ~64% of backend routes are never called by the frontend. Most are in deprecated/internal modules (options, sec_edgar, signal_generator, whatsapp, rl, ensemble, fred, personas).
5. **Root-Level Routes:** `GET /config/schema` and `GET /config/validate` are not under `/api` — likely intentional but should be documented.
6. **Double-Prefix Pattern:** 5 modules use double-prefix (intentional but confusing). New developers may add a third prefix layer accidentally.

---

## 10. Recommendations

| # | Action | Priority |
|---|--------|----------|
| 1 | **Add missing backend routes:** `GET/PUT /api/credentials`, `GET /api/config/files`, `GET /api/accounts/ledger` | High |
| 2 | **Fix `PUT /api/risk-config`** — backend only has `POST /api/risk-config/reset`; either add `PUT /api/risk-config` or update frontend | High |
| 3 | **Remove duplicate `GET /api/security/events`** from `ecosystem.py` — keep only in `security.py` | High |
| 4 | **Standardize param names** — use `:id` → `{id}` consistently (or `{order_id}`, `{trade_id}` everywhere) | Medium |
| 5 | **Move orphaned route modules** to a separate `internal/` or `admin/` prefix group if not intended for dashboard use | Medium |
| 6 | **Document the double-pattern** in `app.py` comments to prevent future confusion | Low |
| 7 | **Consider `/api/autonomous/:action`** — this catch-all may shadow specific routes like `/api/autonomous/status` | Low |
<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
