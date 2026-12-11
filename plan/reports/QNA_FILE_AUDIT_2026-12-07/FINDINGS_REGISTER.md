# QNA Findings Register — 2026-12-07

Severity: P1 = security/safety/capital-risk blocker; P2 = significant correctness, integrity, or operability issue; P3 = maintainability/quality debt. Statuses below reflect evidence gathered in this audit pass, not remediation completion.

## P1 — Open blockers

### QNA-AUD-001 — Network-accessible dashboard proxy can inherit local ADMIN
**Status:** CONFIRMED DESIGN PATH; current listeners were absent  
**Evidence:**
- `.env`: `QNA_AUTH_MODE=local`.
- `quant_nanggroe/api/middleware.py`: local mode grants the local role based on `request.client.host` being loopback; forwarded client identity is not used as a trusted proxy boundary.
- `dashboard/src/proxy.ts`: browser API requests are proxied server-side to the loopback FastAPI URL; caller credential is optional and the proxy does not enforce a session/authentication requirement.
- `dashboard/src/app/api/qna-status/route.ts`, `notifications/route.ts`, and `logs/export/route.ts`: local route handlers do not enforce authentication themselves.
- `dashboard/package.json`: `dev` and `start` use Next defaults without a loopback hostname. Next CLI help reports the default hostname as `0.0.0.0`.
- `scripts/qnai.py`: API launcher binds `0.0.0.0`.
**Impact:** If the dashboard is reachable from a LAN or other network, a remote browser can reach the Next proxy; FastAPI sees the proxy's loopback connection and local mode can grant ADMIN when no caller credential is supplied. Local Next handlers also expose local status/log/notification data without auth. The rate limiter likewise sees the proxy as loopback.
**Current mitigation/qualification:** No listeners on ports 3000/8000 were active during the check. This is a deployment/configuration exposure, not evidence of an active intrusion.
**Required closure:** Bind dashboard and API to loopback for local mode OR remove local bypass behind proxy; enforce authentication at the Next proxy and all local handlers; implement trusted-proxy client identity correctly; add tests for remote-origin requests through proxy; verify default launch scripts and firewall behavior.

### QNA-AUD-002 — Client-controlled reduce-only flags bypass execution gates
**Status:** CONFIRMED CODE PATH; fake-broker reproduction for generic order gateway  
**Evidence:**
- `quant_nanggroe/api/routes/orders.py`: request schema accepts `risk_reducing`; endpoint forwards the client value to `send_order_request`.
- `quant_nanggroe/api/routes/brokers.py`: order payload accepts `reduce_only` and copies it into order metadata.
- `quant_nanggroe/engine/execution/manager.py`: `metadata.reduce_only` is trusted as risk-reducing intent and skips risk/permission checks; no server-side proof of opposite-side position and bounded close quantity is performed.
- `quant_nanggroe/connectors/mt5x_broker.py`: metadata `reduce_only` is treated as risk-reducing and bypasses QNA permission/size gates, but the adapter submits a normal BUY/SELL command rather than a verified reduce-only/close operation.
- Existing tests validate that a caller-supplied risk-reducing flag is allowed through gates; they do not prove the submitted order reduces a real existing position.
**Reproduction:** A local fake broker was passed to `send_order_request`. With `risk_reducing=False`, the call was refused. With `risk_reducing=True`, the fake broker's `order_send` was called despite no strategy, unknown account type, no risk manager, and `can_trade() == False`. No real broker was contacted.
**Impact:** A client can label a risk-increasing order as risk-reducing and bypass QNA's permission and size gates. Actual venue acceptance still depends on the broker/gateway's independent policy, but QNA's safety boundary is invalid.
**Required closure:** Never trust a client-supplied reduce-only boolean. Derive reduction from server-side positions, direction, and volume; use dedicated close/modify/cancel operations; reject generic BUY/SELL with reduce-only metadata; add route-level adversarial tests for no-position, same-side, oversized, partial-close, and stale-position cases.

