> **TIER 5 — measured UI inventory.** Describes the operator surface at the stated commit. It is not a readiness or capital claim. Backend truth is `TRUTH.md`; policy is `CANONICAL.md`.

# UI surface map (2026-12-06)

**Completeness rule:** every operation in the backend OpenAPI schema must be reachable from the dashboard. Dedicated pages are the primary surface for operator workflows; `API Explorer` is the structural fallback for any route without (or ahead of) a bespoke page. A route that is unreachable from the UI is a defect, not an accepted gap.

## Surfaces

| Surface | Route | Backs onto | Purpose |
|---|---|---|---|
| Settings center | `/config` | `/api/credentials`, `/api/risk-config`, `/api/config`, `/api/config/validate`, `/api/health`, `/api/market/price/{symbol}` | Every editable setting: keys, brokers, exchanges, LLM provider, Telegram bridge, risk config, appearance, probes, config validation |
| Raw config editor | `/config/files` | `/api/config/files` | YAML/JSON files with explicit redaction and schema warnings; not a second settings model |
| Logs & Activity | `/logs` | WS `/api/ws/stream` via `/api/auth/token`, `GET /api/logs`, `POST /api/logs/export` | Live subscription events plus backend tail, severity filter, export-today status |
| Runtime probes | `/runtime` | `GET /api/system/health`, `/api/system/ready`, `/api/system/live`, `/api/system/metrics` | Per-component health with remediation, readiness checks, liveness, raw Prometheus text |
| API Explorer | `/api-explorer` | `/openapi.json` | Every method/path in the live schema; path/query/body inputs; mutating methods flagged amber. Read-only schema routes such as `/api/config/schema` are reachable here |
| Telegram bridge | `/channels` + `/config` | `GET /api/channels/telegram/bridge`, `POST /api/channels/telegram/bridge/restart`, `PUT /api/credentials` | Bot status, delivery log, masked token save/restart; read-only command parity |
| Channels | `/channels` | `/api/channels` | Channel inventory and bridge controls |

`/settings` is a permanent redirect to `/config` (`dashboard/next.config.ts`). The old settings page was deleted; references in `plan/qna_plan.json` were repointed in the same change.

## Reachability

- `/openapi.json` is public (`dashboard/src/proxy.ts` matcher); executing a mutating request still requires backend auth.
- `API Explorer` reads the schema at runtime, so it covers routes added after this document without a UI change.
- Dedicated pages claim only what they render. Empty (`[]`/200) and unavailable (503/error) remain distinct; the UI does not turn an unknown into zero.
- `/api/system/symbols` (MT5 terminal attach) and `/api/system/guardian` (network probes, ~60 s) are intentionally **API-Explorer-only**: invoking them from a page load would create a hidden broker/agent side effect. `/api/system/doctor` remains on `/monitor`.
- Options, causal, colony, and RL routes that are not implemented are labelled unavailable in their pages; they are not presented as working.

## Verification (recorded 2026-12-06)

| Check | Command | Result |
|---|---|---|
| ESLint | `cd dashboard && npx eslint src` | 0 errors |
| Typecheck | `cd dashboard && npx tsc --noEmit` | exit 0 |
| Dashboard tests | `cd dashboard && npx vitest run` | 53 files, 497 passed |
| Build | `cd dashboard && npx next build` | exit 0 |
| Schema count | `GET /openapi.json` through dashboard | 210 paths, 220 operations |
| Logs tail | `GET /api/logs?limit=3` + `/logs` in browser | 200; real timestamped lines rendered |
| Config validation | `Validate config` on `/config` | VALID, served by `GET /api/config/validate` |
| Log export | `Export today` on `/logs` | `already exported recently` (server-side archive) |
| Live stream | `/logs` in browser | subscription confirmed · portfolio, regime, candles, risk |

## Boundaries

- The dashboard cannot place an order, change permissions, clear a kill switch, or authorize capital outside the sanctioned gateway and role checks.
- The Telegram bridge forwards read-only commands and refuses trade verbs; it is not an execution surface.
- A rendered page or green lint is not end-to-end readiness. Capital remains **NO-GO**.
