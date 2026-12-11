# API Gap Analysis — Dashboard vs Backend
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


**Generated:** 2026-09-05  
**Scope:** Next.js dashboard (`dashboard/src/`, port 3000) vs FastAPI backend (`quant_nanggroe/api/` + `qna.py`, port 8000)  
**Method:** Static extraction via `grep` / `rg` over `@router.*` and `/api/` string literals. No live HTTP probing.

---

## TL;DR

| Metric | Count |
|---|---|
| Dashboard `/api/` endpoint call sites (unique, normalized) | **95** |
| FastAPI registered routes (full mount-prefixed paths) | **~196** |
| Dashboard calls that have **NO** matching backend route (→ 404) | **3** |
| Backend routes the dashboard **never calls** (orphans) | **~170+** |
| Matching / aligned endpoints | **~92** |

**Verdict:** The dashboard is mostly aligned with the backend. Only **3 dashboard calls** will 404, and they are obvious low-effort fix candidates. The vast majority of the **~196 backend routes are orphans** (no dashboard surface), which is expected — many backends serve the CLI, the autonomous agent, and external consumers (webhooks, WhatsApp, Otto, SecEdgar, etc.) directly, not the dashboard.

---

## 1. Dashboard `/api/` Endpoints (95 unique, normalized)

Extracted from `dashboard/src/**/*.ts(x)`. Dynamic segments like `${id}`, `${symbol}`, `${channelId}`, `${toolId}`, `${name}`, `${ticket}`, `${collection}` are normalized to `{id}`, `{symbol}`, etc. Query strings (`?...`) stripped for matching.

### 1.1 Agents / Kill-switch (4)
| Endpoint | Caller |
|---|---|
| `POST /api/agents/run` | `lib/api-client.ts:209` |
| `GET  /api/agents/status` | `lib/api-client.ts:211`, `lib/store.ts:308` |
| `POST /api/agents/kill-switch/activate` | `lib/api-client.ts:213` |
| `POST /api/agents/kill-switch/reset` | `lib/api-client.ts:218` |
| `GET  /api/agents/kill-switch/status` | `lib/store.ts:471` |

### 1.2 Autonomous (7)
| Endpoint | Caller |
|---|---|
| `GET  /api/autonomous/status` | `app/autonomous/page.tsx:79` |
| `GET  /api/autonomous/self-awareness` | `app/autonomous/page.tsx:91` |
| `POST /api/autonomous/start` | `app/autonomous/page.tsx:102` |
| `POST /api/autonomous/stop` | `app/autonomous/page.tsx:124` |
| `POST /api/autonomous/{action}` (`evaluate`/`evolve`/`validate`/`reallocate`) | `app/autonomous/page.tsx:135` |
| `POST /api/autonomous/evaluate` | `app/pipeline/page.tsx:174` |

### 1.3 Backtest / Walk-forward / Tune / Evolution (8)
| Endpoint | Caller |
|---|---|
| `POST /api/backtest/run` | `lib/api-client.ts:226` |
| `GET  /api/backtest/result/{id}` | `lib/api-client.ts:228` |
| `GET  /api/backtest/strategies` | `lib/api-client.ts:230`, `app/strategies/page.tsx:54` |
| `GET  /api/backtest/engines` | `lib/api-client.ts:232` |
| `GET  /api/backtest/factors` | `lib/api-client.ts:234` |
| `POST /api/backtest/walk-forward` | `lib/api-client.ts:237` |
| `POST /api/backtest/walk-forward/batch` | `lib/api-client.ts:239` |
| `GET  /api/backtest/walk-forward/status` | `lib/api-client.ts:241` |
| `POST /api/backtest/tune` | `lib/api-client.ts:244` |
| `GET  /api/backtest/evolution/status` | `lib/api-client.ts:247`, `:782` |

