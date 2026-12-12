# Domain & State Model

## Core domain objects

- **Account:** stable internal account reference, broker type, login identity (server-only), server, currency, permissions, connection state.
- **Broker connection:** connection lifecycle, health, source, last successful probe, capabilities, and failure reason.
- **Order:** intent, account identity, side/type/quantity, price source, risk snapshot, permission snapshot, idempotency key, lifecycle timestamps, broker ticket, terminal status.
- **Position:** account, symbol, side, size, entry/mark price, SL/TP, realized/unrealized P&L, source timestamp.
- **Trade journal record:** immutable lifecycle events, fills, fees, close reason, realized P&L, attribution status, evidence provenance.
- **Strategy:** registry identity, version, lifecycle status, validation evidence, admission state, risk policy, tradability state.
- **Backtest / walk-forward run:** inputs, data snapshot, engine version, folds, metrics, limitations, artifact provenance.
- **Agent / committee decision:** identity, capability, run state, inputs, outputs, votes, rationale, timestamps, and source evidence.
- **Pipeline / scheduler job:** desired state, actual state, last heartbeat, last run, next run, retries, failure reason.
- **Market data observation:** source, symbol, value, unit, timestamp, freshness, completeness, and confidence.

## State vocabulary — mandatory

Do not collapse these states into a boolean or a numeric zero:

- `available` — source reachable and current enough for the operation.
- `empty` — source reachable and explicitly returned no records.
- `zero` — measured numeric value is exactly zero.
- `partial` — some fields or records are missing.
- `stale` — data exists but is outside its freshness threshold.
- `disconnected` — configured source is not connected.
- `unavailable` — source or service cannot provide the requested capability.
- `unauthorized` — caller lacks permission.
- `failed` — operation attempted and returned an error.
- `unknown` — no trustworthy evidence exists.

## Strategy lifecycle

Registry presence, `ACTIVE`, test pass, validation, admission, and tradability are separate states. The UI should show a lifecycle stepper and the evidence behind each transition. `ACTIVE` must not imply admitted or tradable.

## Execution lifecycle

`draft → validated → authorized → risk_checked → submitted → accepted → partially_filled → filled → closing → closed` with terminal `rejected`, `cancelled`, `expired`, and `failed` states. Every transition requires a timestamp and source. An order request must be account-bound and idempotent.

## Data freshness

Every data-backed panel should expose `as_of`, source, and freshness threshold. A stale snapshot must be visibly stale; a failed refresh must not replace a valid older snapshot without labeling it.
