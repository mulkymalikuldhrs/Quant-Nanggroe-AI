# QNA Dashboard — Frontend/Backend API Contract + Mock/Data-Source Forensic Audit — v8.0.22 CANONICAL SSOT
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


> **SSOT:** `CANONICAL.md` v8.1.4 — BAL $1,445, weekly 0 WIB, probe 0/32, CPCV 207, launch.bat 1, manager.py WIB

**Scope:** `dashboard/` (Next.js 16, `src/app/**/*.tsx`, 27 page routes + 10 `route.ts` handlers)
**Method:** Static analysis only (grep + parse). Backend route table dumped via `app.openapi()` (212 routes). No build run.
**Date:** 2026-08-26

---

## 1. EXECUTIVE SUMMARY

The prior hypotheses are **largely refuted** — this is NOT a mock-data problem:

- **NO `@/lib/mock-data` import anywhere.** `grep -rln 'mock-data' src/app` → 0 files. There is no central mock module.
- **`api-client.ts` has NO mock fallback.** On any non-OK response it throws `ApiError` (api-client.ts:127). It never substitutes synthetic data.
- **`Math.random` appears ONLY in comments.** `factors/page.tsx:16` ("deterministic values (no Math.random)") and `trading/page.tsx:180` ("Previously these were Math.random() fabricated — hedge-fund integrity violation"). The fabrication was removed.
- **NO `/api/v1` usage anywhere** → the lesson-31 `/api/v1` vs `/api` silent-404-to-mock failure mode **does not apply here**. Frontend calls `/api/...`, backend mounts `/api/...`.

**What the architecture actually is (the real finding):**
`api-client.ts:1` → `API_BASE = process.env.NEXT_PUBLIC_API_URL || ""`. With empty `API_BASE`, all `/api/*` calls are relative and **Next.js rewrites proxy them to the FastAPI backend** (`next.config.ts:13` → `http://localhost:8000/api/:path*`).
**BUT** 10 Next.js `route.ts` handlers in `src/app/api/*` **override** specific `/api/*` paths (route handlers win over rewrites). These handlers do **not** mock — they read **real local engine state files** or spawn **real Python introspection**. So data is real, but via a **DUAL DATA PATH** (backend proxy + local-file/subprocess), which creates contract divergence and environment fragility.

**Genuine contract bugs found:** memory double-prefix 404, brokers ledger path 404, 3 missing strategy endpoints.

---

## 2. TIER CLASSIFICATION (lesson 0.5)

| Tier | Verdict | Evidence |
|------|---------|----------|
| REAL API (api-client/fetch) | **27/27 pages** | every page imports `@/lib/api-client` and/or `fetch('/api/...')` |
| CENTRAL MOCK (`@/lib/mock-data`) | **0** | no such file; 0 imports |
| INLINE MOCK (hardcoded/Math.random) | **0** | Math.random only in comments; factors deterministic |
| SIMULATED (setInterval+Math.random live ticker) | **0 data** | only `backtest/page.tsx:85` cosmetic progress bar (`prev+2` every 60ms) — UI only, not data |

**Effective sub-tiers for the REAL-API pages:**
- **BACKEND-PROXY** — request proxied through Next rewrite to FastAPI backend.
- **LOCAL-HANDLER** — request intercepted by a `route.ts` that reads local files / runs Python subprocess (real data, bypasses backend API).
- **MIXED** — page uses both.

---

## 3. PER-PAGE REPORT (27 pages)

Legend: ✅ backend route exists (proxy) · 🗂 local-handler (Next route, real data) · ❌ MISMATCH/404 · ⚠️ fragile