### 1.4 Trading (11)
| Endpoint | Caller |
|---|---|
| `POST /api/trading/order` | `lib/api-client.ts:252` |
| `GET  /api/trading/positions` | `lib/api-client.ts:254`, `lib/store.ts:411` |
| `GET  /api/trading/orders` | `lib/api-client.ts:256` |
| `DELETE /api/trading/order/{id}` | `lib/api-client.ts:258` |
| `GET  /api/trading/exchanges` | `lib/api-client.ts:260` |
| `POST /api/trading/slice-order` | `lib/api-client.ts:265` |
| `GET  /api/trading/history` | `lib/api-client.ts:276` |
| `GET  /api/trading/history/{id}` | `lib/api-client.ts:279` |
| `GET  /api/trading/accounts` | `lib/api-client.ts:408` |
| `POST /api/trading/cycle` | (trading.py:477 — orphan from dashboard) |

### 1.5 Market (4)
| Endpoint | Caller |
|---|---|
| `GET  /api/market/price/{symbol}` | `lib/api-client.ts:284` |
| `GET  /api/market/sentiment` | `lib/api-client.ts:286` |
| `GET  /api/market/candles/{symbol}` | `lib/api-client.ts:288` |
| `GET  /api/market/signals` | `lib/api-client.ts:290` |
| `GET  /api/market/orderbook/{symbol}` | `lib/api-client.ts:292` |

### 1.6 Portfolio (4)
| Endpoint | Caller |
|---|---|
| `GET  /api/portfolio/summary` | `lib/api-client.ts:297`, `lib/store.ts:340`, `app/risk/page.tsx:87` |
| `GET  /api/portfolio/performance` | `lib/api-client.ts:299` |
| `GET  /api/portfolio/equity-curve` | `lib/api-client.ts:301` |
| `GET  /api/portfolio/risk` | `lib/api-client.ts:303`, `lib/store.ts:375`, `app/risk/page.tsx:73` |

### 1.7 Memory (5)
| Endpoint | Caller |
|---|---|
| `GET  /api/memory/search` | `lib/api-client.ts:309` |
| `POST /api/memory/store` | `lib/api-client.ts:312` |
| `GET  /api/memory/entry/{id}` | `lib/api-client.ts:314` |
| `DELETE /api/memory/entry/{id}` | `lib/api-client.ts:316` |

### 1.8 Colony (4)
| Endpoint | Caller |
|---|---|
| `GET  /api/colony/list` | `lib/api-client.ts:321` |
| `GET  /api/colony/{id}` | `lib/api-client.ts:323` |
| `POST /api/colony/create` | `lib/api-client.ts:325` |
| `POST /api/colony/{id}/run` | `lib/api-client.ts:327` |

### 1.9 Monitor (6)
| Endpoint | Caller |
|---|---|
| `GET  /api/monitor/summary` | `lib/api-client.ts:331` |
| `GET  /api/monitor/health` | `lib/api-client.ts:332` |
| `GET  /api/monitor/metrics` | `lib/api-client.ts:333` |
| `GET  /api/monitor/pnl` | `lib/api-client.ts:334` |
| `GET  /api/monitor/regime` | `lib/api-client.ts:335` |
| `GET  /api/monitor/risk` | `lib/api-client.ts:336` |

### 1.10 Channels (3)
| Endpoint | Caller |
|---|---|
| `GET  /api/channels/list` | `lib/api-client.ts:341` |
| `POST /api/channels/{channelId}/send` | `lib/api-client.ts:343` |
| `PUT  /api/channels/{channelId}/config` | `lib/api-client.ts:348` |

### 1.11 Security (2)
| Endpoint | Caller |
|---|---|
| `GET  /api/security/events` | `lib/api-client.ts:356` |
| `GET  /api/security/status` | `lib/api-client.ts:358` |

### 1.12 Tools (2)
| Endpoint | Caller |
|---|---|
| `GET  /api/tools/list` | `lib/api-client.ts:363` |
| `POST /api/tools/{toolId}/execute` | `lib/api-client.ts:365` |

