# HERMES Independent Review 2026-12-03

Independent, read-only adversarial verification of the 2026-12-03 API-hardening
session. Reviewer: Hermes. Executor: OMP (report only; no implementation).

> **Post-hoc annotation, added 2026-12-04.** This note is not part of the
> original review. The `dcc7f60b` HEAD below is the historical state the review
> examined, not the current repository. The report is retained as evidence of
> that session; current measurements are in `TRUTH.md` and the graph gate. Do
> not read its counts as the present tree.

---

## 1. Environment block

- Branch: `reconstruct_rust`
- HEAD: `dcc7f60ba430a53abc6c87a54ed1e475142f92e0` (19 ahead of origin/,
  not pushed)
- `git status --short --branch`:
  `## reconstruct_rust...origin/reconstruct_rust [ahead 19]`
- Modified (22): AGENTS.md, TRUTH.md, WATCHDOG.yml, 8 graph artifacts,
  plan/UNIFIED_MASTER_PLAN.md, plan/qna_plan.json,
  quant_nanggroe/accounts/connections.py, quant_nanggroe/api/routes/accounts.py,
  quant_nanggroe/api/routes/credentials.py, quant_nanggroe/connectors/mt5x_broker.py,
  quant_nanggroe/engine/risk/kill_switch.py,
  scripts/forensic_phantom_imports.py, scripts/phantom_gate.py,
  scripts/quality_gate.py, scripts/verify_truth.py,
  tests/test_account_connections.py, tests/test_p1_14_windows_acl.py
- Untracked: .tmp/, temp_audit/, scratchpad/, plan/reports/W25_API_HARDENING_2026-12-03.md
- Report generated: 2026-12-03 03:03 UTC
- Env for all python runs: `env -u QNA_LIVE_TRADING` (capital NO-GO enforced)

---

## 2. Per-fix verdicts

| # | Fix | Files | Verdict | Evidence | Reason |
|---|-----|-------|---------|----------|--------|
| 1 | T25.1 credentials broker-guard | credentials.py:323-335 | **PASS** | `pytest` 55 passed (exit 0) | Guard `if "brokers" in body: raise HTTPException(400)` runs before `_load()` (line 334); test asserts 400 + store untouched. |
| 2 | T25.2 update_connection restore | accounts.py:263-284 | **PASS / residual risk** | tests pass | Restore uses same conn_id/config/`em` namespace and restores prior registration on re-register failure. See §3.2 residual. |
| 3 | T25.3 _discover_mt5 fail-closed | connections.py:375-406 | **PASS** | tests pass | `type=="mt5"` (L400) + `role!="data_only"` (L402) + `verdict.get("may_trade")` (L404). Absent `type`/`role` collapse to non-executable. |
| 4 | T25.4 connect() identity check | mt5x_broker.py:270-306 | **FAIL** | code + review | `int()` on snapshot login (L287) raises ValueError on non-numeric input instead of `MT5XRefused`; empty configured login skips the mismatch check while still overwriting (L289-296). |
| 5 | Scanner submodule-import fix | scripts/forensic_phantom_imports.py | **PASS** | phantom_import_report.json | Orphans 294→265 (matches TIDY_LOG); `imported_by` is a `defaultdict(set)` so no double-count; first_party_phantom 0, parse_failures []. |
| 6 | New tests T25.1-T25.5 | tests/test_account_connections.py | **PASS** | tests pass | All 5 assert specific pre-fix behaviour that the fix changes; none tautological. |

---

## 3. Bypass / residual analysis

### 3.1 T25.1 credentials guard (credentials.py:329-332)

- Guard is a lexical `if "brokers" in body:` checked BEFORE `_load()` /
  `_preserve_omitted_secrets` / `_save`. Any body carrying the exact key
  `"brokers"` is rejected with HTTP 400 before any state load/write. The
  threat model (`brokers[]` rewrite through /api/credentials) is closed.
