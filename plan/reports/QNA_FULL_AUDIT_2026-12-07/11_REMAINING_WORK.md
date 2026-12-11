# Remaining Work & Next Actions

**Status:** OPEN

## P1 — before any release or live trading

1. **CLOSED 2026-12-07.** Account-bound routing is end-to-end: `place_order` resolves the login from the registered exchange, refuses unreadable identity with 409, registers a login-pinned `ExchangeBrokerAdapter` via `ensure_account_broker`, and passes `account_login` on the execution order. A conflicting rebind is a hard error, not an overwrite. Evidence: `tests/test_broker_order_route_uses_execution_manager.py`, `tests/test_multi_account_execution.py`, `tests/test_account_risk_ordering.py`; P1 suite **111 passed in 13.21 s**.
2. **CLOSED 2026-12-07.** MARKET orders omit `price` at the route; `ExecutionManager.execute_order` resolves a fresh quote before the guard pipeline and fails closed on missing/non-finite/non-positive quotes. Non-market orders still require `price`. Reduce-only exits are exempt from the price veto. Evidence: `tests/test_account_order_price_guards.py`, `tests/test_close_path_outcome.py`, `tests/test_mandated_stop_loss.py`; P1 suite 111 passed.
3. **CLOSED 2026-12-07.** `place_order` constructs the engine `ExecutionOrder` (UUID, uppercase side/type, `account_login`, SL/TP, metadata) and dispatches through `_get_execution_manager(request)`; the route does not call `ExchangeManager.place_order`. Evidence: `test_the_route_does_not_use_the_exchange_manager` in the P1 suite.
4. **CLOSED 2026-12-07.** Protection and admission semantics are covered by the P1 suite plus `tests/test_fail_closed_risk_guards.py`, `tests/test_broker_kill_switch_gate.py`, `tests/test_kill_switch_flatten.py`, and `quant_nanggroe/tests/test_trading_permission_enforcement.py`. The AUD-02 halt semantic (risk-reducing close permitted below LEVEL_3; LEVEL_3 still blocks closes) is implemented and negative-controlled; founder acceptance of that semantic remains an explicit gate for any live-capital decision, not for this remediation.

## P2 — quality and UX

5. Replace or remove the unconfigured `LiveTradeTicket` widget; it must not be a second order submission path.
6. Diagnose and remove 116 ESLint warnings, beginning with hook dependency and dead-code warnings; add targeted tests for behavioral changes.
7. Diagnose the root dashboard React missing-key warning and remaining `act(...)` warnings.
8. Complete the page-to-feature-to-API-to-service matrix and test all 11 Next API route handlers.
9. Make account selection semantics explicit across the dashboard, with server-side account identity as the authority.

## P2 — system verification

10. Run Rust tests, clippy, release build, C ABI and Python parity.
11. Complete Python lint/type/security checks and repair all failing tests without skipping or weakening assertions.
12. Run repository quality gates, including `quality_gate.py`, `verify_truth.py --check`, and portability checks.
13. Run dashboard production build and a safe local runtime smoke test with live trading disabled.
14. Reconcile journal-derived metrics and all canonical documentation.

## Guardrails

- No real orders, position changes, broker account changes, scheduler activation, deployment, paid API calls, or external charges.
- No reset/clean/destructive cleanup, no overwriting pre-existing files, no weakening safety gates.
- Keep NO-GO until every P1 is verified closed and all release gates pass.

## Static typing debt

16. Establish a staged strict-mypy baseline by domain, starting with broker routes, canonical order models, ExecutionManager, account adapters, and risk gates. Fix type mismatches at boundaries; do not use broad `ignore_errors`, `Any` casts, or relaxed global strictness. The current strict run reports 5,924 errors across 725 files.
17. Resolve the remaining Ruff `I001` in `quant_nanggroe/engine/guardian/checks.py` after the active OMP writer completes that file.