### 1.13 Brokers (8)
| Endpoint | Caller |
|---|---|
| `GET  /api/brokers/` | `lib/api-client.ts:373` |
| `GET  /api/brokers/{name}/account` | `lib/api-client.ts:375` |
| `GET  /api/brokers/{name}/positions` | `lib/api-client.ts:377` |
| `GET  /api/brokers/{name}/portfolio` | `lib/api-client.ts:379` |
| `POST /api/brokers/{name}/order` | `lib/api-client.ts:381` |
| `POST /api/brokers/register` | `lib/api-client.ts:386` |
| `POST /api/brokers/{name}/modify` | `lib/api-client.ts:391` |
| `POST /api/brokers/{name}/close/{ticket}` | `lib/api-client.ts:396` |

### 1.14 Risk / Risk-Config (1 GET + multiple PUT)
| Endpoint | Caller |
|---|---|
| `GET  /api/risk-config` | `lib/api-client.ts:400`, `app/risk/page.tsx:80`, `app/settings/page.tsx:111` |
| `PUT  /api/risk-config` | `lib/api-client.ts:402`, `app/settings/page.tsx:157,462,492,511,548` |

### 1.15 Accounts (1)
| Endpoint | Caller |
|---|---|
| `GET  /api/accounts/ledger` | `lib/api-client.ts:410` |

### 1.16 Scheduler (4)
| Endpoint | Caller |
|---|---|
| `GET  /api/scheduler/status` | `lib/api-client.ts:415` |
| `POST /api/scheduler/start` | `lib/api-client.ts:417` |
| `POST /api/scheduler/stop` | `lib/api-client.ts:422` |
| `POST /api/scheduler/cycle` | `lib/api-client.ts:424` |

### 1.17 Strategies / Evolution (12)
| Endpoint | Caller |
|---|---|
| `POST /api/strategies/{id}/toggle` | `lib/api-client.ts:713` |
| `PUT  /api/strategies/{id}/params` | `lib/api-client.ts:715` |
| `GET  /api/strategies/{id}/performance` | `lib/api-client.ts:717` |
| `POST /api/strategies/compare` | `lib/api-client.ts:719` |
| `GET  /api/evolution/status` | `lib/api-client.ts:724`, `app/evolution/page.tsx:129` |
| `GET  /api/evolution/strategies` | `lib/api-client.ts:726`, `app/evolution/page.tsx:130` |
| `GET  /api/evolution/trades` | `lib/api-client.ts:728`, `app/evolution/page.tsx:131` |
| `GET  /api/evolution/config` | `lib/api-client.ts:730`, `app/evolution/page.tsx:132` |
| `POST /api/evolution/config?key=...&value=...` | `lib/api-client.ts:732`, `app/evolution/page.tsx:151` |

### 1.18 Credentials (2)
| Endpoint | Caller |
|---|---|
| `GET  /api/credentials` | `lib/api-client.ts:737`, `app/settings/page.tsx:103` |
| `PUT  /api/credentials` | `lib/api-client.ts:739`, `app/settings/page.tsx:138` |

### 1.19 Config Files (3)
| Endpoint | Caller |
|---|---|
| `GET  /api/config/files` | `lib/api-client.ts:751` |
| `GET  /api/config/files/{name}` | `lib/api-client.ts:753` |
| `PUT  /api/config/files/{name}` | `lib/api-client.ts:755` |

### 1.20 Council / Debate (5)
| Endpoint | Caller |
|---|---|
| `GET  /api/council/list` | `lib/api-client.ts:765` |
| `GET  /api/council/stats` | `lib/api-client.ts:767` |
| `GET  /api/council/{id}` | `lib/api-client.ts:769` |
| `POST /api/debate/new` | `lib/api-client.ts:771` |
| `POST /api/debate/weighted` | `lib/api-client.ts:773` |

### 1.21 Strategy Registry (2)
| Endpoint | Caller |
|---|---|
| `GET  /api/strategy/registry` | `lib/api-client.ts:778` |
| `GET  /api/strategy/registry/{name}` | `lib/api-client.ts:780` |

### 1.22 Pipeline (1)
| Endpoint | Caller |
|---|---|
| `GET  /api/pipeline/status` | `lib/api-client.ts:784`, `app/pipeline/page.tsx:161` |