- Bypass candidates ruled out:
  - *Other key spellings* (`brokers_list`, `brokersJson`, `brokers `, ...)
    do not match the exact `"brokers"` key. They would land in
    `current.update(body)` as new top-level keys, not merged into `brokers[]`.
    They cannot rewrite the broker records.
  - *Nested payload* (`{"auth": {"brokers": [...]}}`) does not contain the
    exact key `"brokers"` at top level, so the guard passes; the merge loop
    (`_preserve_omitted_secrets`) only merges list items by `id` into the
    `brokers` collection, so a nested `brokers` is not folded into the
    broker records. No rewrite.
  - *Route aliases*: the guard is inside the shared `update_credentials`
    function; any route calling it inherits the guard. No alternate route
    was found that bypasses it (verified `def update_credentials` is the
    single writer).
- Conclusion: the guard is effective for the stated threat. No bypass found.

### 3.2 T25.2 update_connection restore (accounts.py:263-284)

- Restore is exact in three respects: the same `conn_id` (`before =
  service.get_connection(conn_id)` at L268), the same prior config
  (`before` = pre-edit record), and the same manager namespace
  (`em` from `_register_exchange_manager(request)`). On a failed
  re-register, `service.register_connection(em, before)` puts the old
  working registration back before re-raising. The failure path does
  **not** leave a dropped `conn_<id>`.
- Residual risks:
  - *(a) Non-Exception window.* The inner `except Exception` (L276) only
    catches `Exception`. A `BaseException` (KeyboardInterrupt, SystemExit)
    or an async raises during `register_connection` are not caught, the
    inner restore is skipped, and `before` is not re-registered. The
    connection is then missing from the EM.
  - *(b) Lost edit.* If `service.update_connection` (L271) succeeds and
    only `register` (L274) fails, the restore at L279 re-registers the
    **old** `before` record. The user's edit is applied to the store but
    the old registration is restored — the successful update is silently
    discarded.
  - *(c) Unregister<->register window.* Between `unregister_connection`
    (L273) and `register_connection` (L274) the connection is absent from
    the EM. A concurrent request (`monitor_connection`, `get_connection`,
    `test`) could observe a missing connection during that window.
- Test confirmation: `test_patch_invalid_payload_keeps_registration`
  shows a *failed update* keeps the registration, but it monkeypatches
  `update_connection` so the store edit never partially applies. Cases
  (a), (b), (c) are not covered.

### 3.3 T25.3 _discover_mt5 fail-closed (connections.py:392-404)

- `record.get("type") == "mt5"` → absent `type` (None) is False.
- `role = str(record.get("role") or "data_only").strip().lower()` →
  absent `role` becomes `"data_only"`, so `role != "data_only"` is False.
- `verdict` is always a dict (from `_verdict`, L180); `verdict.get("may_trade")`
  is therefore safe. Absent/non-MT5 records get `may_trade: True` from
  `_verdict` (L184) but the `type=="mt5"` gate precedes it.
- Residual: a non-string `role` (e.g. a dict/list from a malformed store
  row) is stringified (`str({...})`) and will not equal `"data_only"`, so
  such a row could be reported `execution_eligible` True. In practice the
  store's `role` is a string; the T25.3 test only covers `data_only` and
  `failover`. Net verdict: fail-closed in the documented cases; theoretical
  non-string-role bypass not exercised by tests.

### 3.4 T25.4 connect() identity check (mt5x_broker.py:287-296) — FAIL

