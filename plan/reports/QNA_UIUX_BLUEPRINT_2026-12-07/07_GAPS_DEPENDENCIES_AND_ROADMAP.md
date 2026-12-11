# Gaps, Dependencies & Roadmap

## P0/P1 — safety and correctness before release

1. **Account-bound execution routing:** route account identity from the broker endpoint through an account-specific execution adapter and per-account risk manager. Add positive and negative multi-account fake-broker integration tests.
2. **Market-order price contract:** resolve fresh broker-native quotes inside the trusted backend for the selected account; use the same quote for risk measurement and execution intent; stale/missing quotes fail closed.
3. **Order model adapter:** explicitly convert API request models to the execution engine's canonical `Order` type, including metadata, account identity, SL/TP, and provenance. Test the actual route with the real `ExecutionManager` and fake broker.
4. **Runtime readiness:** keep `CAPITAL: NO-GO` visible until execution manager, connected account, permission evidence, risk manager, kill switch, and guardian heartbeat all pass.

## P2 — UX and integration

5. Finish the direct + transitive page-to-component-to-API-to-backend matrix.
6. Consolidate Colony under Agents if owner-approved; keep a compatibility redirect and preserve existing functionality.
7. Remove or replace the unconfigured `LiveTradeTicket` widget; it must not create a second order submission path.
8. Make account context persistent across Accounts, Brokers, Portfolio, Risk, Trading, and History, while retaining server-side account enforcement.
9. Test all 11 Next.js API handlers for success, empty, stale, timeout, malformed, and upstream failure.
10. Resolve React warnings, `act(...)` warnings, missing keys, and ESLint warnings in small reviewed batches.
11. Complete accessibility and responsive screenshot QA across all routes.

## P2 — platform and operational readiness

12. Explain the current REAL-ONLY/no-connected-account refusal in the UI; do not bypass it.
13. Decide whether paper trading is in scope. The current exchange factory rejects `paper`; do not silently add a paper mode that can reach real accounts.
14. Verify scheduler desired vs actual state, agent heartbeat, pipeline run state, and event provenance.
15. Reconcile API response states so zero, empty, stale, unavailable, disconnected, unauthorized, and failed are distinct.

## Dependencies

- Backend account identity and execution adapter design.
- Broker-native quote provider and symbol contract-size metadata.
- Canonical order model and idempotency contract.
- Strategy admission and permission evidence.
- API route ownership and source-of-truth docs.
- Final OMP UI merge and design-token changes.

## Completed UI corrections

- Consolidated Colony into the Agents workspace with `/colony` retained as a redirect alias; navigation tests now validate canonical reachability.
- Removed false `0 active` claims when agent status is absent; registry-only records render UNKNOWN / active count unavailable.