### 1.23 Causal Engine (8)
| Endpoint | Caller |
|---|---|
| `GET  /api/causal/status` | `lib/api-client.ts:789` |
| `GET  /api/causal/cot` | `lib/api-client.ts:791` |
| `GET  /api/causal/msi` | `lib/api-client.ts:793` |
| `GET  /api/causal/smt/pairs` | `lib/api-client.ts:795` |
| `GET  /api/causal/thesis` | `lib/api-client.ts:797` |
| `GET  /api/causal/biases` | `lib/api-client.ts:799` |
| `GET  /api/causal/weather` | `lib/api-client.ts:801` |
| `GET  /api/causal/pipeline` | `lib/api-client.ts:803` |

### 1.24 Misc (8)
| Endpoint | Caller |
|---|---|
| `POST /api/assistant/chat` | `components/assistant/assistant-widget.tsx:117` |
| `POST /api/assistant/chat_llm` | `components/assistant/assistant-widget.tsx:113` |
| `GET  /api/qna-status` | `app/qna-status/page.tsx:52` |
| `GET  /api/vector/status` | `app/vector/page.tsx:20` |
| `GET  /api/notifications` | `app/notifications/page.tsx:56` |
| `GET  /api/candle-monitor?{params}` | `app/candle-monitor/page.tsx:94` |
| `GET  /api/trade-history?{params}` | `app/trading/history/page.tsx:66` |
| `GET  /api/export/trades?{params}` | `app/export/page.tsx:36,42` |
| `GET  /api/export/summary?{params}` | `app/export/page.tsx:74` |
| `GET  /api/export/awareness?{params}` | `app/export/page.tsx:78` |
| `GET  /api/export/allocation` | `app/strategies/page.tsx:44` |
| `POST /api/auth/token` | `lib/websocket.ts:88` |
| `WS   /api/ws/stream` | `lib/__tests__/websocket.test.ts:450` |

---

## 2. FastAPI Backend Routes (~196)

Total registered routes after applying mount-prefix concatenation from `app.py:355-449`.

| Domain | Prefix | File | # |
|---|---|---|---|
| Health / config | `/health`, `/config`, `/api/version`, `/metrics`, `/` (redirect) | `app.py:454,503,512,527,558` | 5 |
| Market | `/api/market/...` | `market.py:24,54,81,142,182,238,259,329` + `orderbook.py:74` | 9 |
| Trading | `/api/trading/...` | `trading.py` (18 routes) + `trade_history.py` (2) | 20 |
| Backtest | `/api/backtest/...` | `backtest.py` | 11 |
| Agents | `/api/agents/...` | `agents.py` | 5 |
| Autonomous | `/api/autonomous/...` | `autonomous.py` | 8 |
| Portfolio | `/api/portfolio/...` | `portfolio.py` | 5 |
| Memory | `/api/memory/...` | `memory.py` | 10 |
| Colony | `/api/colony/...` (router has no prefix; mounted with `/api`) | `colony.py` | 5 |
| Channels | `/api/channels/...` | `channels.py` | 3 |
| Security | `/api/security/...` (router has no prefix) | `security.py` | 2 |
| Tools | `/api/tools/...` (router has no prefix) | `tools.py` | 2 |
| Brokers | `/api/brokers/...` | `brokers.py` | 8 |
| Monitor | `/api/monitor/...` | `monitor.py` | 8 |
| Strategies | `/api/strategies/...` | `strategies.py` | 9 |
| Strategy | `/api/strategy/...` | `strategy.py` | 2 |
| Causal | `/api/causal/...` | `causal_engine.py` | 15 |
| Council | `/api/council/...` | `council.py` | 4 |
| Debate | `/api/debate/...` | `debate.py` | 4 |
| Evolution | `/api/evolution/...` | `evolution.py` | 5 |
| Analytics | `/api/analytics/...` | `analytics.py` | 3 |
| Ensemble | `/api/ensemble/...` | `ensemble.py` | 6 |
| RL | `/api/rl/...` | `rl.py` | 3 |
| Agentic | `/api/agentic/...` | `agentic.py` | 3 |
| FRED | `/api/fred/...` | `fred.py` | 3 |
| SecEdgar | `/api/sec/edgar/...` | `sec_edgar.py` | 6 |
| Signals | `/api/signals/...` | `signal_generator.py` | 4 |
| Personas | `/api/personas/...` | `personas.py` | 4 |
| Options | `/api/options/...` | `options.py` | 6 |
| WhatsApp | `/api/whatsapp/...` | `whatsapp.py` | 5 |
| WebSocket | `/api/ws/stream` | `ws.py:432` | 1 |
| Auth | `/api/auth/token` | `auth.py:24` | 1 |
| Pipeline | `/api/pipeline/...` | `pipeline_status.py:199,243` | 2 |
| QNA Status | `/api/qna-status` | `qna_status.py:14` | 1 |
| Ecosystem | `/api/...` (router no prefix) | `ecosystem.py` | 4 |
| Credentials | `/api/credentials/...` | `credentials.py` | 4 |
| Config | `/api/config/...` (router has `/config` prefix + `/api` mount) | `config.py` + `config_files.py` | 7 |
| Risk-Config | `/api/risk-config/...` (router has `/risk-config` prefix + `/api` mount) | `risk_config.py` | 4 |
| Export | `/api/export/...` | `export.py` | 5 |
| Vector | `/api/vector/...` | `vector.py` | 1 |
| Assistant | `/api/assistant/...` (router has `/assistant` prefix + `/api` mount) | `assistant.py` | 2 |
| Otto Proxy | `/api/otto/{full_path:path}` (catch-all) | `otto_proxy.py:7` | 1 (catch-all) |
| Data | `/api/data/...` | `_data.py` | 2 |
| Trading (extra) | `/api/accounts/...` | `trading.py:612,627` + `app.py:359,361` | 2 |
| **TOTAL** | | | **~196** |

