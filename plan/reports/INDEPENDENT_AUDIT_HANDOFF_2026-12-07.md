# Independent QNA Audit Handoff — 2026-12-07

**Purpose:** Feed independently verified findings into the existing OMP goal without creating a competing implementation writer.
**Existing OMP goal:** `RECON: Wire market data and remaining routes` (session `01a23673`, goal `lanjut`). Preserve its current dashboard changes.
**Companion evidence (tracked-visible locations):** `plan/reports/QNA_FULL_AUDIT_2026-12-07/` and `plan/reports/QNA_UIUX_BLUEPRINT_2026-12-07/`. Working copies also exist under `docs/`, but `docs/*` is gitignored.

## Current verified quality state

- Dashboard after OMP UI merge and liveness correction: **508 tests passed / 55 files**; TypeScript passed; ESLint 0 errors / 113 warnings; production build passed; `npm ls --depth=0` clean. One non-failing React missing-key warning remains in the landing ticker test.
- Full Python suite after test fixes: **3,531 passed, 0 failed, 13 skipped, 90 warnings, 3 subtests passed**, exit 0.
- `quality_gate.py`: passed (compile gate, portability gate, permission gate, order-send gate).
- `verify_truth.py --check`: `TRUTH.md up to date`.
- `permission_evidence_gate.py`: `No strategies in ledger` — valid NO-GO.
- `verify_scoring.py`: all 8 scorers importable.
- Rust: 9 tests passed; release build command passed against up-to-date artifacts. Clippy/rustfmt components are not installed; no download attempted.
- Ruff: 29 import-order violations fixed in clean files; one remaining `I001` in `quant_nanggroe/engine/guardian/checks.py` is intentionally untouched while the active OMP session owns that file.
- Mypy strict: 5,924 errors across 725 files (1,061 checked). Critical API/execution slice (brokers route, trading bridge, ExecutionManager, base Order) checked 4 files and has 55 errors in 3 files; stage remediation, do not relax strictness.
- Python/Rust drawdown parity: 27 tests passed.
- Dashboard liveness correction: registry-only agent records now display UNKNOWN / active count unavailable rather than a fabricated 0 active.

## P1 findings requiring remediation before any release/live trading

### P1-A — account identity is not bound to the execution route

- `quant_nanggroe/api/routes/brokers.py::place_order` validates the `{name}` registration but does not propagate the account login into the order passed to `ExecutionManager`.
- `ExecutionManager._route_order` uses account-specific routing only when `order.account_login > 0`; otherwise it falls back to primary/symbol routing.
- `ExchangeBrokerAdapter.submit_order` delegates to `ExchangeManager.place_order` without the requested account name, allowing primary/failover selection rather than the UI-selected account.
- Existing tests validate direct manager routing when an explicit login is already present, but do not prove the HTTP route carries the selected account.

**Required fix:** resolve the requested registration to a trusted account identity server-side; bind it to an account-specific adapter and per-account risk manager; refuse unknown/disconnected/ambiguous accounts. Add positive and negative fake-broker tests proving B cannot route to A. Never test with a real account or order.

### P1-B — market order API contract is incompatible

- `dashboard/src/app/trading/page.tsx::submitOrder` includes `price` only for `limit` and `stop_limit` orders.
- `quant_nanggroe/api/routes/brokers.py::place_order` rejects `price is None` before calling `ExecutionManager`.
- `ExecutionManager` has broker-live-price logic, but the route-level rejection prevents it from running. The current `ExchangeBrokerAdapter` does not provide an account-scoped `get_current_price` implementation.

**Required fix:** resolve a fresh executable quote from the selected broker/account inside the trusted backend; use that same quote for risk measurement; fail closed on missing/stale/non-finite quote. Do not accept a stale browser quote as a substitute.

### P1-C — API Order model and ExecutionManager Order model differ

- `brokers.py` constructs `quant_nanggroe.types.orders.Order`.
- `ExecutionManager` is typed against `quant_nanggroe.engine.execution.base.Order`, which carries `metadata`, `account_login`, `stop_loss`, and `take_profit`.
- The current route-to-real-manager path has no explicit conversion adapter. Fake-manager route tests do not exercise this integration.

**Required fix:** create one deliberate, tested conversion from request schema to canonical execution Order; include account identity, SL/TP, quote provenance, idempotency, and metadata. Add an integration test using the real `ExecutionManager` and fake broker adapter only.

### P1-D — runtime is correctly fail-closed but not ready

- Dashboard root responds HTTP 200.
- Backend `/health` responds HTTP 503; startup logs show `services_execution_manager_refused_cached` / `services_execution_manager_unavailable`.
- `get_execution_manager` refuses initialization in REAL-ONLY mode while no broker account is connected. This must remain fail-closed.
- `/api/readiness`: 25/120, `CAPITAL: NO-GO`, `hard_gates_ok=false`.
- Guardian: 8/10 healthy; `api_health` and `heartbeat` fail.
- A persisted MT5 registration is not evidence of a connected/tradable account.
- A configured `paper` exchange is rejected as unsupported. Do not add a paper bypass or let paper mode reach real accounts.

## P2 findings

- `LiveTradeTicket` is rendered without the account/order props it requires and contains a separate direct-submit path; keep disabled or replace with a read-only pending-order panel until the canonical execution contract is unified.
- Account selector is page-local; define global context semantics but keep server-side account binding authoritative.
- 90 Python warnings, 116 dashboard ESLint warnings, React `act`/missing-key warnings remain.
- Complete transitive page/component/API/backend trace for all 46 pages and 11 Next.js API handlers.
- Current UI merge consolidates Colony into Agents; preserve route compatibility and rerun dashboard tests after merge.

## Completed safe corrections

- Added the mounted `logs` router to `quant_nanggroe/api/routes/__init__.py` exports.
- Updated guardian test doubles to accept the production `max_bytes` argument; assertions unchanged.
- Fixed watchdog marker test race by waiting for both forced-off trading flags; no safety behavior changed.
- Fixed health test helper to select GET `/health` rather than HEAD; assertions unchanged.
- Updated `data/trading_permission.json` notes to state 0 admitted strategies, both historical entries withdrawn, and the measured block is a historical 2026-10-18 snapshot. Strategy map and metrics preserved; no promotion made.
- Regenerated `TRUTH.md` using its official generator and verified `--check`.
- Applied Ruff import sorting to 29 clean files; one OMP-owned file remains untouched.

## Execution order

1. Finish the current OMP UI merge without overlapping file writers.
2. Rerun dashboard Vitest, TypeScript, ESLint, and production build against the final merged UI.
3. Fix P1-A/P1-B/P1-C together as one account-bound execution contract, with fake-broker integration tests and no live broker access.
4. Keep P1-D NO-GO until connected account, risk manager, permission evidence, kill switch, guardian heartbeat, and readiness all independently pass.
5. Triage mypy by domain, starting with API/execution/risk; do not use blanket ignores or relax strictness.

**Hard boundary:** no real orders, position changes, scheduler activation, permission changes, deployment, paid API calls, or destructive Git operations.

## Latest dashboard verification

The final dashboard state now passes 509 Vitest tests / 55 files, TypeScript, and production build. ESLint is 0 errors / 113 warnings. Agent registry-only data now maps to explicit `unknown` status/emotion and unavailable active count; it no longer claims `0 active` or `idle`. One non-failing React missing-key warning remains in the landing page test suite.
