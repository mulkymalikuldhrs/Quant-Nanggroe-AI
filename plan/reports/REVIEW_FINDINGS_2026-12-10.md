# Review Findings — 2026-12-10 (post-fix WIP)

**Scope:** review of the uncommitted working tree on `reconstruct_rust` after the
2026-12-10 audit fixes (F-01..F-04). Read-only review plus fixture repair. No
commit, no permission/risk change, no live or paper trading.

**Status:** evidence report. Not a plan of record, not an authorization, not a
remediation claim. Capital remains **NO-GO**.

---

## 1. Verification actually run

| Check | Command | Result |
|---|---|---|
| F-01..F-04 control tests | `pytest tests/test_reduce_only_authority.py tests/test_mt5_exchange_identity_gate.py tests/test_evolution_broker_reconciled.py tests/test_oos_producer_lookahead.py tests/test_oos_provenance_gate.py tests/test_local_auth_bindings.py` | **32 passed** in 25.29s |
| Regression batch (14 files) | `pytest tests/test_copytrade_account_controls.py tests/test_copytrade.py tests/test_reduce_only_authority.py tests/test_live_order_path.py tests/test_order_send_routing.py tests/test_broker_kill_switch_gate.py tests/test_broker_modify_risk_gate.py tests/test_close_path_outcome.py tests/test_mt5_broker_size_gate.py tests/test_mt5_demo_account_scope.py tests/test_mt5x_broker.py tests/test_local_auth_bindings.py tests/test_weekly_secret_scan.py tests/test_windows_ops_scripts.py` | **183 passed, 4 failed, 1 skipped** before fixture repair; **187 passed, 1 skipped** after |
| Kill-switch drill suite | `pytest tests/test_windows_ops_scripts.py` | **17 passed** in 113.37s after fixture repair |
| Plan lint | `python plan/plan_lint.py` | **PASS** — 227 tasks, 208 done, 0 errors, 0 warnings |

### Fixture repair (not a behavior change)

`scripts/kill_switch_drill.py::_FakeBroker` had no `get_positions()`, so the new
fail-closed gateway correctly refused the drill's "risk-reducing" order
(`REDUCE_ONLY_UNPROVEN: broker positions are unreadable`). The drill now returns
one opposite position (`DRILL`, short 0.02) so the exit is provable. This makes
the drill exercise the real gate instead of bypassing it. The four previously
failing tests pass.

---

## 2. New finding — R-01: copytrade stop mandate trusts an unverified claim

**Severity:** P0 — risk/authority bypass on a live order path.

**Location:** `quant_nanggroe/engine/execution/manager.py:1660`
(`and not _requested_reduce_only`), with the flag set at `manager.py:1427`.

**Evidence:**

- In `execute_order_copytrade`, the block sets
  `_requested_reduce_only = bool(_order_meta.get("reduce_only"))` and then forces
  `_is_reduce_only = False`, with the comment: *"A copytrade broadcast has no
  single broker book to prove against. Treat every request as opening risk; a
  genuine close is still allowed by the normal gates, but it may not claim an
  exemption."*
- The risk-mandated stop propagation uses `not _requested_reduce_only`, i.e. the
  **client claim**, not the proven result. An unverified claim therefore skips
  the risk-mandated stop.
- `tests/test_copytrade_account_controls.py::test_mandated_sl_leaves_reduce_only_legs_alone`
  uses a `_Broker` whose `get_positions()` returns `[]` (empty book — no proof)
  and a BUY 0.01 order with `metadata["reduce_only"] = True`, then asserts the
  clone's `stop_loss in (None, 0)`. The test passes because it encodes the
  fail-open, not because the claim is genuine.
- Contrast: the non-copytrade path (`manager.py:960`) uses the proven
  `_is_reduce_only`, and `api/routes/orders.py` / `trading.py` re-prove before
  gating. The copytrade path is the outlier.

**Impact:** a copytrade broadcast that claims `reduce_only` while holding no
opposite position (wrong side, oversize, unreadable book, or a caller that sets
the flag) can trade without the risk-mandated stop. That is the same class of
bug as F-01, on a second order path.

