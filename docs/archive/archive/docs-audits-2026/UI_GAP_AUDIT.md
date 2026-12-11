ARCHIVED 2026-11-24 — superseded by dashboard/UI_ROADMAP.md

# Dashboard ↔ backend gap audit — measured 2026-10-01

## RETRACTION FIRST

**The original finding — "three dashboard pages call endpoints that do not
exist" — is WRONG and is retracted.** It is recorded at the bottom rather than
deleted, because the error is the reusable lesson.

The short version: the dashboard does **not** call FastAPI directly. It calls
**Next.js route handlers** under `dashboard/src/app/api/*/route.ts`. Three of
them exist, and because they are not FastAPI routes they never appear in
`app.routes` — which is the only table the audit consulted.

Verified in a real browser against the dev server; all three render real data:

```
/notifications   -> Total 9 | Trades 0 Signals 7 Alerts 0
                    live rows: USDCAD H4 BUY 100%, USDJPY H4 HOLD 50%, ...
/candle-monitor  -> Total Events 9 Symbols 0 Uptime 1m 54.4s
                    D1 6 events, H4 3 events
/trading/history -> HTTP 500, and the page says so CORRECTLY:
                    "Trade history could not be read, so every figure below is
                     unmeasured. An empty history and an unreadable one are not
                     the same state." Every figure renders an em-dash.
```

`/trading/history`'s 500 is the **backend** rejecting the proxy's key — the
handler forwards `r.status` verbatim. The page handling it this way is correct
behaviour, not a defect.

## What the handlers actually do

| UI call | Next.js handler | Implementation |
|---|---|---|
| `/api/notifications` | `app/api/notifications/route.ts` | reads `data/notifications.json` (2,192 B, exists) |
| `/api/candle-monitor` | `app/api/candle-monitor/route.ts` | reads `data/candle_scheduler_state.json` (2,025 B, exists) |
| `/api/trade-history` | `app/api/trade-history/route.ts` | proxies to `${API_BASE}/api/trading/history` |

## The real (smaller) finding

Not "dead endpoints" — **a freshness-labelling gap.** Two of the three handlers
read **local files**, not the live backend. They display whatever was last
written to disk. If the daemon stops, the page still renders, still looks
current, and is stale.

The honest fix is to show the file's age or mtime alongside the data, so
"current" is never implied for a snapshot. That is a much smaller claim than
"three pages are permanently broken," and it is the one worth acting on.

## Endpoint matching — the part that was right

128 distinct `/api` paths extracted from `dashboard/src/**`, canonicalized on
both sides (query strings stripped, `{param}` and `${expr}` collapsed).

```
distinct /api calls       : 128
```

A naive string compare flags 14 endpoints as missing and **every one exists** —
`{entry_id:path}`, `{channel_id}`, `{tool_id}`, `{trade_id}` all resolve once
both sides are canonicalized. The canonicalization table:

| Endpoint as written | Real handler/target |
|---|---|
| `/api/market/price/${x}` | `/api/market/price/{symbol}` |
| `/api/market/ticks/${x}` | `/api/market/ticks/{symbol}` |
| `/api/memory/entry/${id}` | `/api/memory/entry/{entry_id:path}` |
| `/api/channels/${id}/config` | `/api/channels/{channel_id}/config` |
| `/api/tools/${id}/execute` | `/api/tools/{tool_id}/execute` |
| `/api/trading/history/${id}` | `/api/trading/history/{trade_id}` |
| `/api/strategies/${id}` | `/api/strategies/list`, `/toggles`, … |
| `/api/strategy/registry/${name}` | `/api/strategy/registry/{name}` |
| `/api/autonomous/${action}` | `/api/autonomous/{start,stop,evaluate,…}` |
| `/api/brokers/${name}/…` | `/api/brokers/{name}/…` |

`/api/test` appears only in `lib/__tests__/api-client.test.ts` as a retry and
rate-limit fixture path. Not a product call.

## Separately verified

`/api/trade-history` was also a genuine **path typo** — the page called it while
a Next.js handler of that name already proxied correctly. That was fixed in
`83683dda`. The handler was never missing; the page was calling the right thing.
This correction does not undo that commit, which is harmless and correct, but it
does mean the fix was made against a false premise and the commit message
overstates the severity. Recorded rather than quietly amended.

## The lesson

On a two-hop frontend, **"no backend route" is not the same claim as "no
implementation."** I asserted the first and it did not license the second.

The corroborating detail: I never checked `dashboard/src/app/api/` at all. The
extractor found the *strings*; the validator only ever consulted FastAPI's route
table. Both halves of the check were individually correct and jointly
insufficient.

---

## Original (retracted) section, preserved for the record

The first version of this doc reported:

```
dashboard pages           : 29
distinct /api calls       : 128
RESOLVE to a mounted route: 125
DEAD (no route)           : 3
```

with "three pages permanently broken, confirmed HTTP 404". The 404s were real —
they were genuine FastAPI responses — but **404 from FastAPI did not mean 404
from the browser.** The dashboard never reached FastAPI for those three paths;
it reached its own handler. The verification step was real and the conclusion
drawn from it was wrong.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