| # | Page | Tier | Data path | Backend endpoint status | Functional | Prio |
|---|------|------|-----------|------------------------|-----------|------|
| 1 | `app/page.tsx` | REAL | BACKEND | ✅ /api/brokers/, /market/sentiment, /scheduler/* (+store: /agents/status, /portfolio/*) | OK (needs backend) | low |
| 2 | `agents/page.tsx` | REAL | BACKEND | ✅ /api/agents/run, /agents/status | OK | low |
| 3 | `autonomous/page.tsx` | REAL | BACKEND | ✅ /api/autonomous/{status,self-awareness,start,stop,evaluate,evolve,validate,reallocate} | OK | low |
| 4 | `backtest/page.tsx` | REAL | MIXED | 🗂 /api/backtest/engines, /strategies (subprocess); ✅ /backtest/run,/result,/tune,/walk-forward | OK* (engines/strategies fragile on Win) | med |
| 5 | `brokers/page.tsx` | REAL | MIXED | ✅ /api/brokers/, /{name}/account, /positions; ❌ /api/accounts/ledger (backend=/api/trading/accounts/ledger) | ledger 404 (silently optional) | med |
| 6 | `candle-monitor/page.tsx` | REAL | LOCAL | 🗂 /api/candle-monitor → reads `data/candle_scheduler_state.json` | OK if daemon file present | med |
| 7 | `channels/page.tsx` | REAL | BACKEND | ✅ /api/channels/list | OK | low |
| 8 | `colony/page.tsx` | REAL | BACKEND | ✅ /api/colony/list, /agents/status | OK | low |
| 9 | `config/page.tsx` | REAL | BACKEND | ✅ /api/config/files, /files/{name} | OK | low |
| 10 | `evolution/page.tsx` | REAL | BACKEND | ✅ /api/evolution/{status,strategies,trades,config} | OK | low |
| 11 | `export/page.tsx` | REAL | BACKEND | ✅ /api/export/{summary,awareness,trades} | OK | low |
| 12 | `factors/page.tsx` | REAL | BACKEND | ✅ /api/backtest/factors | OK (deterministic) | low |
| 13 | `market/page.tsx` | REAL | BACKEND | ✅ /api/market/{candles, sentiment, signals} | OK | low |
| 14 | `memory/page.tsx` | REAL | BACKEND** | ❌ /api/memory/search & /store → backend is `/api/memory/memory/*` (double prefix) | **BROKEN 404** | **HIGH** |
| 15 | `notifications/page.tsx` | REAL | LOCAL | 🗂 /api/notifications → `data/notifications.json` | OK if daemon file present | med |
| 16 | `orderflow/page.tsx` | NONE | STATIC | no API; renders `OrderFlowMap` component only | visual only (verify intent) | low |
| 17 | `pipeline/page.tsx` | REAL | BACKEND | ✅ /api/pipeline/status | OK | low |
| 18 | `portfolio/page.tsx` | REAL | BACKEND | ✅ /api/portfolio/{summary,performance,risk,equity-curve}, /brokers/ | OK | low |
| 19 | `qna-status/page.tsx` | REAL | LOCAL | 🗂 /api/qna-status → `kill_switch_state.json`+docs (shadows backend /api/qna-status) | OK if files present | med |
| 20 | `risk/page.tsx` | REAL | BACKEND | ✅ /api/portfolio/risk | OK | low |
| 21 | `security/page.tsx` | REAL | BACKEND | ✅ /api/security/{events,status} | OK | low |
| 22 | `settings/page.tsx` | REAL | BACKEND | ✅ /api/credentials | OK | low |
| 23 | `strategies/page.tsx` | REAL | MIXED | ✅ /strategies/{id}/toggle; ❌ /{id}/params, /{id}/performance, /compare (no backend routes) | **3 actions 404** | **HIGH** |
| 24 | `tools/page.tsx` | REAL | BACKEND | ✅ /api/tools/list, /{id}/execute | OK | low |
| 25 | `trading/page.tsx` | REAL | BACKEND | ✅ /api/brokers/*, /market/price, /trading/positions | OK | low |
| 26 | `trading/history/page.tsx` | REAL | LOCAL | 🗂 /api/trade-history → Python subprocess `get_trade_history()` (hardcoded `C:\Python314\python.exe`) | OK* (Win-python only) | med |
| 27 | `walkforward/page.tsx` | REAL | MIXED | 🗂 /api/backtest/strategies; ✅ /backtest/walk-forward(+/batch,/status) | OK* | med |

\* works only under specific environment (Python on PATH / specific path).

**Note on page count:** 27 `page.tsx` found; AGENTS.md claims "36 pages". Discrepancy is stale docs (likely counts the 10 `route.ts` handlers + layout, or old route set).

---

## 4. THE 10 NEXT.JS ROUTE HANDLERS (the intercepting layer)

All confirmed REAL (no mock) — they read real engine state or run real Python:

| Handler | Source of data | Type |
|---------|----------------|------|
| `/api/backtest/engines` | `execSync` Python introspection (StrategyEvolver etc.) | LOCAL-SUBPROCESS |
| `/api/backtest/strategies` | `execSync` Python `StrategyRegistry` + `data/strategy_audit.json` | LOCAL-SUBPROCESS |
| `/api/candle-monitor` | `data/candle_scheduler_state.json` | LOCAL-FILE |
| `/api/notifications` | `data/notifications.json` | LOCAL-FILE |
| `/api/qna-status` | `kill_switch_state.json` + env + `docs/*.md` | LOCAL-FILE |
| `/api/trade-history` | `execFileSync` Python `get_trade_history()` (hardcoded `C:\Python314\python.exe`) | LOCAL-SUBPROCESS |
| `/api/crypto-pulse` | `../data/crypto/crypto_pulse.json` | LOCAL-FILE (or 503) |
| `/api/cot-data` | `../data/cot/cot_data.json` | LOCAL-FILE (or 503) |
| `/api/macro-pulse` | `../data/macro/...` | LOCAL-FILE (or 503) |
| `/api/news-scan` | `../data/news/...` | LOCAL-FILE (or 503) |

**ORPHANED (dead code):** `cot-data`, `crypto-pulse`, `macro-pulse`, `news-scan` are only referenced by `src/components/tradebobby-panels.tsx`, which is **not imported by any page** (grep → 0 importers). These 4 handlers + the component are orphaned.

---

## 5. CONTRACT ALIGNMENT (lesson 9/31) — DEFINITIVE MISMATCHES

Backend route table (212 routes) vs frontend calls. Real bugs:

1. **MEMORY (HIGH)** — `memory.py:31` `APIRouter(prefix="/memory")` + `app.py:371` `include_router(memory.router, prefix="/api/memory")` ⇒ effective `/api/memory/memory/*`. Frontend (`memoryApi`, api-client.ts:311-320) calls `/api/memory/search`, `/api/memory/store`, `/api/memory/entry/{id}`. → **404**. Breaks `memory/page.tsx` (search line 23, store line 105/108).
2. **BROKERS LEDGER (MED)** — `brokersApi.ledger()` (api-client.ts:397) → `/api/accounts/ledger`. Backend exposes `/api/trading/accounts/ledger` (app.py). → **404** (page swallows it as "optional", shows 0).
3. **STRATEGIES (HIGH)** — `strategiesApi.updateParams`→`/api/strategies/{id}/params`, `.performance`→`/api/strategies/{id}/performance`, `.compare`→`/api/strategies/compare` (api-client.ts:701-707). Backend has only `/api/strategies/{name}`, `/{name}/toggle`, `/list`, `/backtest-results`, `/selector/strategies`, `/toggles`. → **3× 404** on `strategies/page.tsx` (lines 85, 93, 103).
4. **SHADOWING (MED)** — `/api/backtest/engines`, `/api/backtest/strategies`, `/api/qna-status` exist in BOTH backend and a Next handler. The Next handler **wins** (route precedence), so the backend versions are unreachable through the dashboard and return divergent (subprocess/file) data.
5. **PATH DIVERGENCE (MED)** — `trading/history` page calls `/api/trade-history` (Next subprocess handler) while backend exposes `/api/trading/history`. The backend route is never used by the UI; the UI uses a Windows-hardcoded-path subprocess instead.
6. **`/api/v1` mismatch (lesson 31): NOT PRESENT.** Zero `/api/v1` strings in dashboard. Refuted.

---

## 6. CROSS-CUTTING ISSUES

- **Dual data path / API contract divergence:** 7 frontend endpoint groups are served by Next handlers that bypass the backend REST API, reading local files or spawning Python. This duplicates/overshadows backend routes and makes "what the dashboard shows" depend on the daemon having written local files in the dashboard's `cwd`.
- **Environment fragility:** handlers use `process.cwd()`-relative paths (`..`, `../..`, `data/...`). If the dashboard isn't launched from the repo root, paths resolve wrong → empty/503. `/api/trade-history` hardcodes `C:\Python314\python.exe` (Windows-only). `/api/backtest/engines|strategies` default to `python3` (absent on Windows where it is `python`).
- **Silent-empty risk:** local-file handlers return `[]`/empty when the daemon file is missing (no "daemon not running" signal). A page can render a convincing empty dashboard that the user may mistake for live-zero data.
- **Orphaned code:** 4 pulse handlers + `tradebobby-panels.tsx` are dead (no importer).
- **`orderflow/page.tsx` has zero data wiring** — purely a `OrderFlowMap` visualization; confirm whether live order-flow (backend has `/api/market/orderbook`, `/api/orderbook`) was intended.

---

## 7. TOP-10 PRIORITY FIX LIST

1. **[HIGH] Memory double-prefix** — change `app.py:371` `include_router(memory.router, prefix="/api/memory")` → `prefix="/api"` (router already carries `/memory`), OR drop the router's own prefix. Unblocks `memory/page.tsx`.
2. **[HIGH] Brokers ledger path** — align `api-client.ts:397` `/api/accounts/ledger` ↔ backend `/api/trading/accounts/ledger` (rename one side).
3. **[HIGH] Missing strategy endpoints** — add backend `/api/strategies/{name}/params` (PUT), `/performance`, `/compare` (POST), OR remove the three calls from `strategiesApi` (api-client.ts:701-707) and `strategies/page.tsx:85,93,103`.
4. **[MED] Resolve Next-handler/backend shadowing** for `/api/backtest/engines`, `/api/backtest/strategies`, `/api/qna-status`: pick ONE source (prefer backend proxy; delete the subprocess/file handlers) to remove divergence.
5. **[MED] Remove or wire orphaned code** — delete `tradebobby-panels.tsx` + Next handlers `cot-data`, `crypto-pulse`, `macro-pulse`, `news-scan`, or mount the component in a page.
6. **[MED] De-Windows-ify `/api/trade-history`** — replace hardcoded `C:\Python314\python.exe` with env-configurable python + robust path; or reroute the page to backend `/api/trading/history`.
7. **[MED] Python launcher default** — `/api/backtest/engines|strategies` default `python3`; use `process.env.QNA_PYTHON || "python"` consistently (already read for the var but default is `python3`).
8. **[LOW] Surface "daemon not running"** in local-file handlers instead of returning empty arrays, so empty ≠ live-zero.
9. **[LOW] `orderflow/page.tsx`** — confirm static intent; if live data expected, wire to `/api/market/orderbook` or `/api/orderbook`.
10. **[LOW] Add a contract test (CI)** — script that loads `api-client.ts` endpoint constants and diffs them against `app.openapi()` paths; would have auto-caught items 1–3.

---

## 8. FILE:LINE EVIDENCE INDEX

- `dashboard/src/lib/api-client.ts:1` — `API_BASE = process.env.NEXT_PUBLIC_API_URL || ""` (relative → rewrite proxy).
- `dashboard/src/lib/api-client.ts:127` — throws `ApiError` (no mock fallback).
- `dashboard/next.config.ts:13` — `/api/:path*` rewrite → backend `:8000`.
- `dashboard/src/app/api/backtest/engines/route.ts:32` — `execSync` Python introspection.
- `dashboard/src/app/api/backtest/strategies/route.ts:52` — `execSync` StrategyRegistry.
- `dashboard/src/app/api/candle-monitor/route.ts:30` — reads `data/candle_scheduler_state.json`.
- `dashboard/src/app/api/notifications/route.ts:29` — reads `data/notifications.json`.
- `dashboard/src/app/api/qna-status/route.ts:6-11` — reads `kill_switch_state.json` + docs.
- `dashboard/src/app/api/trade-history/route.ts:7` — hardcoded `C:\Python314\python.exe`.
- `dashboard/src/app/api/{crypto-pulse,cot-data,macro-pulse,news-scan}/route.ts` — read daemon JSON or 503.
- `quant_nanggroe/api/app.py:371` — `include_router(memory.router, prefix="/api/memory")` (double `/memory`).
- `quant_nanggroe/api/routes/memory.py:31` — `APIRouter(prefix="/memory")`.
- `dashboard/src/lib/api-client.ts:397` — `/api/accounts/ledger` (mismatch).
- `dashboard/src/lib/api-client.ts:701-707` — strategy `/params`, `/performance`, `/compare` (no backend).

---

> **SSOT:** `CANONICAL.md` v8.1.4 — BAL $1,445, weekly 0 WIB, probe 0/32, CPCV 207, launch.bat 1, manager.py WIB

---

> **SSOT:** `CANONICAL.md` v8.1.4 — BAL $1,445, weekly 0 WIB, probe 0/32, CPCV 207, vector 6 modul live, risk per-symbol

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