**Recommended fix:** per-leg proof inside the copytrade loop — for each broker,
read that broker's book, call `verify_risk_reducing(order.side, order.quantity,
order.symbol, positions)`, and use the result for both the `risk_reducing`
argument and whether the risk-mandated stop is applied. An unreadable/empty/
same-side/oversize book must be treated as opening risk (stop applied). A
conservative stopgap is to use `_is_reduce_only` (always False in this path), but
that would also attach a stop to genuine closes, so per-leg proof is the correct
fix.

**Status:** OPEN — not patched. Awaiting owner decision because this changes
live-order gating semantics and requires the affected test to be corrected
(genuine-close fixture plus a negative test for an unverified claim).

---

## 3. Audit items still open (from `AUDIT_FINDINGS_2026-12-10.md`)

- F-05 **PARTIAL**: provenance sidecar and `audit_ohlcv` gate are wired, but
  `BTC-USD_1h.tradeable.csv` is `CORRUPT` with `venue_provenance: UNVERIFIED`;
  no v2 number is admission-eligible until re-ingestion with venue provenance.
- F-06 **OPEN**: no PBO/CSCV producer; DSR at three trials is plain PSR.
- F-07 remediation present in WIP: `PyPortfolioOpt` added as an optional
  `portfolio` extra; needs clean-install/import evidence and non-vacuous tests.
- F-08 remediation present in WIP: `pre_send_gates.py` and its test deleted;
  needs confirmation that no doc/order path cites it as live.
- F-09 **OPEN**: Rust `qna-execution`/`qna-order-gateway` remain libraries with
  no broker/persistence/reconciliation and no Python bridge.
- F-10 remediation partial in WIP: `.github/workflows/ci.yml` changed; the
  active-branch, health-contract, and Python-version items still need verification.
- F-11 **OPEN**: `scripts/graph_filter.py --check` still not a valid gate
  (no argument parser; mutates `graph.json`).

---

## 4. Remaining risks

- The WIP is large (132 files with content changes, ~2,634 insertions) and only
  a targeted batch has been run. A full suite, dashboard typecheck/tests, and
  `verify_truth.py`/quality gates are still required before any commit.
- The 21-specialist audit predates part of this WIP (live-mode gate, Rust ABI
  v3, portfolio extra, deletion of `pre_send_gates`); those changes need their
  own review.
- No commit was made. The working tree remains dirty and should be reviewed as a
  whole, not file-by-file, before any commit.

---

## 5. Standing statement

Capital remains **NO-GO**. No strategy is admitted. No live or paper trading was
started. R-01 is open and is the highest-risk item in this review.

---

## 6. Ledger init — 2026-12-10

`plan/qna_plan.json` was initialized with **W31 "Finalization follow-up: audit
remediation verification"** and six tasks:

- `R-01` — fix the copytrade unverified `reduce_only` claim (P0, pending)
- `V-01` — full WIP verification before commit (blocked: two full pytest runs active)
- `A-01` — verify the F-07/F-08/F-10 remediations in WIP (pending)
- `F-05b` — re-ingest BTC-USD with venue provenance, remove random-volume injection (blocked on owner decision O5)
- `F-06` — implement PBO/CSCV producer and deflated DSR (pending)
- `F-11` — replace `graph_filter.py --check` with `graph_gate.py` + `check_graph_report.py` (pending, depends on F-06)

`plan/plan_lint.py`: **PASS** — 233 tasks, 208 done, 44 waves, 0 errors, 6
warnings (the six new tasks are not yet mapped to a readiness domain). The
pre-existing W7/task checklist commands were concurrently switched from
`graph_filter.py --check` to `graph_gate.py && check_graph_report.py`; those
changes were preserved, not overwritten. No commit was made.

---

## 7. Init script fixes — 2026-12-10

`scripts/auto-init.sh` had two init defects:

- Step 8 verified `from quant_nanggroe import QNA_VERSION`, which does not exist (`__version__ = "8.2.0"`), so it always printed a warning even though the import succeeded.
- Quick start referenced `bash scripts/auto-audit.sh` (does not exist; `auto-review.sh` does) and `bash qna-paper.sh` (does not exist).

Changes:
- Step 8 now imports `quant_nanggroe` and reads `__version__`; a failed import exits 1 instead of warning.
- Quick start uses `auto-review.sh` and `python scripts/qnai.py --help`.

Verified: `bash -n scripts/auto-init.sh` passes; the fixed import command prints
`QNA v8.2.0 - import OK`.

Remaining finding: `scripts/qnai.py` maps `paper start|stop|status` to
`qna-paper.sh`, `qna-stop.sh`, `qna-status.sh`, none of which exist, so
`qnai paper start` fails with "script not found". Not patched: the canonical
paper launcher is not established; guessing one risks starting the wrong runtime.

---

## 8. Full-suite verification — 2026-12-10

Three runs on the WIP tree:

- `logs/qa/full_20261210.log`: **7 failed, 3684 passed, 13 skipped** (561.08s).
  This run is **not a valid snapshot**: `tests/test_order_send_routing.py`,
  `tests/test_wf_check_evidence.py`, `tests/test_autonomous_wiring_fixes.py`,
  `tests/test_alpaca_gate_fires.py` and `order_gateway.py` were modified at
  06:13:21-06:14:07, inside the run window (06:09:41-06:19:02). The failures
  include a stale expectation for the deleted `pre_send_gates.py` and a cancel
  refused by the newly changed gateway, i.e. the run mixed pre- and post-edit
  files.
- `logs/qa/fail_20261210.log`: the same 7 tests rerun together, **7 passed in
  26.91s**. The failures are not reproducible against the current files in that
  subset.
- `logs/qa/full_20261210_b.log`: second full run stopped at 89% by the 600s
  foreground limit before a summary; no result.

Conclusion: **no confirmed full-suite regression**. The clean background rerun
on the stable tree is green:

- `logs/qa/full_20261210_c.log`: **3692 passed, 13 skipped, 90 warnings,
  3 subtests passed in 653.07s, exit 0**.

The earlier 7 failures were artifacts of the mid-run edit mix, not current code.
WIP full-suite status: **green**.

---

## 9. Dashboard and quality gate — 2026-12-10

- `npm ci` in `dashboard/`: 557 packages, exit 0 (`logs/qa/npm_ci_20261210.log`).
- `npx tsc --noEmit -p tsconfig.json`: exit 0 (`logs/qa/dashboard_tsc_20261210.log`).
- `npx vitest run`: **55 files / 509 tests passed** (`logs/qa/dashboard_vitest_20261210.log`).
- `scripts/quality_gate.py`: **PASS** — COMPILE 1560 files/0 failures, PATH 0
  violations (2 allowlisted), ORDER_SEND PASS (`logs/qa/quality_gate_20261210.log`).

`V-01` is now **done** with these four log files as evidence. `plan_lint.py`:
PASS — 233 tasks, 209 done, 44 waves, 0 errors, 6 warnings (the six new tasks
are still not mapped to a readiness domain).
---

## 10. R-01 — copytrade claimed `reduce_only` skipped the mandated stop

`execute_order_copytrade` sets `_is_reduce_only = False` because a broadcast has
no single broker book, then still used the *claimed* `reduce_only` metadata to
exempt each leg from `stop_loss_required_pct`. A caller could therefore claim a
close and have every leg trade stop-less.

Fix: the mandate is no longer gated on any reduce-only claim; every BUY/SELL
leg receives the risk-mandated stop. The claim remains only for the
`REDUCE_ONLY_UNPROVEN` warning.

Evidence: `QNA_LIVE_TRADING=0 .venv/Scripts/python.exe -m pytest
tests/test_copytrade_account_controls.py -q -p no:cacheprovider` → **7 passed**.
The former test `test_mandated_sl_leaves_reduce_only_legs_alone` is replaced by
`test_claimed_reduce_only_does_not_skip_the_mandated_stop`, which asserts the
clone carries a positive stop.