---

## 3. ❌ GAPS — Dashboard calls with NO backend route (will 404)

After normalizing both sides and stripping query strings, **3 dashboard calls** have no matching backend handler:

| # | Dashboard Call | File:Line | Likely Cause |
|---|---|---|---|
| **G1** | `GET /api/candle-monitor?{params}` | `dashboard/src/app/candle-monitor/page.tsx:94` | No `candle-monitor` route exists in `quant_nanggroe/api/`. Closest: `market.py:259` (`/api/market/candles/{symbol}`) and `ws.py` for live stream. **Page will 404.** |
| **G2** | `GET /api/trade-history?{params}` | `dashboard/src/app/trading/history/page.tsx:66` | No top-level `trade-history` route. Backend exposes it as `/api/trading/history` (in `trade_history.py:220` AND `trading.py:267`). **Page will 404.** |
| **G3** | `GET /api/notifications` | `dashboard/src/app/notifications/page.tsx:56` | No `notifications` route anywhere in the backend. **Page will 404.** |

### Borderline (not strict 404s but worth flagging)
| Endpoint | Note |
|---|---|
| `GET /api/council/{id}` | Backend route is `/api/council/{decision_id}` (`council.py:75`) — matches under `{id}` normalization. ✓ |
| `GET /api/brokers/` (trailing slash) | Backend route is `brokers.py:77` `@router.get("/")` mounted at `/api/brokers` — full path `/api/brokers/`. ✓ |
| `POST /api/trading/cycle` | Defined at `trading.py:477` but the dashboard does not appear to call it. Orphan. |

### Why the three gaps exist
- `candle-monitor`: This is a **live WS dashboard** — the page is meant to subscribe to `/api/ws/stream` (websocket channel `candles`). The REST probe endpoint was never built; only the WS push channel exists. Ponytail: keep the WS-only design or stub a minimal `/api/candle-monitor` aggregator.
- `trade-history`: Typo / naming-drift. The backend author named it `trading/history`; the dashboard author duplicated the name to `trade-history`. Pick one and align.
- `notifications`: Likely aspirational. No backend handler and no feature in the autonomous loop emits to it. Either stub the page or remove it.

---

## 4. 🟢 BACKEND ROUTES THE DASHBOARD NEVER CALLS (orphans)

