# Frontend & API Contracts

**Status:** IN PROGRESS

## Dashboard inventory

The current tree contains 46 `page.tsx` files: root `/` plus 45 non-root routes. The Next.js API layer contains 11 route handlers. The complete route list is in `01_REPOSITORY_INVENTORY.md`.

## Current verification

- Vitest: 507 tests passed across 55 files.
- TypeScript no-emit: passed.
- ESLint `src`: 0 errors, 116 warnings.
- Warnings include unused symbols, hook dependency warnings, React `act(...)` test warnings, and a missing-key warning surfaced while rendering the root dashboard through `WidgetWorkspace`.

## Contract findings

### Broker order submission

`dashboard/src/app/trading/page.tsx::submitOrder` includes `price` only for limit and stop-limit order types. The API route rejects a missing price before the execution manager. This makes the market-order UI/API contract incompatible. A safe implementation must resolve a fresh quote from the account-bound broker server-side and keep the risk check fail-closed.

### Account selection

The trading page stores the active broker account locally. The path `/api/brokers/{name}/order` is intended to identify the account, but the backend currently validates the name without propagating its account identity to the execution manager. The API must not depend on a client-only selector to enforce the actual destination.

### LiveTradeTicket

The trading page renders `<LiveTradeTicket />` without the `activeAccount` and order props expected by the component. The component reports no active account, and its pending-order lookup is explicitly unimplemented. It also contains its own direct order submit path. Keep it disabled or replace it with a read-only, honest unavailable state until the pending-order contract and all execution gates are unified.

### Economic Calendar

The Next.js API route exists. The client and route still need an end-to-end contract test for upstream success, empty response, stale data, malformed data, timeout, and upstream failure. Never show a blank panel as proof that there are no events.

## UX/quality work remaining

- Produce page-by-page inventory of data dependencies, API calls, states, and actions.
- Identify orphan pages, duplicate surfaces, unreachable navigation, and dead controls.
- Audit responsive behavior and keyboard/screen-reader accessibility across all pages.
- Standardize loading, empty, partial, stale, unavailable, unauthorized, and failed states.
- Remove all lint warnings in small, reviewed batches; do not auto-fix broadly without checking behavior.
- Replace the root dashboard's missing-key warning with a source-level diagnosis and regression test.
