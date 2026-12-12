# Security & Safety Audit

**Status:** PARTIAL — source inspection and frontend regression tests complete; full security review open.

## Confirmed frontend API-base hardening

`dashboard/src/lib/api-client.ts` currently uses the QNA API-specific `qna-api-base-url` override. The previous LLM-provider setting `qna-llm-base-url` is not used as the QNA API destination. Non-trusted API overrides are rejected by the trusted localhost/same-origin allowlist. The client does not intentionally forward its API credential to an attacker-controlled host.

Evidence:
- `dashboard/src/lib/api-client.ts` — `resolveApiBase` and trusted-host checks.
- `dashboard/src/lib/__tests__/api-client.test.ts` — 27 passing tests, including rejecting a non-loopback override and preventing requests/credentials to an attacker-controlled host.
- Full dashboard Vitest run also passed these 27 tests.

## Execution safety controls observed

- `brokers.py::place_order` calls `require_role(request)` before the order path.
- It routes through `ExecutionManager.execute_order`, not directly through `ExchangeManager.place_order`.
- `ExecutionManager` runs guard, kill-switch, account-risk, price, concentration, and trade-risk checks.
- Risk manager code has fail-closed handling for unmeasurable/non-finite state and for missing required stop prices.
- `MT5Broker.place_order` selects executable bid/ask for market orders from a broker tick.

These controls must not be weakened to solve the account-routing or market-price contract defects. A correct fix must preserve account-specific risk, kill-switch and permission gates, and broker-native price verification.

## Open safety concerns

1. The HTTP broker route does not propagate the requested account identity to the execution manager. A route that can select a different account from the one named in the UI is a P1 safety defect.
2. The market-order route currently rejects missing `price` before the manager's broker-live-price path can run. Do not bypass the guard or accept a stale browser-supplied quote as proof of executable price.
3. The route constructs `quant_nanggroe.types.orders.Order`, while `ExecutionManager` is typed against `quant_nanggroe.engine.execution.base.Order`. These models have materially different fields (`metadata`, `stop_loss`, `take_profit`, `account_login`); the actual route-to-manager integration needs an explicit adapter and a real-manager integration test.
4. The live-order UI contains a separate `LiveTradeTicket` component with a direct order submit handler, but the page renders it without account props. It must not be wired to a live account without the same trusted execution and risk pipeline.

## Runtime safety

At audit time, localhost ports 3000 and 8000 did not respond to `/health`. No service was started, no account connected, no scheduler enabled, and no broker order sent. The live-trading environment state must be re-verified from the actual runtime before any release decision; prior-session environment values are not treated as current proof.

## Still required

- Full authentication/RBAC review and endpoint-by-endpoint authorization matrix.
- CORS, CSRF, origin validation, WebSocket auth, rate limits, secret masking and log-redaction review.
- Dependency and secret scans.
- Broker/account adapter identity and route-level integration tests.
- Verification that live trading remains disabled and every permission gate fails closed.

## LLM provider test endpoint — confirmed hardened

The earlier P1 handoff about arbitrary request URL/key override is no longer present in current source. `test_provider_settings(request)` accepts no request body model; it loads the stored provider settings, requires ADMIN, validates the stored base URL, and probes only with the stored API key. Regression tests post an attacker URL/key and assert the stored endpoint/key are used, and prove a non-admin request triggers no probe. This finding can be closed after the full-suite rerun confirms the tests remain green.
