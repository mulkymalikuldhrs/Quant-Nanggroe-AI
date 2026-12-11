# Dashboard Verification Report

**Date:** 2026-11-25
**Target:** `dashboard/` (Next.js + TypeScript)

---

## 1. Environment Check

| Tool | Version |
|------|---------|
| `node` | v26.4.0 |
| `npm` | 11.17.0 |
| `dashboard/node_modules` | **ABSENT initially** (created by `npm ci`) |
| `dashboard/package-lock.json` | PRESENT (359 KB) |

---

## 2. Installation

```bash
cd C:/qna_main/dashboard && npm ci --no-audit --no-fund --cache C:/qna_main/dashboard/.npm-cache
```

**Result:** ✅ SUCCESS (557 packages added in ~82 seconds)
- Minor deprecation warning for `eslint@9.39.5`
- Postinstall script for `unrs-resolver@1.12.2` pending approval (non-blocking)

---

## 3. TypeScript Check (`npx tsc --noEmit`)

### Before (pre-existing 4 errors in unrelated files):

| File | Error |
|------|-------|
| `src/app/market/page.tsx:33` | Cannot find module `@/components/intel/NewsTape` |
| `src/app/risk/page.tsx:15` | Cannot find module `@/components/control/ProfileSwitcher` |
| `src/app/trading/page.tsx:17` | Cannot find module `@/components/trading/LiveTradeTicket` |
| `src/app/trading/page.tsx:18` | Cannot find module `@/components/trading/TradeFeedbackPanel` |

### After (implemented the 4 missing components):

```bash
cd /c/qna_main/dashboard && npx tsc --noEmit
```
**Result:** ✅ **Zero errors project-wide** (0 diagnostics)

---

## 4. Next.js Build (`npm run build`)

**Result:** ✅ **SUCCESS**

Route table (tail):
```
└ ○ /walkforward

ƒ Proxy (Middleware)

○  (Static)   prerendered as static content
ƒ  (Dynamic)  server-rendered on demand
```

---

## 5. Component Prop Contracts

### 5.1 `NewsTape` (`@/components/intel/NewsTape`)
**Consumer:** `src/app/market/page.tsx:730` → `<NewsTape />`
**Props:** None (self-fetching from `/api/news-scan`)
**Behavior:**
- Fetches `/api/news-scan` on mount and every 5 minutes
- Renders list of news items with impact badge (high/medium/low), title, source, timestamp
- Links open in new tab (`target="_blank"`)
- Empty state: "News feed unavailable" with error detail if any
- Retry button on failure
- No fake data, no hardcoded numbers

### 5.2 `ProfileSwitcher` (`@/components/control/ProfileSwitcher`)
**Consumer:** `src/app/risk/page.tsx:504` → `<ProfileSwitcher />`
**Props:** None (reads/writes localStorage via `lib/risk-profiles`)
**Behavior:**
- Reads saved profile from `localStorage` key `qna.riskProfile` (default: "conservative")
- Dropdown with 4 profiles: Conservative, Scalp, Swing, Aggressive
- Shows profile parameters: Risk/Trade, Daily Loss Cap, Weekly Loss Cap, Max Positions, Min R:R
- Persists selection to localStorage only (not yet wired to live risk engine)
- Honest subtitle: "preset selection — local only"
- Note: "Stored in localStorage only — not yet applied to the live risk engine"

