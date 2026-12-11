# Tests & Quality Gates

**Audit date:** 2026-12-07 (WIB)

## Dashboard

| Command | Result |
|---|---|
| `cd dashboard && .\node_modules\.bin\vitest.cmd run` | **55 files / 507 tests passed**, exit 0, duration 76.21s |
| `cd dashboard && .\node_modules\.bin\tsc.cmd --noEmit --incremental false` | Passed, exit 0, duration 23.68s |
| `cd dashboard && .\node_modules\.bin\eslint.cmd src --format stylish` | **0 errors / 116 warnings**, exit 0, duration 52.75s |

Vitest warnings observed: React updates outside `act(...)`, one missing React key warning attributed to a child rendered through `WidgetWorkspace`, and Node localStorage experimental warnings. They do not fail tests but should be cleaned up. ESLint warnings are largely unused imports/variables and several hook dependency warnings.

## Targeted Python

`python -m pytest -q tests/test_broker_order_route_uses_execution_manager.py tests/test_multi_account_execution.py`

**Result:** 13 passed in 10.55s, exit 0. These tests verify that the route reaches the execution manager and that direct `ExecutionManager` calls route to an explicitly tagged account. They do **not** prove that the HTTP route carries the selected account identity; that gap is tracked as QNA-EXEC-001.

## Full Python — baseline before audit test fixes

Command:

`python -m pytest -q --disable-warnings`

**Result:** 3,521 passed, 10 failed, 13 skipped, 117 warnings, 3 subtests passed in 497.36s; exit code 1.

Failure triage:

- `test_api_boots.py::test_every_module_in_the_directory_is_declared`: `logs` router is mounted by `api/app.py` but omitted from the `routes` package export registry. Added `logs` to `routes/__init__.py` exports/imports.
- `test_guardian_endpoint_availability.py` (two tests) and `test_guardian_health_freshness.py` (one test): fake `_http_get` callables did not accept the newly added `max_bytes` argument. Updated the test doubles to match the production call signature; assertions remain unchanged.
- `test_windows_ops_scripts.py::test_watchdog_restart_forces_child_live_flags_to_zero`: test raced the marker writer and read the file after only its first line. Changed the wait helper to wait for `enabled=false` before asserting both flags. Watchdog safety behavior itself was not weakened.
- Five `quant_nanggroe/tests/test_health_semantics.py` tests selected the first `/health` route, which is the HEAD endpoint returning a bare `Response`, rather than the GET health endpoint returning JSON. Updated helper to select the GET route explicitly.

**Targeted rerun after these changes:** 23 passed in 11.68s, exit code 0. Full Python suite must be rerun to confirm all failures are resolved.

## Not yet verified

- Rust workspace tests, clippy, and release build.
- Python lint/type checks and the repository quality gates (`quality_gate.py`, `verify_truth.py --check`, portability gates).
- Full dashboard build.
- Runtime startup and health contracts (services were unavailable at audit time; no services started).
- Security scan and secrets scan.
- Canonical documentation/source-of-truth reconciliation.

## Runtime smoke snapshot

The existing OMP worker started local dashboard and API processes during this audit. Dashboard `/` returned HTTP 200; dashboard `/api/qna-status`, backend `/api/qna-status`, and backend `/api/agents/status` returned HTTP 200. Backend `/health` returned HTTP 503. `/api/readiness` returned score 25/120, verdict `CAPITAL: NO-GO`, and `hard_gates_ok=false`. Guardian reported 8/10 healthy, failing `api_health` and `heartbeat`. API logs show `services_execution_manager_refused_cached` and `services_execution_manager_unavailable`; paper exchange registration failed because `paper` is not a supported exchange. Do not interpret HTTP 200 on individual routes as system readiness.

The post-fix full Python suite completed successfully: 3,531 passed, 0 failed, 13 skipped, 90 warnings, 3 subtests passed; exit 0 in 541.89s. See the final verification section below.

## Rust

- `cargo test --locked --offline`: **9 passed**, exit 0.
- `cargo build --release --locked --offline`: exit 0, Cargo reported the build already up to date. Existing DLL and RLIB artifacts are present; no clean rebuild was forced.
- `cargo clippy` and `cargo fmt --check`: unavailable because `cargo-clippy` and `cargo-fmt` components are not installed. No network install was attempted.