### QNA-AUD-003 — ExecutionWorker overrides the live-trading environment gate
**Status:** CONFIRMED CODE PATH; currently latent behind Colony endpoint defect  
**Evidence:**
- `quant_nanggroe/engine/execution/builder.py`: explicit `allow_live=True` overrides the `QNA_LIVE_TRADING` environment default.
- `quant_nanggroe/engine/colony/worker.py`: `ExecutionWorker.execute()` calls `build_execution_manager(allow_live=True)` unconditionally and copies task parameter `reduce_only` into order metadata.
- `quant_nanggroe/api/routes/colony.py`: Colony task creation/run has no role guard.
- `quant_nanggroe/api/routes/colony.py`: run handler calls `asyncio.run()` from an async FastAPI handler, which raises because an event loop is already running; this currently prevents this API path from completing.
- `.env`: `QNA_LIVE_TRADING=0`.
**Impact:** If the worker is invoked through a functional path, it can wire live-capable execution despite the configured live-off flag. Combined with caller-controlled `reduce_only`, it may bypass further gates.
**Required closure:** Make the environment/central live policy an unoverrideable final gate at execution submission; remove unconditional `allow_live=True`; require Trader/Admin authorization for execution tasks; derive risk reduction server-side. Fix the async handler only after these controls are secured.

### QNA-AUD-004 — Drawdown invalid-equity state is lost across snapshots/restores
**Status:** REPRODUCED IN PYTHON AND RUST  
**Evidence:**
- `quant_nanggroe/engine/risk/drawdown.py`: invalid equity sets an in-memory invalid flag; snapshot omits that flag; restore treats non-finite/missing current equity as peak equity.
- `quant_nanggroe/engine/risk/rust_drawdown.py` and `rust/qna-risk-core/src/lib.rs`: same state omission/fallback behavior in the FFI snapshot contract.
- `quant_nanggroe/engine/risk/manager.py`: persisted drawdown snapshots are restored during startup.
- `tests/test_drawdown_rust_parity.py`: zero-peak test checks division safety but does not assert fail-closed breach; invalid-current restore case is not covered.
**Reproduction:** For both backends, normal equity followed by `update(NaN)` reports breach. Snapshot then restore into a new monitor produces `breached=False` and `current_drawdown=0`. Separately, a monitor already breached at 20% accepted a snapshot with `current_equity=NaN` and cleared the breach.
**Additional edge cases:** initial equity 0 or negative reports no breach; constructor-level `max_drawdown=NaN` also reports no breach. The risk-config API range validator rejects NaN, which mitigates the configuration route, but the public constructors remain unvalidated.
**Current mitigation/qualification:** `QNA_KILL_SWITCH_STATE_FILE` is configured and RiskManager has a separate kill-switch persistence path; this reduces exposure if the kill switch is activated and persisted, but does not make the drawdown snapshot contract correct.
**Required closure:** Persist invalid-equity state in Python and Rust snapshot/FFI ABI; reject or mark invalid non-finite current equity; treat non-positive baseline as UNKNOWN/BREACHED until valid baseline; validate finite drawdown thresholds; add snapshot/restart parity tests and verify kill-switch persistence end-to-end.

### QNA-AUD-005 — Telegram channel send lacks role-level authorization
**Status:** CONFIRMED ROUTE CODE  
**Evidence:** `quant_nanggroe/api/routes/channels.py` send-message endpoint invokes the configured bridge without a Trader/Admin role check. The global AuthMiddleware authenticates API calls, but authentication alone does not establish authorization.
**Impact:** Any authenticated lower-privilege user may trigger an external Telegram message through the API.
**Required closure:** Require Admin (or explicitly approved role) and add Viewer/Analyst denial tests. Add rate limiting and audit attribution.

## P2 — Significant issues

### QNA-AUD-006 — Colony route has invalid async orchestration and no role gate
**Status:** CONFIRMED CODE  
**Evidence:** `colony.py` uses `asyncio.run(orchestrator.run(...))` inside an async handler; `orchestrator.run` is async. Colony create/run routes do not enforce a role. ExecutionWorker is registered in the colony design and can create an ExecutionManager.
**Impact:** Current run route fails instead of executing; fixing only the async bug could expose execution tasks without appropriate authorization.
**Required closure:** Replace with `await`, add role checks, constrain allowed task types and worker capabilities, and test that viewer/analyst cannot dispatch execution.

