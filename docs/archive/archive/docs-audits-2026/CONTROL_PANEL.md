ARCHIVED 2026-11-24 — superseded by dashboard/UI_ROADMAP.md

⚠️ TIER 5 — read hearsay; CANONICAL.md is authoritative

# Control Panel — Implementation & Verification Record

**Date:** 2026-09-27
**Commits:** `12a635b9` (feature), `1a61a326` (websocket auth fix)
**Route:** `/control`

---

## What it is

An **additive** control-panel surface. It does not replace or wrap any existing
page — all 35 pre-existing routes are untouched and verified rendering.

The dashboard is ~24k LOC across 35 working routes feeding a live MT5 account,
so replacing them wholesale was judged too destructive. The design language it
uses already existed but was never applied (see below).

## Files

| File | Role |
|------|------|
| `dashboard/src/components/control/EventStream.tsx` | Live feed, reuses `lib/websocket.ts` (no second socket) |
| `dashboard/src/components/control/CommandBar.tsx` | Read-only command surface |
| `dashboard/src/app/control/page.tsx` | Panel + positions + command bar |

## Why it is not a rewrite

`dashboard/src/components/bloomberg/terminal.css` defines
`.bbg-panel` / `.bbg-header` / `.bbg-cell` / `.bbg-grid` / `.bbg-key`.
Before this work those **five classes were used zero times** anywhere in `src`
(only `.bbg` itself was applied, at `app-layout.tsx:11`). The terminal
aesthetic was one class deep: correct background, generic cards underneath.

The real gap was an **unapplied design system**, not an absent one.

## Safety model — read-only by design

`CommandBar` refuses `buy · sell · close · order · kill · reset · start · stop ·
deploy`. Live execution remains on the explicit broker path behind the backend
risk gate. Verified by real mouse input against a real browser:

```
help          -> full help text
buy EURUSD    -> refused: 'buy' mutates live state
sell GBPUSD   -> refused: 'sell' mutates live state
close 12345   -> refused: 'close' mutates live state
kill          -> refused: 'kill' mutates live state
bogusverb     -> unknown verb — try 'help'
status        -> {"agents": [], "active": false, "kill_switch_active": false, ...}
> ⛔ **2026-10-16 CORRECTION:** `kill_switch_active` is `false`, not `true`.
> Canonical `data/kill_switch_state.json`: `{"level":0, "is_active":false}`.
```

## Bugs found and fixed during this work

1. **`getWsBaseUrl()` instead of `buildWsUrl()`** — omits the auth token, so
   every socket handshake returned 403 and the stream rendered `DOWN`. Fixed
   in `1a61a326`; `buildWsUrl()` is async and can throw, so it uses the same
   `useState`/`useEffect` shape as the dashboard root.
2. **Invented field names.** A first draft read `max_daily_loss` /
   `max_weekly_loss` off `RiskData`. Those fields **do not exist**; `tsc`
   rejected the casts (`TS2352`). Now reads real fields
   (`riskScore`, `currentDrawdown`, `riskStatus`, `checks`).
3. **Nonexistent client methods.** A first `CommandBar` called
   `getAgentsStatus`, `getRiskStatus`, `getPortfolioSummary`, `getJournal` —
   none exist. The default export is the `apiRequest` *function*, not an
   object. Rewritten against `agentsApi` / `portfolioApi` / `tradingApi` /
   `strategiesApi`.

## Verification evidence

| Gate | Result |
|------|--------|
| `tsc --noEmit` | **EXIT 0** |
| `next build` | **EXIT 0**, `/control` in route manifest |
| SSR `/control` | **HTTP 200**, 21,383 bytes |
| Browser render | live data: broker equity **$3.18**, risk status OK, DD 0.00% |
| Event stream | **LIVE** — "ws connected", **console errors: none** |
| HTTP >=400 | **none** |
| Command bar | verified via real `Input.insertText` + real mouse clicks |

## Known caveats — do not overstate this

- The refusal tests printed a `GREEN(ok)` colour label next to refusals. That
  was **the test script's** imprecise background-colour match, not the UI — the
  refusal **text** is correct.
- An earlier run reported the command bar producing no output. That was the
  harness dispatching an `Enter` key; clicking **RUN** works. Not a UI defect.
- `engine.vector.observability` remains **MISSING** (see `FULL_AUDIT_INDEX.md`).

## Still open, unchanged — requires the Principal

- **Risk drift: RESOLVED 2026-09-28.** `SOUL.md` now caps 2% daily / 3% weekly, matching runtime config (was 1% daily, 2× looser).
  **2% / 10%**. `agents/state.py` logs `CONSTANT MISMATCH` on every call and it
  is being ignored. Live money — not changed unilaterally.
- **Attribution:** 690 of 723 trades (95.4%) are `unknown/*`, so per-strategy
  Sharpe/PNL figures are not yet trustworthy. This is the precondition for
  judging which strategies actually work.

---

## UPDATE 2026-09-28 — OpsPanels + EventStream coverage

Two additions landed after the original implementation:

**1. `src/components/control/OpsPanels.tsx`** — four read-only operator panels
surfacing backend routes that previously had no UI:

| Panel | Endpoint | Schema source |
|---|---|---|
| Market Regime | `POST /api/market/regime` | `MarketRegimeResponse` (9 real fields) |
| Risk Check | `POST /api/trading/risk-check` | `RiskCheckResponse` (13 real fields) |
| Trade History | `GET /api/trading/trades` | schema is `{}` → **rendered raw** |
| Account Ledger | `GET /api/trading/accounts/ledger` | schema is `{}` → **rendered raw** |

Two of these are **POST, not GET** — correcting the original task brief, which
would have shipped both panels broken.

Safety properties encoded, not assumed:
- Nothing in the file can place, modify, close, start or stop anything. The two
  POSTs are *evaluations* that return a verdict, not order routes.
- **No auto-polling of POST endpoints.** Every call is behind an explicit Run
  button, so nothing fires unattended on a live account.
- Any error renders `unavailable` — never a stale number.
- Untyped endpoints render the raw payload rather than a guessed field layout.

**2. `__tests__/EventStream.test.tsx`** — 5 tests (94 → 99 total) guarding the
403 regression where `EventStream` connected via `getWsBaseUrl()` instead of
awaiting `buildWsUrl()`.

**Mutation-verified:** re-introducing the bug fails 2 of the 5 tests, so the
guard is real rather than decorative. Reverted after; `EventStream.tsx` has zero
diff.

Gates at time of writing: `tsc 0` · `vitest 99/99` · `eslint 0` on new files ·
`next build exit 0` (112/112 pages).

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:18:18 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