## Full Python — post-fix verification

Command:

`python -m pytest -q --disable-warnings`

**Final result:** **3,531 passed, 0 failed, 13 skipped, 90 warnings, 3 subtests passed** in 541.89s; exit code 0. This run includes the earlier 10 failing cases after the targeted test fixes. The suite is green; the 90 remaining warnings still require classification and cleanup. The previous 3,521/10-fail run is retained above as the baseline that drove the fixes.

## Source-of-truth and evidence gates

- `python scripts/verify_truth.py`: regenerated `TRUTH.md`; output reports `live_py=1511`, `parse_fail=0`, `strategies=116`, `pages=46`, `fab_docs=0`, `ahead=40`.
- `python scripts/verify_truth.py --check`: **TRUTH.md up to date**, exit 0.
- `python scripts/permission_evidence_gate.py`: **No strategies in ledger**, exit 0. This is a valid NO-GO state; no strategy was promoted.
- `python scripts/verify_scoring.py`: **all 8 scorers importable**, exit 0.

## Python static analysis

- Ruff initial result: 30 `I001` import-order violations. Applied `ruff check --select I001 --fix` to 29 clean, non-concurrently-owned files. One remaining `I001` is in `quant_nanggroe/engine/guardian/checks.py`, which is currently modified by the active OMP session; it was deliberately left untouched to avoid a concurrent write.
- Ruff recheck: **1 remaining error**, all other checked `quant_nanggroe`, `tests`, and `scripts` files clean under the configured E/F/I selection.
- Mypy strict check: `mypy --no-incremental quant_nanggroe` **FAILED with 5,924 errors across 725 files** (1,061 source files checked). This is substantial existing type debt; no broad suppressions or weakening of strict settings were applied. Prioritize execution/risk/API boundary modules and progressively add typed adapters.

## Repository quality gate

`python scripts/quality_gate.py`: **PASS**, exit 0. It ran the compile gate (1,511 Python files, 0 parse failures), path portability gate (0 violations; 2 allowlisted), permission evidence gate (`No strategies in ledger`), and order-send gate (PASS). This does not replace strict Mypy or full runtime readiness.

## Critical type-check slice

`mypy --no-incremental --follow-imports=silent quant_nanggroe/api/routes/brokers.py quant_nanggroe/api/routes/trading.py quant_nanggroe/engine/execution/manager.py quant_nanggroe/engine/execution/base.py`: **55 errors in 3 files** (4 source files checked). The broad strict run remains 5,924 errors across 725 files. These are tracked as type-debt work, not hidden by suppressions.

- Python/Rust drawdown parity: `pytest -q tests/test_drawdown_rust_parity.py -rs` — **27 passed**, exit 0. This is limited to the drawdown parity suite; broader ABI/function parity remains open.

## Dashboard verification after current OMP UI merge

- Vitest: **508 passed**, 55 test files, exit 0. This includes the Colony → Agents compatibility redirect test and the registry-only agent liveness test.
- TypeScript: `tsc --noEmit --incremental false` passed, exit 0.
- ESLint: 0 errors, 113 warnings. Two newly introduced unused imports in `agents/page.tsx` were removed; the remaining warnings are tracked for cleanup.
- One React missing-key warning remains during `landing-ticker-unmeasured.test.tsx`; it does not fail the suite and still needs source isolation.

- Production dashboard build: `npm run build` passed, exit 0. Next.js 16.3.5 compiled, typechecked, generated all 55 static pages, and listed all 46 app routes plus 11 Next.js API handlers.
- Dependency tree: `npm ls --depth=0` passed with no missing or invalid top-level dependencies.

## Final dashboard verification after UNKNOWN agent-state correction

- Vitest: **509 passed**, 55 test files, exit 0.
- TypeScript: passed after adding explicit `unknown` to agent status/emotion types and removing unused imports.
- ESLint: 0 errors / 113 warnings.
- Production build: passed after the same changes; Next.js 16.3.5 compiled, typechecked, and generated all 55 static pages.
- Remaining dashboard warning: one React missing-key warning during landing page tests; it does not fail tests/build and is still open for source isolation.
