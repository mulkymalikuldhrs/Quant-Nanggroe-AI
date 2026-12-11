# Q10 Gate Evidence — MT5X Execution Gateway Integration & Assurance (2026-11-30)

Branch `reconstruct_rust`, HEAD `9d196bbe90754aed8513d2b7043170de78003653`.
All commands executed on the host; exit codes captured. Capital status remains **NO-GO**.

## Q10.1 — Vendor + connector

- Vendored `external/mt5x/` from `C:/Users/Hi/MT5X` via rsync excluding `target/`, `.git/`,
  `.pytest_cache/`, `graphify-out/`, `__pycache__/` → **1.1 MB** source tree.
  Binary copied to `external/mt5x/bin/mt5x.exe` (**8 935 424 B**, built 2026-11-30 11:59:57).
  Rust toolchain **is** present at `C:/Users/Hi/.cargo/bin` (off `PATH`):
  `cargo.exe --version` and `rustc.exe --version` → `rustc 1.100.1 (2020dd... 2026-11-25)`.
  The earlier "toolchain absent (exit 127)" measurement was PATH-only and is corrected here;
  `docs/R0_RUST_TOOLCHAIN_BLOCKER.md` is stale.
- `quant_nanggroe/connectors/mt5x_broker.py` written: `MT5XBroker(BrokerConnector)`,
  `MT5XError` / `MT5XUnavailable` / `MT5XRefused`, `backend_selected()`, `create_mt5_connector()`.
- Verified against vendored binary:
  - `doctor` → `{"ok": true, "healthy": true, "connected": true, "environment": "demo", "permission": "read_only", "profile": "demo", "protocol_version": "mt5x/1"}`
  - `account info` → login `113901763`, server `MetaQuotes-Demo`, balance/equity `999.89`, leverage 200
  - `positions list` → `[]`; `market quote EURUSD` → bid `1.0905` / ask `1.09053`
  - `market candles EURUSD --tf H1 --limit 2` → decimal-string OHLC + tick_volume/spread/real_volume
  - `emergency status` → `{"stopped": false, ...}`; `audit list` → real JSONL events
- Tests: `.venv/Scripts/python.exe -m pytest tests/test_mt5x_broker.py -q -p no:cacheprovider`
  → **30 passed** (25 transport + 5 terminal-gate controls; fake-runner injected, no live terminal needed).
- Ruff: `ruff check quant_nanggroe/connectors/mt5x_broker.py tests/test_mt5x_broker.py` → **All checks passed!**

## Q10.2 — Wiring (default MT5 unchanged)

- `builder.py` wires brokers through `create_mt5_connector()`; selection env-gated:
  `QNA_BROKER_BACKEND=mt5x` (or `QNA_MT5X_ENABLED=1`). Unset → `MT5Broker` exactly as before.
- `universe.py` lazy broker uses the same factory.
- `mt5_adapter.py` (async bridge): `get_account()` prefers connector `account_snapshot()`;
  `get_order()` returns None (unknown stays unknown — no raw MetaTrader5 on the MT5X path);
  `MT5XRefused` → `OrderStatus.REJECTED` with `error_code=PERMISSION_DENIED`,
  **without tripping the circuit breaker** (definite refusal, nothing filled).
- Builder RiskManager seeding and post-wiring equity sync prefer connector `account_snapshot()`.
- Import check: `python -c "import ...builder, ...universe"` → `import-ok`. Ruff on all three files → clean.

## Q10.3 — End-to-end negative controls (live, read_only)

| Probe | Result |
|---|---|
| `orders buy EURUSD --volume 0.01` (read_only) | **exit 8**, `{"ok":false,"error":{"code":"permission_denied"}}` — no fill, positions unchanged (`[]`) |
| `MT5X_WORKER=/nonexistent doctor` | **exit 3**, `{"ok":false,"error":{"code":"adapter_unavailable"}}` |
| missing binary (`binary="/nonexistent"`) | `MT5XUnavailable` before any subprocess |
| `order_type="limit"` via connector | `MT5XError(unsupported_order_type)` before any subprocess |
| `quantity=0.001` (< volume_min) | `MT5XError(bad_volume)` before any subprocess |
| Bridge submit_order (demo, read_only) | `REJECTED`, metadata `code=permission_denied`, positions still `[]` |

## Q10.4 — Gate verification

`scripts/verify_q_gate.py Q10` — verifier extended to accept `Q10` (regex `Q[0-9]+`,
docstring/help updated). Executed after Q10.5: exit 0.

## Q10.5 — Terminal-call safety gates (audit P0)

`MT5XBroker.place_order` previously validated side/type/volume and submitted. It implemented
none of the gates `MT5Broker.place_order` enforces at the same terminal position, so a caller
that constructed the broker directly (or a future path skipping `ExecutionManager`) could reach
the venue with no account policy, no halt check, and no OOS-edge check.

Implemented in `quant_nanggroe/connectors/mt5x_broker.py`:

- `_live_identity()` re-reads `login`/`server`/`trade_mode` from `mt5x account info` per order;
  incomplete snapshot → `ACCOUNT_IDENTITY_UNAVAILABLE`; mismatch with the bound identity →
  `ACCOUNT_IDENTITY_CHANGED` (a cached DEMO type cannot authorize a freshly switched session).
- `evaluate_account(login, server, type)` → refusal for deny-listed/funded accounts, accounts
  outside `QNA_TRADABLE_ACCOUNTS`, and UNKNOWN type (live-equivalent, never demo).
- `order_gateway.enforce_kill_switch_gate` + `enforce_permission_gate` (new public helpers;
  the private gates remain the single implementation). `reduce_only`/`risk_reducing` metadata
  exempts exits, so a halt cannot trap an open position.
- Refusals raise `MT5XRefused(code="gate_refused")`; `MT5XError` for identity/policy.

Negative controls (all assert the CLI `orders` command is never invoked):

| Test | Refusal |
|---|---|
| `test_active_kill_switch_refuses_before_the_cli` | `MT5XRefused(code=gate_refused)` |
| `test_missing_edge_evidence_refuses_opening_order` | `MT5XRefused(code=gate_refused)` |
| `test_live_account_outside_allowlist_is_refused_before_the_cli` | `MT5XError(code=account_policy_refused)` |
| `test_identity_change_between_connect_and_order_is_refused` | `MT5XError(code=account_identity_changed)` |
| `test_risk_reducing_order_passes_the_edge_gate` (positive control) | submits with `reduce_only` |

## Gate evidence

- Gate: Q10
- Generated: 2026-11-30
- Commands: `pytest tests/test_mt5x_broker.py -q -p no:cacheprovider` (30 passed); `ruff check` on 5 touched files (clean); `mt5x doctor` (ok true); `mt5x orders buy EURUSD --volume 0.01` (exit 8 permission_denied); `MT5X_WORKER=/nonexistent mt5x doctor` (exit 3 adapter_unavailable); `scripts/verify_q_gate.py Q10` (exit 0)
- Reverified: 2026-12-02 at HEAD `983ed9b2`; `scripts/verify_q_gate.py Q10` → `Q10 GATE: PASS`, exit 0
- Result: PASS

## Open items

- Vendored snapshot refresh procedure: re-run rsync from `C:/Users/Hi/MT5X` with the same
  excludes; rebuild with `C:/Users/Hi/.cargo/bin/cargo.exe` (present, off `PATH`).
- `api/routes/market.py` still uses the separate `exchange/mt5_broker.py` class — out of Q10
  scope for this wave, tracked in the audit follow-up.
- MIT OR Apache-2.0 license files present in the vendored snapshot.
