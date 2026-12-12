# Backend & Data Audit

**Status:** P1 CONTRACT GAPS CLOSED 2026-12-07; broader backend verification remains IN PROGRESS.

## Broker order path — high-priority contract gap — CLOSED 2026-12-07

The original gap below is retained as the finding record. Current code: `quant_nanggroe/api/routes/brokers.py::place_order` resolves the named registration's login, refuses an unreadable/zero login with 409, calls `ensure_account_broker(execution_em, em, name, account_login)`, builds the engine `quant_nanggroe.engine.execution.base.Order` (not the legacy router type) with `account_login`, `stop_loss`, `take_profit`, and metadata, and dispatches through `_get_execution_manager(request)`. `ensure_account_broker` pins the adapter to that login and refuses a conflicting rebind. Regression/negative controls: `tests/test_broker_order_route_uses_execution_manager.py::test_market_order_without_price_reaches_the_manager_for_quote` (`account_login == 111`), `::test_unverified_account_identity_is_refused`, `::test_the_route_does_not_use_the_exchange_manager`; account A/B binding in `tests/test_account_order_price_guards.py`; P1 suite 111 passed.

Historical finding: The broker route validated that `{name}` existed, then created an order that did not carry the selected account's login. `ExecutionManager._route_order` enforced account-specific routing only when `order.account_login` was positive; otherwise it used primary/symbol-aware routing. The `ExchangeBrokerAdapter` called `ExchangeManager.place_order` without the requested account name. A second mismatch was the legacy `quant_nanggroe.types.orders.Order` versus the engine `Order` with `metadata`, `stop_loss`, `take_profit`, and `account_login`.

## Market-order path — CLOSED 2026-12-07

The dashboard sends `price` only for `limit`/`stop_limit`; the route now accepts a missing `price` **only** for MARKET orders and delegates fresh quote resolution to `ExecutionManager.execute_order` before the guard pipeline. A non-market order without its trigger price is still a 400. Missing/non-finite/non-positive quotes fail closed (`LIVE_PRICE_UNAVAILABLE` / `PRICE_UNMEASURED`); reduce-only exits are exempt so a down feed cannot trap a close. Evidence: `tests/test_account_order_price_guards.py`, `test_market_order_without_price_reaches_the_manager_for_quote`, `test_a_priced_non_market_order_without_price_is_refused`, `tests/test_close_path_outcome.py`.

## Economic Calendar

A Next.js API route exists at `dashboard/src/app/api/econcalendar/route.ts`. The earlier statement that the route was missing is not supported by the current tree. Its upstream fetch, source provenance, caching, timeout behavior, date/time normalization, and explicit empty/stale/error states still need verification.

## Account selection

The trading page keeps `activeAcct` in page-local state. The current account selection is not a global application context/store selection. The intended cross-page account semantics need to be specified before implementing a global selector; at minimum, order submission must be account-bound server-side regardless of the UI state.

## Remaining backend work

- Map every route to service, schema, persistence source, auth role, and tests.
- Verify journal lifecycle, attribution, realized PnL source, and account scoping.
- Verify data-state semantics: measured zero vs unknown, empty, stale, disconnected, unavailable, unauthorized, partial, and failed.
- Reconcile strategy registry, admission, walk-forward evidence, and execution lifecycle.
- Verify scheduler and agent runtime telemetry against actual process state.
- Run all Python tests, static analysis, security checks, and quality gates.

## Runtime execution-manager refusal

The current API `/health` HTTP 503 is explained by `quant_nanggroe/services.py::get_execution_manager`: `build_execution_manager()` raises a `REAL-ONLY mode` refusal while no broker account is connected, and the refusal is negatively cached for 30 seconds. Startup logs report a persisted MT5 registration but no connected account and `services_execution_manager_unavailable`. This is a fail-closed readiness condition, not something to bypass. The API continues serving non-execution endpoints, but `/health` and readiness correctly remain degraded/NO-GO. A persisted registration must not be mistaken for a connected, tradable account.

The same startup logs show a configured `paper` exchange being rejected as unsupported. The current exchange factory is real-exchange-only; do not add a paper bypass or silently treat paper as live. Decide separately whether a deterministic paper adapter is in scope, and keep it completely isolated from real accounts.