After matching, the following backend routes have **zero** dashboard callers. These are NOT bugs — most are intentional surfaces for the CLI, cron jobs, autonomous loop, WhatsApp bridge, webhooks, and external Otto proxy. Listed for completeness only.

### 4.1 Traded/strategy-related (likely orphan, may want UI for)
- `GET /api/portfolio/stress-test` — `portfolio.py:283`
- `GET /api/portfolio/equity-curve` — actually called by dashboard ✓
- `GET /api/trading/cycle` (POST) — `trading.py:477`
- `GET /api/trading/risk-check` (POST) — `trading.py:331`
- `GET /api/trading/orders` (orders list) — `trading.py:389`
- `GET /api/trading/purified/{start,status,cycle,trade,positions,close,trades}` — `trading.py:525-600`
- `GET /api/backtest/list` — `backtest.py:281`
- `GET /api/signals/{list,active}` and `POST /api/signals/{generate,batch-generate}` — `signal_generator.py`
- `GET /api/strategies/{name}/params` (PUT), `/api/strategies/backtest-results`, `/api/strategies/selector/strategies`, `/api/strategies/toggles`, `/api/strategies/{name}` (GET) — `strategies.py`

### 4.2 Causal / Council / Debate (full backend, partial dashboard coverage)
- `GET /api/causal/dcc/{status,correlation,pair}` (and `POST refresh`) — `causal_engine.py:185,206,217,233`
- `GET /api/causal/cme/{prices,returns}` — `causal_engine.py:259,271`
- `GET /api/causal/smt` (divergence) — `causal_engine.py:350` (dashboard calls `smt/pairs` only)
- `GET /api/council/query` — `council.py:55`
- `GET /api/council/{decision_id}` — covered ✓
- `GET /api/debate/{debate_id}` — `debate.py:71`
- `GET /api/personas/{list,types,{persona_id}}` and `POST /api/personas/{persona_id}/analyze` — `personas.py`
- `GET /api/agentic/{berkshire,consensus,agents}` — `agentic.py`

### 4.3 Ensemble / Analytics / RL (research/eval backends)
- All of `/api/ensemble/*` (6 routes) — `ensemble.py`
- All of `/api/analytics/*` (3 routes) — `analytics.py`
- All of `/api/rl/*` (3 routes) — `rl.py`

### 4.4 Options / WhatsApp / SecEdgar / FRED (external surfaces)
- All `/api/options/*` (6) — `options.py`
- All `/api/whatsapp/*` (5) — `whatsapp.py` (Telegram/WhatsApp bridge)
- All `/api/sec/edgar/*` (6) — `sec_edgar.py` (SEC filings)
- All `/api/fred/*` (3) — `fred.py` (FRED macro data)

### 4.5 Ecosystem / Config / Auth
- All `/api/ecosystem/*` (`status`, `overview`, `exchange/list`, `security/events`) — `ecosystem.py:21,58,100,123`. Note: dashboard calls `security/events` via `/api/security/events` (security.py), so the ecosystem duplicate is genuinely orphan.
- `GET /api/auth/token` — used by `lib/websocket.ts:88` for the WS handshake ✓
- `/api/config/...` (config + config_files) — covered by configFilesApi ✓
- `/api/credentials/...` (test, apply) — partial: GET/PUT covered, `test/{kind}/{id}` and `apply` are orphan — `credentials.py:144,166`
- `/api/export/scorecard` — orphan (`export.py:303`); dashboard calls `trades/summary/awareness/allocation` ✓
- `/api/vector/...` (only one route) — covered by `app/vector/page.tsx` ✓

### 4.6 Pipeline (large, mostly orphan)
- `GET /api/pipeline/status/{component_id}` — `pipeline_status.py:243`. Top-level `status` ✓
- `GET /api/strategy/registry` ✓ / `GET /api/strategy/registry/{name}` ✓ (covered)
- `GET /api/data/{name}` (datasets) — orphan — `_data.py:250`
- `GET /api/data` (list) — orphan — `_data.py:241`