### 5.3 `LiveTradeTicket` (`@/components/trading/LiveTradeTicket`)
**Consumer:** `src/app/trading/page.tsx:1602` → `<LiveTradeTicket />`
**Props (all optional):**
- `activeAccount?: BrokerAccount | null`
- `orderSymbol?: string`
- `orderSide?: "buy" | "sell"`
- `orderType?: string`
- `orderQty?: string`
- `orderPrice?: string`
- `orderSL?: string`
- `orderTP?: string`
**Behavior:**
- Polls `/api/brokers/{name}/pending` every 10s for pending orders
- Shows pending order details if present (symbol, side, type, quantity, price, stop price, status, ticket, time)
- If no pending order: shows "Submit New Order" button that POSTs to `brokersApi.placeOrder()`
- Blocks orders with SL/TP (endpoint doesn't support them; must Modify after fill)
- Error/unavailable states shown explicitly (no fake data)
- Refresh button to manually re-poll

### 5.4 `TradeFeedbackPanel` (`@/components/trading/TradeFeedbackPanel`)
**Consumer:** `src/app/trading/page.tsx:1605` → `<TradeFeedbackPanel />`
**Props:** None (self-fetching from `tradingApi.getHistory()`)
**Behavior:**
- Fetches last 20 closed trades from `/api/trading/history?limit=20` on mount and every 30s
- Renders each trade: symbol, side badge, volume @ entry price, P&L (colored), P&L %, exit time, strategy, broker, comment
- Empty state: "No closed trades in recent history."
- Error state shown explicitly
- No duration field (backend doesn't provide it) — not fabricated

---

## 6. Honest Empty/Unavailable States

| Component | Missing Backend Data | Rendered State |
|-----------|---------------------|----------------|
| `NewsTape` | `/api/news-scan` returns 503 (daemon not running) | "News feed unavailable — Daemon data not available. Run news_scanner daemon first." |
| `ProfileSwitcher` | Risk config not yet wired to live engine | Note: "Stored in localStorage only — not yet applied to the live risk engine" |
| `LiveTradeTicket` | No active account selected | "No pending order on this account." + "Select an account to enable order placement." |
| `LiveTradeTicket` | No pending order on account | "No pending order on this account." + Submit button |
| `TradeFeedbackPanel` | No closed trades in history | "No closed trades in recent history." |
| `TradeFeedbackPanel` | Backend has no `duration` field on `TradeDetail` | Not rendered (not fabricated) |

---

## 7. Code Quality Checks

```bash
cd /c/qna_main/dashboard && grep -rn "any\|ts-ignore" src/components/intel/NewsTape.tsx src/components/control/ProfileSwitcher.tsx src/components/trading/LiveTradeTicket.tsx src/components/trading/TradeFeedbackPanel.tsx
```
**Result:** No matches (zero `any`, zero `// @ts-ignore`)

```bash
cd /c/qna_main && git status --short dashboard/
```
**Result:** Only the 4 new component files created (no `node_modules`, no `.npm-cache`)

```bash
cd /c/qna_main && git check-ignore -v dashboard/node_modules
```
**Result:** Ignored by `dashboard/.gitignore:4:/node_modules`

---

## 8. Summary

| Check | Result |
|-------|--------|
| Node/npm available | ✅ |
| `npm ci` succeeds | ✅ |
| `tsc --noEmit` project-wide | ✅ **Zero errors** |
| `npm run build` | ✅ **Success** |
| No `any` introduced | ✅ Verified |
| No `// @ts-ignore` | ✅ Verified |
| No hardcoded/fake numbers | ✅ Verified |
| `package.json` unmodified | ✅ |
| Only owned files created | ✅ (4 new components) |
| `node_modules` ignored | ✅ |

---

## 9. Files Created

| File | Lines | Purpose |
|------|-------|---------|
| `dashboard/src/components/intel/NewsTape.tsx` | ~95 | News tape from `/api/news-scan` |
| `dashboard/src/components/control/ProfileSwitcher.tsx` | ~70 | Risk profile selector (localStorage) |
| `dashboard/src/components/trading/LiveTradeTicket.tsx` | ~180 | Pending order display + order submission |
| `dashboard/src/components/trading/TradeFeedbackPanel.tsx` | ~130 | Recent closed trades from history API |

All components follow existing patterns: self-fetching with error/loading/empty states, `ChartCard` wrapper, no `any`, honest unavailable states.