- **Malformed non-numeric login raises `ValueError`**, not `MT5XRefused`.
  `snap_login = int(self._last_account.get("login") or 0)` (L287) executes
  the cast before any comparison. A snapshot login of `"abc"` or `None`-
  convertible garbage propagates as an unhandled `ValueError` up the call
  stack (the caller, not a controlled refusal, is on the hot path). This
  invalidates the claim "raises `MT5XRefused(code=\"identity_mismatch\")"`
  for every mismatch input.
- **Empty configured login skips the check while still overwriting.**
  The guard is
  `(self.login and snap_login and snap_login != int(self.login))`.
  If `self.login` is 0/""/None, the whole `if` is False and the mismatch
  is not detected. Line 301 then executes
  `self.login = snap_login or self.login` — the configured login is
  silently replaced by the gateway snapshot's login. The server branch
  has the identical pattern (L291-292, L302).
- Comparison order is correct: the snapshot values are computed and
  compared (L287-296) before the assignment (L301-302). The defect is the
  cast (L287) and the falsy-`self.login`/`self.server` gating, not the
  ordering.

### 3.5 Scanner double-count / false phantoms (scripts/forensic_phantom_imports.py)

- `imported_by` is a `defaultdict(set)`; `imported_by[n].add(rel)` is a
  set add, so the same module imported by the same file multiple times is
  counted once. No double-counting.
- The new `from pkg import sub` branch (L168-172) appends `pkg.sub` only
  when `sub in mod_index` **or** `REPO / Path(*sub.split(".")).is_dir()`.
  `from pkg import symbol` (a real symbol, no directory) is correctly left
  out. `from pkg import sub` where `pkg/sub` is a real directory (even a
  namespace package without `__init__.py`) is added — a sound proxy, not
  a false phantom.
- Measured: 294 → 265 orphans, matching `docs/TIDY_LOG_2026-12-03.md`.
  First-party phantom 0, parse failures [], report `main` 2, 1431 py_files.
- No false phantoms and no double-counting confirmed.

### 3.6 Tests (tests/test_account_connections.py)

- All five new tests assert specific pre-fix behaviour that the fix
  changes; all fail on the removed/prior code:
  - `test_credentials_put_rejects_broker_body` — pre-fix the store would
    merge `{"brokers":[...]}` into the credential store (request would be
    200 and the store would be modified).
  - `test_patch_invalid_payload_keeps_registration` — pre-fix a failed
    update unregistered the previous registration (manager items emptied).
  - `test_mt5_discovery_requires_role_above_data_only` — pre-fix
    `execution_eligible` was `may_trade and enabled`, so `data_only` with
    `may_trade=True` was executable.
  - `test_mt5x_connect_refuses_identity_mismatch` — pre-fix login/server
    were overwritten from the snapshot with no refusal, so login would
    change from 111 to 222.
  - `test_mt5_monitor_never_touches_exchange_manager` — pre-fix the MT5
    monitor path could route through the EM.
- None are tautological (each asserts a distinct, pre-fix-dependent
  invariant). All pass.

---

## 4. Residual risks and false claims in reviewed documents

### 4.1 Residual risks (code)

1. `mt5x_broker.py:287` — `int()` on snapshot login raises `ValueError`
   instead of controlled `MT5XRefused` for non-numeric input.
2. `mt5x_broker.py:289-296` — empty configured login/server skips the
   mismatch check yet the assignments (L301, L302) still overwrite the
   value.
3. `accounts.py:276` — inner restore catches only `Exception`; `BaseException`
   during re-register skips the restore (connection missing from EM).
4. `accounts.py:271-279` — if the edit applies but re-register fails, the
   restore puts back the *old* record, silently discarding the edit.
5. `connections.py:394` — non-string `role` stringifies and can pass the
   `role != "data_only"` gate (theoretical, untested).
6. `TRUTH.md` is stale in the current working tree: the file was
   regenerated at 2026-12-03 02:37 UTC and the check `verify_truth.py
   --check` now exits 1. Cause: the live tree gained the new report file
   (and the W25 test files) after that regeneration, changing the
   `live_md_files` count. This is a measurement side effect of the
   deliverable, not a source defect; TRUTH.md itself must not be edited.
   (See §4.2.)

### 4.2 False claims in docs/TIDY_LOG_2026-12-03.md and
    plan/reports/W25_API_HARDENING_2026-12-03.md

- **W25 report plan_lint claim is numerically wrong.**
  The report states:
  `→ 200 tasks, 184 done, 38 waves, 21 domains; 0 errors, 0 warnings (exit 0)`
  Actual run:
  `PLAN LINT — 201 tasks, 185 done, 38 waves, 21 domains / ERRORS: 0  WARNINGS: 0 /
   RESULT: PASS`
  The report under-counts by 1 task and 1 done. This is a documentation
  inaccuracy (the command and gate structure are right; only the counts
  differ).
- `docs/TIDY_LOG_2026-12-03.md` states orphans 294 → 265 and the report
  file confirms 265 orphans (first_party_phantom 0). The claim is
  accurate. The scanner correction (294→265) and triage tables (16/249/0)
  match the measured report.
- `docs/TIDY_LOG` §3 records `scratchpad` in the three script skip lists
  and the forensic scanner fix — all accurate and consistent with the
  current files.
- The W25 report does not list `verify_truth.py --check` among its
  "Commands and results", so there is no claim there to contradict; the
  verify_truth check is a separate baseline from the handoff context and
  currently exits 1 (TRUTH.md STALE, see §4.1.6). The W25 report's own
  commands and results (pytest 55 passed; plan_lint counts) are the only
  claims, and the pytest result is accurate, the plan_lint count is not.

---

## 5. Next actions (prioritized)

1. **mt5x_broker.py:287 — treat non-numeric snapshot login as a controlled
   refusal.** Wrap the `int()` cast in `try/except` and raise
   `MT5XRefused(..., code="identity_mismatch")` on `ValueError`. Ties to a
   precise defect; no ledger task yet.
2. **mt5x_broker.py:289-292 — empty configured login/server must not
   silently overwrite.** `self.login`/`self.server` empty means no
   mismatch is defined; the snapshot should NOT overwrite in that case.
   Same precise-defect class as #1.
3. **accounts.py:271-279 — restore consistency on update-then-register-fail.**
   On an edit that applied but re-register failed, either leave the new
   registration with the new config, or revert the store edit as one
   atomic action; do not re-register the *old* record. Also widen the
   inner `except Exception` to `except BaseException` so the prior
   registration is restored on non-Exception raises. Ties to T25.2.
4. **verify_truth.py EXCLUDE_DIRS — add untracked/operator scratch
   directories** (`.tmp_hermes_pytest`, `temp_audit`, `.tmp`) so the
   CI gate is robust to the measurement tooling's own scratch output.
   Ties to an existing gate-name; the `scratchpad` addition in TIDY_LOG
   shows the pattern.
5. **Documentation correction** — update
   `plan/reports/W25_API_HARDENING_2026-12-03.md` plan_lint counts
   (200/184 → 201/185) to match the measured output.
   Documentation only; no source change.

---

## 6. Commands actually run (evidence trail)

```
git status --short --branch        # ahead 19; 22 modified files
git rev-parse HEAD                 # dcc7f60ba430a53abc6c87a54ed1e475142f92e0
git diff --stat                    # 22 files, 700 insertions(+), 45 deletions(-)
PYTHONPATH=. env -u QNA_LIVE_TRADING .venv/Scripts/python.exe -m pytest \
  tests/test_account_connections.py tests/test_mt5x_broker.py tests/test_broker_accounts.py \
  -q -p no:cacheprovider --basetemp=.tmp_hermes_pytest
