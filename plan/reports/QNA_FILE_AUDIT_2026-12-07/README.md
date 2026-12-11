# QNA Full File Audit — 2026-12-07

Status: **IN PROGRESS — not a completion certificate**

Repository: `C:\qna_main`  
Audit direction: prepare the entire non-UI QNA backend for a Rust migration; retain the UI stack, but audit UI contracts, security, routing, and operational behavior.

## Scope and method

- Inventory and classify tracked, untracked, ignored first-party, generated, and external dependency files.
- Review API/authentication, execution/risk, persistence, strategy, agent/orchestration, data, Rust crates, UI proxy, configuration, tests, CI, and documentation.
- Use static analysis and isolated tests. No live broker orders, deployment, account changes, or production mutation were performed.
- Treat unknown behavior as unverified, not passed.
- Third-party dependency trees and caches are inventoried and assessed through manifests/lockfiles and tool checks; they are not represented as individually hand-reviewed source.

## Current high-priority findings

See [FINDINGS_REGISTER.md](FINDINGS_REGISTER.md). P1 issues remain open, including:
1. Local-mode authentication can be bypassed through the network-accessible Next.js proxy under default host binding.
2. Client-controlled `reduce_only` / `risk_reducing` flags bypass QNA execution permission and size checks without proving that an order reduces an existing position.
3. An execution worker hardcodes `allow_live=True`, overriding `QNA_LIVE_TRADING=0`.
4. Python and Rust drawdown snapshots do not preserve invalid-equity state; invalid restore data can clear a previously breached monitor.

## Current safety observations

- `QNA_LIVE_TRADING=0` is configured.
- `QNA_KILL_SWITCH_STATE_FILE` is configured.
- `QNA_AUTH_MODE=local` is configured; this is unsafe with the current proxy/default network binding combination.
- `QNA_BROKER_BACKEND=mt5x` is configured.
- `QNA_RISK_BACKEND` is unset; the application defaults to the Python drawdown backend.
- No listeners on dashboard/API ports 3000/8000 were present during the network exposure check.
- No live broker action was attempted.

## Verification snapshot

- Dashboard: 509 Vitest tests passed; TypeScript passed; production build passed; ESLint 0 errors / 113 warnings.
- QNA Rust risk kernel: 9 Rust tests passed; Python/Rust parity suite: 27 passed.
- External MT5X workspace: 88 Rust tests passed; rustfmt check passed; Clippy with warnings denied passed.
- External MT5X Python sidecar: 19 passed, 1 skipped (MetaTrader5 package is installed, so the missing-package fail-closed test path was skipped).
- Full QNA Python suite: current run in progress at the time this report was written.
- Prior recorded Python suite baseline: 3,475 passed / 37 failed / 13 skipped; this is historical, not the current run.
- `check_imports.py`: passed.
- `plan_lint.py` and `verify_truth.py --check`: previously failed; see status register.

## Non-goals

This report does not claim the repository is 100% complete, production-ready, or safe for live trading. Open findings must be fixed and independently verified before any GO decision.


## Additional static verification — 2026-12-07

- Independent Python AST syntax pass covered **1,491 first-party/test/adapter Python files with 0 parse failures** after removing the temporary audit helper. The helper itself had caused one false parse finding in an earlier heuristic report; it is no longer present.
- API route AST triage found 75 mutating POST/PUT/PATCH/DELETE handlers: 42 with a recognizable role/dependency signal and 33 requiring manual review. This is not a final authorization proof; detailed high-risk cases are recorded above.
- External MT5X Python sidecar tests: 19 passed, 1 skipped because the MetaTrader5 package is installed and the missing-package fail-closed path was not exercised on this host.


## Current quality-gate results

- Python AST parse: 1,491 files parsed, 0 syntax failures.
- Ruff: 5 I001 import-order errors (no automatic fixes applied).
- `check_imports.py`: PASS.
- `plan/plan_lint.py`: FAIL — 227 tasks, 205 done, 43 waves, 21 domains; T7.1 claims completion but `graphify-out/graph.json` and `graphify-out/GRAPH_REPORT.md` are missing.
- `verify_truth.py --check`: FAIL — `TRUTH.md` is stale relative to repository state (exit 1).
- During truth verification, startup diagnostics reported missing Kronos directory (momentum fallback), missing OpenTelemetry packages (no-op providers), and missing MUE-X strategy directory; 115/115 core strategy providers were wired.

- `forensic_phantom_imports.py` rerun after removing the temporary helper: 0 parse failures; 321 missing-third-party candidates and 285 orphan-module candidates. These are heuristic triage lists, not confirmed missing dependencies/dead code; dynamic discovery and optional integrations need review before any deletion.

- TODO/stub lexical triage: 263 marker hits across 104 files. The scan includes many UI input hints and intentional abstract/fail-closed shims; see STUB_TRIAGE.md for runtime-linkage review and porting cautions.


## Full Python suite — final result

- Command: `.venv\\Scripts\\python.exe -m pytest -q --disable-warnings --tb=short`
- Environment: `QNA_LIVE_TRADING=0`, `MT5X_ADAPTER=mock`, `MT5X_PERMISSION=read_only`, `QNA_RISK_BACKEND=python`, `QNA_SCHEDULER_ENABLED=0`.
- Result: **3,644 passed, 13 skipped, 117 warnings, 3 subtests passed; exit code 0**.
- Runtime: 1,018 seconds reported by the process wrapper (pytest's internal duration 1,005.61 seconds).
- No live broker action or order was attempted. The 117 warnings and 13 skip reasons still require separate classification.

- Current `mypy --strict --show-error-codes --no-incremental quant_nanggroe`: **1,142 errors across 171 files**; detailed UTF-16 log at `mypy_strict.log`. Historical 5,924/725 result used a broader/different scope and is not directly comparable.

- The current mypy log contains **0 strict errors** in the reviewed critical execution/risk boundary files: ExecutionManager, execution builder, broker/order API routes, drawdown/RiskManager, MT5X adapter, Colony ExecutionWorker, and AuthMiddleware. The 1,142 errors are concentrated elsewhere; this does not substitute for behavioral/security tests.

- `python -m pip check`: PASS, no broken requirements.

- npm production audit could not run: both `npm audit --omit=dev` and the `--ignore-scripts` retry were blocked before advisory lookup by npm error `EALLOWSCRIPTS` (project-scoped install policy). The resulting JSON contains an error object, not vulnerability metadata; **no conclusion about npm vulnerabilities is made**.

- QNA-owned `rust/qna-risk-core`: `cargo test --locked` 9/9 passed; `cargo fmt --check` passed; `cargo clippy --locked --all-targets -- -D warnings` failed with 8 findings (7 unsafe C-ABI functions missing `# Safety` docs; 1 boolean assert style finding). No Rust source changes were made.

- Dashboard WebSocket integration was verified with a temporary mock WS backend bound only to 127.0.0.1:8001 and Next dev bound only to 127.0.0.1:3001. A client connected to `ws://127.0.0.1:3001/api/ws/stream`, the Next proxy forwarded the Upgrade request to the backend, and the mock returned `MOCK_WS_OK`. Both temporary listeners were stopped and ports 3001/8001 were confirmed free afterward. The dashboard's active stream uses `quant_nanggroe/api/routes/ws.py`; the separate `engine/api/ws/market_stream.py` stub is not registered and is dormant.
