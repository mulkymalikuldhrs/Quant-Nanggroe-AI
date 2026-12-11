# T8.1 — Full verification rerun (2026-12-02)

Owner: OMP (AGENTS §15). Branch `reconstruct_rust`. Base commit before this run
`7070102f38`; fix commit produced by this wave `be8d8be229`.

This file replaces the lost `D:\...\audit-2026-10-23\T8.1-verify.md`. It records
only commands that were executed in this checkout, with their observed output.

## 1. Suite result

```text
cd C:/qna_main
PYTHONPATH= .venv/Scripts/python.exe -m pytest tests/ quant_nanggroe/tests/ \
  -q --basetemp C:/tmp/qna-pytest-w5h -p no:cacheprovider
```

Observed:

```text
3236 passed, 9 skipped, 90 warnings, 3 subtests passed in 374.38s (0:06:14)
PYTEST_EXIT:0
```

Log: `C:/tmp/pytest_w5h.log` (host-local, not committed). This is a full run,
not a sample. The first non-green runs in this wave exposed eight isolation
defects (settings `lru_cache`, stale journal count, five risk-stub fakes missing
`check_total_concentration`, a time-pinned self-eval fixture, a stale root-file
allowlist, and an equivalent-looking assertion the integrity meta-test rejects);
each was repaired at its source, not skipped or xfailed.

Known non-failures in the same log: 90 warnings, all third-party/deprecation
(`pytest_asyncio` loop-scope, NumPy empty-slice in `test_dcc_garch`).

## 2. Repository gates

| Gate | Command | Observed |
|---|---|---|
| truth regenerate | `.venv/Scripts/python.exe scripts/verify_truth.py` | `wrote TRUTH.md`; `live_py=1406 parse_fail=0 strategies=97 pages=43 fab_docs=0 ahead=1` |
| truth check | `.venv/Scripts/python.exe scripts/verify_truth.py --check` | `TRUTH.md up to date`; exit 0 |
| plan lint | `.venv/Scripts/python.exe plan/plan_lint.py` | `RESULT: PASS`; 180 tasks, 156 done at run time; 14 WARN (unmapped readiness domains), 0 errors |
| quality gate | `.venv/Scripts/python.exe scripts/quality_gate.py` | `COMPILE GATE: PASS - 1406 files, 0 failures`; `PATH GATE: PASS - 0 violations (allowlisted: 2)`; `ORDER_SEND GATE: PASS`; exit 0 |
| imports | `.venv/Scripts/python.exe scripts/check_imports.py` | `clean -- no module imports an undefined package name`; exit 0 |
| phantom imports | `.venv/Scripts/python.exe scripts/phantom_gate.py` | `PASS - no new phantom imports`; 0 phantom symbols, 9 unevaluable dynamic re-exports; exit 0 |
| repo hygiene | `.venv/Scripts/python.exe scripts/repo_hygiene_gate.py` | `RESULT: 50/50 checks passed`; exit 0 |
| graph leak | `.venv/Scripts/python.exe scripts/graph_filter.py --check` | `31307 -> 31307 (-0)` nodes, `61022 -> 61022 (-0)` edges; `verified: no archived paths remain in graph.json`; exit 0 |

The first `quality_gate.py` run in this wave failed on a `D:\...` literal in
`tests/test_entrypoint_kill_switch.py` (the regression guard's own docstring and
assertion). The guard now builds the forbidden prefix at runtime without
embedding the path literal; the gate then passed. No allowlist was widened.

## 3. Excluded / unverified in this run

- **mypy**: `bash scripts/ci_local.sh` still cannot be green. `pyproject.toml`
  sets `strict = true` and the CI mypy step reports 5704 pre-existing errors in
  700 files. The contract was not weakened. This is recorded as pre-existing
  debt in `plan/reports/q_gates/T7_3_SECRET_SCAN_2026-12-02.md`; T7.3 remains
  blocked on a founder decision (typing remediation/exclusion) plus credential
  rotation.
- **Live broker, live capital, demo execution**: not exercised. Capital is
  **NO-GO**. No broker credentials or funded accounts were used.
- **Dashboard Vitest**: not part of this command set; tracked separately under
  T9.2.
- `TRUTH.md` was regenerated before the commit; `ahead=1` reflects the
  pre-existing unpushed commit `7070102f38`, not this run.

## 4. Worktree state at acceptance

- Fix commit `be8d8be229` contains only intended paths: `.gitleaks.toml`,
  `docs/REPO_LAYOUT.md`, the T7.3 scan report, `scripts/qna-watchdog.py`, seven
  test files, and regenerated `TRUTH.md`.
- `quant_nanggroe/engine/risk/kill_switch.py` remains modified and **uncommitted**
  — pre-existing founder work, deliberately excluded.
- No push performed. Push requires founder approval.

## Verdict

T8.1 acceptance is met on reproducible local evidence: full suite green, all
repository gates exit 0, graph has zero archived-path leak. The mypy/CI red
state is a pre-existing, separately tracked defect and is not hidden by this
result.