### 4.7 Risk-Config (extra orphan)
- `GET /api/risk-config/effective` — `risk_config.py:307`
- `POST /api/risk-config/reset` — `risk_config.py:312`
(Dashboard only GETs and PUTs the bare `/api/risk-config`.)

### 4.8 Otto Proxy
- `ANY /api/otto/{full_path:path}` — `otto_proxy.py:7`. Catch-all, intentionally orphan from dashboard.

### 4.9 Top-level
- `/health` (used by `monitor.py` indirectly, no direct dashboard call), `/config` (redirect only), `/api/version` (no caller), `/metrics` (Prometheus scrape), `/` (redirect to Next.js UI), `/trigger-error` (gated dev-only).

**Total orphan count: ~170+ routes.** Most are by design (CLI / cron / WS / external). Of those, the following would benefit from dashboard surface (P2 candidates — not required, but nice-to-have):

1. `/api/trading/orders` (currently only `positions` and `history` are surfaced)
2. `/api/portfolio/stress-test`
3. `/api/strategies/toggles` (bulk enable/disable)
4. `/api/evolution/strategies` + `/api/evolution/trades` (these ARE called by the dashboard, but with query params; verify pagination/filter params match backend)
5. `/api/credentials/apply` (force-reload after PUT)
6. `/api/risk-config/effective` (resolves per-symbol + per-regime layers)

---

## 5. Summary & Recommendations (P0 / P1 / P2)

| Priority | Action | Affected Endpoint |
|---|---|---|
| **P0** | Add a stub `/api/candle-monitor` handler, OR redirect the page to the WS-only flow. Currently the page always 404s. | `app.py` (new) or `candle-monitor/page.tsx:94` |
| **P0** | Rename `trading/history/page.tsx` calls from `/api/trade-history` → `/api/trading/history`, OR alias the backend route. Currently 404s. | `trading/history/page.tsx:66` |
| **P0** | Either build `/api/notifications` (preferred — many ops needs this) or remove the page. Currently 404s. | `notifications/page.tsx:56` |
| **P1** | Add `GET /api/council/{id}` to dashboard `committeeApi.getDecision` (already wired in `api-client.ts:769` but the page using it is TBD). | n/a |
| **P1** | Confirm the `qna_status` route at `qna_status.py:14` returns the contract the page expects (`qna-status/page.tsx:52`). Currently works at the route level — only the response shape needs verification. | both |
| **P2** | Surface the P2 candidates from §4.9 in the dashboard when product asks. | TBD |
| **P2** | Many `/api/...` orphan routes serve CLI / cron / WS — keep as-is. Documented for traceability. | n/a |

---

## 6. Methodology Notes

- **Extraction method:** `grep` and `rg` over dashboard `*.ts(x)` files and backend `quant_nanggroe/api/routes/*.py` + `app.py`. The existing `ep_audit.py` produces a 95-endpoint flat list — this report adds the prefix-aware backend inventory and per-endpoint call-site references.
- **Normalization:** `${id}`/`${symbol}`/`${name}`/`${channelId}`/`${toolId}`/`${ticket}`/`{action}` collapsed to `{id}`/`{symbol}` etc. Query strings stripped. Trailing slashes folded.
- **Mount-prefix resolution:** Read each router's `APIRouter(prefix=...)` and the `app.include_router(..., prefix=...)` at `app.py:355-449`. Where the router declares its own prefix AND the include adds another (`/api` + `/config` → `/api/config`), both are concatenated.
- **Special cases:**
  - `otto_proxy.api_route("/{full_path:path}", methods=[...])` — catch-all, treated as one route.
  - `ws.py:432` `@router.websocket("/stream")` — counted as 1 WebSocket route.
  - The dashboard `lib/websocket.ts:88` posts to `/api/auth/token` only to obtain a WS token; not a 24/7 call but valid.
- **Caveats:**
  - The existing `ep_audit.py` was referenced but not run. The 95-endpoint count was reconstructed manually.
  - Dynamic segments with regex constraints (e.g. `entry_id:path`) are matched as plain `{id}`.
  - No live HTTP probing was done; this is a static analysis only.

---

**END OF REPORT**

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