### QNA-AUD-007 — Shared memory mutation routes lack role and user isolation
**Status:** CONFIRMED ROUTE DESIGN; full persistence isolation review pending  
**Evidence:** `quant_nanggroe/api/routes/memory.py` exposes store/delete/graph mutation routes without role checks; the module uses shared store access rather than an authenticated per-user namespace.
**Impact:** A lower-privilege authenticated user may poison or delete shared knowledge state.
**Required closure:** Define intended owner/tenant scope; enforce write/delete roles; add attribution, audit, and per-user or project scoping.

### QNA-AUD-008 — Channel configuration endpoint reports success without applying configuration
**Status:** CONFIRMED CODE  
**Evidence:** `quant_nanggroe/api/routes/channels.py` returns an updated/success response but does not persist or apply the submitted configuration.
**Impact:** UI/operator receives false confirmation; subsequent runtime behavior does not match reported state.
**Required closure:** Implement actual persistence/runtime update or return an explicit unsupported/not-implemented response.

### QNA-AUD-009 — Generic `/api/orders` route has stale broker contract and fabricated response fields
**Status:** CODE-CONTRACT ISSUE; runtime reachability depends on registered broker set  
**Evidence:** `orders.py` searches for a broker exposing in-process `order_send`; the selected MT5X CLI adapter exposes `place_order` rather than `order_send`. The route also creates a random UUID and returns `SENT` without validating broker retcode/ticket; list fallback creates synthetic IDs/timestamps for missing source fields.
**Impact:** With current MT5X backend this route is likely unavailable; if another broker exposes `order_send`, responses can misrepresent rejected/unknown broker results and make reconciliation/retry unsafe.
**Required closure:** Consolidate on one canonical execution interface; return actual broker ticket/status; distinguish UNKNOWN/REJECTED/SUBMITTED; never synthesize source IDs or timestamps.

### QNA-AUD-010 — MT5X external runtime is not pinned or reproducibly sourced
**Status:** CONFIRMED PROVENANCE GAP  
**Evidence:** `external/mt5x` is ignored by QNA Git, has no nested `.git` metadata, and contains the source, Cargo.lock, worker, and `bin/mt5x.exe`. QNA selects `QNA_BROKER_BACKEND=mt5x`. Source and binary report version 0.1.0, but no source commit or binary hash pin is enforced by QNA.
**Impact:** A fresh checkout/build cannot prove it is using the same audited binary/source. Local binary replacement is not detected.
**Required closure:** Pin upstream commit/release, vendor or submodule with license, record SHA-256 and build provenance, add binary version/hash verification and bootstrap instructions.

### QNA-AUD-011 — Unignored environment backup contains credential-named fields
**Status:** CONFIRMED HYGIENE RISK; values deliberately not recorded  
**Evidence:** `scratchpad/env.local.bak` is untracked and not ignored; it contains API/admin-key field names. Root `.env` and `dashboard/.env.local` are ignored. The `NEXT_PUBLIC_QNA_ADMIN_API_KEY` name is not referenced by dashboard source in the current search.
**Impact:** Accidental Git staging or sharing may expose local credentials.
**Required closure:** Move/remove only after owner review, add an exact ignore rule for local secret backups, run a dotfile-aware secret scan, and rotate only if exposure is confirmed.

### QNA-AUD-012 — Secret scanner misses dot-env files
**Status:** CONFIRMED TOOLING DEFECT  
**Evidence:** `scripts/forensic_layer5_security.py` uses suffix-based file selection; dotfiles such as `.env` have no suffix and are omitted.
**Impact:** “No secrets found” from this scanner cannot be relied on for environment files.
**Required closure:** Explicitly include `.env*`, credential backup names, TOML/YAML/JSON config, and add tests for hidden filenames.

