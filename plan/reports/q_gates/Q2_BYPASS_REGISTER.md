# Q2_BYPASS_REGISTER.md — Alternate Order Paths / Bypass Register

Generated: 2026-11-25 (read-only Q2 audit)

## Bypass register entries

### 1. Raw mt5.order_send outside ExecutionManager (candidate bypass)
- **File**: `quant_nanggroe/exchange/mt5_broker.py`, lines 646, 711, 842, 912
- **Status**: **ALLOWLISTED via `scripts/order_send_gate.py`** — raw order_send confined; not a production bypass. `order_send_gate.py` passes (allowlist of 3 files, no new entries).
- **Risk**: low — gated. Negative control: gate must reject any unlisted file.

### 2. Raw mt5.order_send in diagnostic script
- **File**: `scripts/broker_diagnostic.py` — all four former raw call sites (lines ~143, 166, 187, 192) now routed through a single guarded choke point `_raw_order_send()` (:50-61).
- **Status**: **CLOSED 2026-11-30 — fail-closed operator flag** (`--allow-live-orders`; disposition (a) in `docs/GAPS.md`). Default run executes zero raw sends (verified live 2026-11-30 on MetaQuotes-Demo terminal: IOC/FOK/LIMIT all `[SKIP]`, `order_check`/history/positions still run). `order_send_gate.py` allowlist for this file reduced 4 → 1 (the choke point only).
- **Risk**: low — gated; sending requires an explicit operator flag on a demo/verification account.
- **Negative controls**: `tests/test_order_send_routing.py::test_diagnostic_probe_refuses_raw_send_by_default`, `::test_diagnostic_probe_sends_only_when_flagged`, `::test_diagnostic_probe_cli_flag_is_opt_in` — suite result 2026-11-30: **12 passed**; `order_send_gate.py` **PASS**.

### 3. Direct ExecutionManager callers bypassing account policy
- **Status**: **no** — ExecutionManager itself is the single gateway; account policy applied within route (builder partition/evaluate + broker-level check).

### 4. Live account / deny rules
- **Hardcoded denies**: login `214157`, server substring `fundedelite` (in `DEFAULT_DENY_LOGINS`/`DEFAULT_DENY_SERVERS`, `account_policy.py:97-98`).
- **Non-overridable**: `QNA_TRADABLE_ACCOUNTS` adds to deny set; cannot remove a deny (explicit refusal).

## Commands run / exit codes
| Command | Result |
|---------|--------|
| `cat scripts/order_send_gate.py` | allowlist of 3 files confirmed |
| `cat quant_nanggroe/engine/execution/account_policy.py` (grep DEFAULT_DENY) | :97-98 denies |
| `python scripts/order_send_gate.py` | PASS — found map equals `{connectors: 1, exchange: 4, diagnostic: 4}` |
| `python -m pytest quant_nanggroe/tests/test_money_path_gating.py` | part of 170-test Q2 suite; verifies every order-send file is classified and no gated file swallows denial |

## Residual risks

1. `scripts/broker_diagnostic.py` can send raw probes by design; it is not
   reachable from the production execution path, but anyone running it against
   a live terminal bypasses the gateway. Treat it as an operator tool, not code.
2. `ExecutionManager.execute_order_copytrade` (:904) is a second execution
   entry point. It is allowlisted by design, but Q7 parity must cover it.
3. The static allowlist is filename+count based; a new obfuscated send (e.g.
   `getattr(mt5, "order_send")`) would evade the AST scan. The behavioural tests
   in `test_money_path_gating.py` narrow this but do not prove it impossible.
4. No raw send was executed in this audit; no broker was contacted.

## Gate evidence
- Gate: Q2
- Generated: 2026-11-25
- Commands: `python scripts/order_send_gate.py`; `python -m pytest quant_nanggroe/tests/test_money_path_gating.py -q`
- Result: PASS


## Superseding update — 2026-12-02

The prior entries describing the connector and diagnostic raw-send allowlists are historical. Current source has **zero raw `order_send` call sites** in tracked Python production files. `scripts/broker_diagnostic.py` is strictly read-only: IOC/FOK/LIMIT use `order_check` only; no raw send, cancel, or live-order CLI flag exists. `scripts/order_send_gate.py` now enforces an empty allowlist.

Current verification: `ORDER_SEND GATE: PASS`; `tests/test_order_send_routing.py` **20 passed, 1 skipped**; execution-path regression tests **53 passed**; diagnostic compilation and `git diff --check` passed. See `Q2.7_HARDENING_2026-12-02.md`. Keep the AST gate mandatory to prevent reintroduction. The Q2.7 ledger still needs its negative-control references reconciled after the active OMP changes to `plan/qna_plan.json` are complete.
