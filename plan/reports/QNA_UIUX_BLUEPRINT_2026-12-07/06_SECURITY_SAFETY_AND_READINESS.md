# Security, Safety & Readiness UX

## Global safety context

The dashboard must persistently display environment (local/test/live), selected account, readiness verdict, trading permission, kill-switch state, and data freshness. These must come from trusted backend state, not localStorage or client assumptions.

## Authorization

- Role-gate configuration, provider credentials, tools, terminal, broker connection, scheduler control, and trading actions.
- Show `unauthorized` separately from `unavailable`.
- Never return or render raw API keys, passwords, login secrets, or credential-bearing URLs.
- A client-side role check is only presentation; backend authorization is authoritative.

## Trading actions

Before an order can be submitted, the user must see:

- Exact broker/account identity resolved by the server.
- Symbol, side, order type, quantity, executable price source and timestamp.
- SL/TP or the explicit risk policy that protects the position.
- Risk checks, account limits, permission/admission result, kill-switch state.
- Idempotency/submission status and broker response.

If any required input is missing, stale, unknown, disconnected, or ambiguous, the action must fail closed.

## Current blocking conditions

- API `/health` is HTTP 503 because the execution manager refuses to initialize in REAL-ONLY mode without a connected broker account.
- Readiness is 25/120, verdict `CAPITAL: NO-GO`, `hard_gates_ok=false`.
- Guardian is 8/10 healthy; `api_health` and `heartbeat` fail.
- No strategy is admitted in the machine-readable permission ledger.
- Account-bound order routing and market-order quote contracts remain unresolved P1 findings.

## Prohibited UI behavior

- Never render a green “ready” badge from an HTTP 200 endpoint if global readiness is NO-GO.
- Never equate `ACTIVE` strategy registry state with admission or permission.
- Never label empty API results as zero positions, zero risk, or no events unless the backend confirms the measured state.
- Never expose a direct order path outside the shared ExecutionManager and account-specific risk gates.
- Never make a stale browser quote appear executable.

## Liveness honesty correction

The dashboard and Agents page previously derived `0 active` from registry-only agent records that do not include runtime status. They now render UNKNOWN / active count unavailable until a trustworthy liveness field is present. This avoids converting missing telemetry into a measured zero.