### QNA-AUD-013 — Rust port status documents disagree
**Status:** CONFIRMED DOCUMENTATION DRIFT  
**Evidence:** `rust/PORT_MAP.md` still reports 0 of 138 units, while `rust/MAP.md` and parity tests record R1.1 drawdown work. `QNA_RISK_BACKEND` is unset, so runtime defaults to Python.
**Impact:** Port progress is not represented by one authoritative source; optional Rust kernel may be mistaken for a production cutover.
**Required closure:** Regenerate the port map from canonical coverage, record actual runtime activation, and reconcile all status documents.

### QNA-AUD-014 — Audit/coverage manifests are untracked and incomplete in scope
**Status:** CONFIRMED  
**Evidence:** `rust/COVERAGE.csv` and `rust/AUDIT_SLICES.csv` map 2,801 tracked files, but are untracked; they do not include 104 untracked files or 2,576 ignored files in the inventory walk.
**Impact:** Coverage evidence is not reproducible from committed state and does not represent the complete local workspace.
**Required closure:** Preserve the local manifests, decide which should become durable project artifacts, and extend inventory to untracked/ignored first-party and external runtime files.

### QNA-AUD-015 — Repository instruction sections conflict
**Status:** CONFIRMED DOCUMENTATION/GOVERNANCE ISSUE  
**Evidence:** `AGENTS.md` has older sections that prohibit subagents/OMP, a later amendment that allows 20+ workers, a subsequent OMP reauthorization, and a latest section limiting concurrent workers to three. The latest dated rule appears to govern, but stale contradictory instructions remain.
**Impact:** Agents can choose incompatible execution/concurrency policies and accidentally create concurrent writers.
**Required closure:** Consolidate one authoritative delegation policy and archive superseded amendments.

### QNA-AUD-016 — Dashboard API base environment fallback is not validated
**Status:** CONDITIONAL  
**Evidence:** `dashboard/src/lib/api-client.ts` validates the localStorage override but uses `NEXT_PUBLIC_API_URL` as a build-time fallback without applying the same origin allowlist. Current `dashboard/.env.local` value is blank.
**Impact:** If configured to an untrusted cross-origin URL, browser API credentials may be sent there.
**Required closure:** Apply the same trusted-origin validation to all API base sources; add cross-origin credential non-disclosure tests.

### QNA-AUD-017 — Missing telemetry and shared-state endpoints need authorization review
**Status:** OPEN REVIEW  
**Evidence:** `agents.run` and several memory/channel/colony routes are authenticated by global middleware but do not have route-level role checks. Local Next routes for status, notifications, logs, and export do not independently authorize.
**Impact:** Cost/resource abuse, data disclosure, or shared-state mutation depending on route.
**Required closure:** Complete route-by-route authorization matrix and test Viewer/Analyst/Trader/Admin permissions.

## P3 — Quality and maintenance

- Dashboard ESLint: 0 errors / 113 warnings; one non-failing missing-key React warning was observed in a prior landing test run.
- Python Ruff: 5 import-order (I001) findings in the prior audit pass.
- `plan_lint.py`: failed because graphify output artifacts were missing.
- `verify_truth.py --check`: failed due stale source-of-truth metrics.
- `mypy --strict`: prior recorded 5,924 errors across 725 files; current full re-run pending.
- `forensic_phantom_imports.py`: prior heuristic scan found 321 missing third-party imports, 285 orphan candidates, and 0 first-party phantom imports. These are candidates requiring dependency/entry-point validation, not confirmed defects.
- `forensic_layer0.py` was not run because it imports every module and can trigger import-time service/terminal initialization.
- One Python/Rust parity test run reported 27 passed; this proves parity of current behavior, not correctness of shared fail-open edge cases.


## Route authorization scan — 2026-12-07

An AST-based triage of `quant_nanggroe/api/routes` found **75 mutating POST/PUT/PATCH/DELETE handlers**. 42 had a recognizable role/dependency signal; 33 need manual review. This is a triage heuristic, not a proof of access policy.