→ 55 passed in 7.26s (exit 0)
PYTHONPATH=. env -u QNA_LIVE_TRADING .venv/Scripts/python.exe plan/plan_lint.py
→ PLAN LINT — 201 tasks, 185 done, 38 waves, 21 domains / ERRORS: 0  WARNINGS: 0 /
  RESULT: PASS (exit 0)
PYTHONPATH=. env -u QNA_LIVE_TRADING .venv/Scripts/python.exe scripts/verify_truth.py --check
→ TRUTH.md STALE — repo state changed (exit 1)
PYTHONPATH=. env -u QNA_LIVE_TRADING .venv/Scripts/python.exe scripts/quality_gate.py
→ COMPILE GATE: PASS / PATH GATE: PASS / ... / QG_EXIT=0
PYTHONPATH=. env -u QNA_LIVE_TRADING .venv/Scripts/python.exe scripts/phantom_gate.py
→ PHANTOM GATE: PASS - no new phantom imports (exit 0)
PYTHONPATH=. env -u QNA_LIVE_TRADING .venv/Scripts/python.exe scripts/check_imports.py
→ check_imports: clean (exit 0)
cd dashboard && npx tsc --noEmit → TSC_EXIT=0
```

## 7. Final statement

All six reviewed fixes are **PASS** except T25.4 (connect() identity check):
the new `int()` cast and the falsy-`login`/`server` gating leave real
bypass inputs (non-numeric snapshot login → `ValueError`; empty configured
login/server → overwrite without a mismatch). T25.1, T25.2, T25.3 and the
scanner change are sound; T25.2's restore has residual non-Exception /
lost-edit windows that the new tests do not cover. The W25 report's
plan_lint figures (200/184) do not match the measured output (201/185).

- Report path: `plan/reports/HERMES_INDEPENDENT_REVIEW_2026-12-03.md`
- FAIL items: T25.4 (mt5x_broker.py identity/identity-mismatch control)
  — 2 sub-defects (ValueError on non-numeric login; empty configured
  login/server skips check while overwriting).