Confirmed high-risk manual-review cases:
- `channels.py`: send-message handler has no Trader/Admin role check; update-config reports success without applying state.
- `colony.py`: create/run handlers have no role check; run currently fails because it calls `asyncio.run()` from an async handler.
- `memory.py`: shared store/delete/graph mutations have no role check or per-user namespace.
- `agents.py`: `/run` has no role check and can invoke the trading analysis graph/LLM; review rate/cost and tool boundaries.
- `credentials.py`: connection-test endpoint has no explicit role signal; verify that testing stored credentials is restricted to Admin.
- `rl.py`: training endpoint has no explicit role signal; resource-intensive training should be permissioned/rate-limited.

The existing `tests/test_api_local_auth_mode.py` tests direct loopback acceptance and direct non-loopback rejection. It does **not** test the Next.js proxy case where a remote browser is converted into a loopback FastAPI request. No proxy-level authentication regression test was found in the dashboard test search.

**Additional safe reproduction:** Using the existing `_app(local_mode=True)` test fixture with the simulated backend peer set to `127.0.0.1`, I sent `X-Forwarded-For: 203.0.113.9` and `X-Real-IP: 203.0.113.9`. Response was HTTP 200 with `user_id=local`, `role=admin`. This confirms forwarded remote identity is ignored. No network listener or remote host was used.


### QNA-AUD-018 — Dormant LiveState manager is not cross-process safe and defaults corrupt state to within_limits
**Status:** REPRODUCED; no active production callers found outside compatibility wrappers/exports
**Evidence:** `quant_nanggroe/engine/state/state_manager.py` accepts `state_dir` but reads/writes class-level `STATE_FILE` and `LOCK_FILE`, ignoring the instance directory. Its “file-based locking” only writes a PID to a lock file; it does not acquire a cross-process lock. JSON parse failure resets cache to an empty dictionary, and `LiveState.is_risk_ok()` then defaults missing risk state to `within_limits`.
**Safe reproduction:** With class paths redirected to temporary directories, constructing StateManager with a different custom state_dir wrote to the class path and left the requested custom path empty. A malformed state file produced `is_risk_ok() == True` and `{'status': 'within_limits'}`. All test files were temporary; no live state file was touched.
**Runtime qualification:** Search found no direct production instantiation outside the state wrapper modules and package exports. Treat this as dormant unsafe code, not proof that the current execution path uses it.
**Required closure:** Either retire this legacy subsystem after caller/dependency proof, or use instance paths consistently, atomic writes, a real cross-process lock, schema/version validation, and UNKNOWN/BLOCKED defaults on missing/corrupt risk state before any production use or Rust port.

- Current mypy strict check on `quant_nanggroe`: 1,142 errors across 171 files. The prior 5,924/725 count came from a broader/different invocation; treat the two as separate baselines until scope is normalized.

**Build comparison:** A fresh `cargo build --locked --release --workspace` succeeded. Bundled/source-build SHA-256 values differ and sizes differ (8,935,424 vs 3,876,864 bytes), although both report 0.1.0 and top-level help output is identical. This may be build-flag/debug-symbol variation; it is not proof of tampering, but without a pinned release hash/build metadata QNA cannot establish binary provenance.

### QNA-AUD-019 — QNA Rust FFI crate fails strict Clippy documentation gate
**Status:** CONFIRMED
**Evidence:** `cargo test --locked` passes 9/9 and `cargo fmt --check` passes, but `cargo clippy --locked --all-targets -- -D warnings` exits 101: seven unsafe extern C functions in `rust/qna-risk-core/src/lib.rs` lack required `# Safety` documentation; one test uses `assert_eq!(bool, true)` instead of `assert!`.
**Impact:** The FFI pointer ownership/validity contract is not documented at the unsafe boundary. This is a port-quality and API-safety documentation blocker, not a test failure.
**Required closure:** Document pointer validity, ownership, lifetime, aliasing, and null behavior for each exported unsafe function; simplify the boolean assertion; rerun Clippy with warnings denied.

**Escalation path confirmed:** `POST /api/auth/token` is behind AuthMiddleware and creates a JWT from `request.state.user_id/user_role`. Under the proxy/local-mode path those are set to `local` / `ADMIN`, so the same unauthenticated browser can obtain a short-lived ADMIN JWT and then authenticate the WebSocket stream. The auth route itself correctly fails closed if identity/role is absent; the bypass occurs earlier in AuthMiddleware.
