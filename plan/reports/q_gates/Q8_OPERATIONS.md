# Q8_OPERATIONS.md — Backup/DR, Deployment, Soak, and UI Truth

Generated: 2026-11-25
Amended: 2026-11-26 — soak withdrawn; Q8.3 reopened
Amended: 2026-12-02 — DR rerun, hygiene gate green, UI truth test run; gate closed

## Disaster recovery drill

```
python scripts/disaster_recovery_drill.py --quick \
  --backup-dir plan/reports/q_gates/q8_drill
→ Drill Complete — Failures: 0, Critical: 0, exit 0 (20.0 s)
```

Phases observed:

| Phase | Result |
|-------|--------|
| Backup | created |
| Simulated loss | removed data |
| Recovery | ComplianceJournal absent (first-start), KillSwitch `can_trade=True`, strategy `dxy_momentum` OK |
| Verification | V1 cache dir exists; V2 0 CSV files (cache empty in this checkout); V3 can_trade True; V4 strategy importable |
| Restore | all files returned (0.1 s) |

Journal SHA-256 after restore:
`924c00292ff403c2b6242e30d56ddfb58f8f088e9d66efd9d4309c7b112f8537` — identical
to Q3, so the drill did not mutate the journal.

Caveat: V2 passed with **0 CSV files**, so the drill proves file restore and
service boot, not market-data recovery.

### Rerun — 2026-12-02

```
.venv/Scripts/python.exe scripts/disaster_recovery_drill.py --quick \
  --backup-dir plan/reports/q_gates/q8_drill
→ Backup complete — 10 path(s) saved
→ Destruction verified — all paths gone
→ Recovery: KillSwitch OK (can_trade=True), dxy_momentum OK
→ V1 True; V2 0 CSV files; V3 True; V4 True
→ Restore complete — all files returned
→ Drill Complete — Failures: 0, Critical: 0, exit 0 (27.3 s)
```

Same caveat applies: 0 cached CSVs in this checkout, so this is a backup /
restore / boot check, not market-data recovery.

## Soak / smoke

API started with a throwaway JWT secret, isolated kill-switch path, scheduler
disabled. No broker contacted; no order sent.

```
GET /health → 503
{"status":"degraded","kill_switch_active":false,
 "trading_permitted":false,"execution_backend":"unavailable"}
```

503 is correct: no admitted strategy and no execution backend. A 200 here would
be the defect.

```
python scripts/load_test.py --url http://127.0.0.1:8011 \
  --concurrent 2 --duration 10 --endpoints /metrics
```

> **Invalid — preserved as the raw run record.** This table used the old
> >= 500 error rule; every captured request was HTTP 429. See the correction
> below.

| Metric | Value |
|--------|-------|
| Duration | 10.02 s |
| Requests | 1,510 |
| Errors | 0 (0.00%) |
| Throughput | 150.64 req/s |
| P50 / P95 / P99 | 10.33 / 28.86 / 38.34 ms |
| Max | 64.14 ms |

Report: `plan/reports/q_gates/q8_load_report.json` (raw run; invalidated by
the correction below).

### Correction — 2026-11-26

The zero-error figure above is withdrawn. The captured soak service log is
entirely `HTTP 429 Too Many Requests` for `/metrics`; no 2xx response appears.
`scripts/load_test.py` counted only status >= 500 as an error, so every 429 was
recorded as a success. Under corrected accounting the soak is a failure, not a
0% error run.

`scripts/load_test.py` now treats any status >= 400 as an error. The regression
test `tests/test_load_test_http_errors.py::test_http_4xx_and_5xx_count_as_errors`
fails against the old >= 500 rule and passes against the fix. Q8.3 is reopened
as blocked until the soak is re-run with an agreed load profile: either
`/metrics` is exempted from the rate limiter at this rate, or the test runs
below the limit and does not claim 150 req/s capacity.

Current gate check (historical, before resolution):

```
$ python scripts/verify_q_gate.py Q8 --task Q8.3
Q8.3 GATE: FAIL
  - Q8.3: no done_evidence
```

This is a 10-second transport soak, **not** a multi-hour endurance test. No
memory-growth, file-descriptor, or SQLite-lock observation was made.

### Resolution — 2026-11-26

The limiter remains 180 req/min; `/metrics` is **not** exempted. The soak was
re-run below the limiter, so no capacity claim above the measured rate is made:

```
python scripts/load_test.py --url http://127.0.0.1:8011 \
  --concurrent 1 --duration 60 --rate-limit 2 \
  --endpoints /metrics --timeout 10 \
  --report plan/reports/q_gates/q8_load_report_below_limit_2026-11-26.json
→ exit 0
```

| Metric | Value |
|--------|-------|
| Requests | 114 |
| Errors | 0 (0.00%) |
| Throughput | 1.9 req/s |
| P50 / P95 / P99 | 21.71 / 41.57 / 43.56 ms |
| Max | 44.18 ms |
| Status | 114 × HTTP 200 |

Full record: `plan/reports/q_gates/Q8_SOAK_2026-11-26.md`. The 150 req/s and
"0 errors" figures remain withdrawn; the raw file is retained as
`q8_load_report.json` for provenance only.

## Deployment

Present: `deploy/docker/Dockerfile`, `deploy/docker/scripts/entrypoint.sh`,
`deploy/kubernetes`, `deploy/cdk`, `deploy/nginx`, `deploy/monitoring`,
`.github/workflows/ci.yml` image job.

Not verified:

- Docker is **not installed** in the audit environment, so the image was not
  built.
- The Dockerfile installs Poetry 1.8.5 and runs `poetry install` against
  `pyproject.toml`, but this project uses a PEP 621 `[project]` table with no
  `[tool.poetry]` section. The `|| pip install …` fallback masks a Poetry
  failure and installs a hand-written subset, so a "successful" image may lack
  declared extras.
- Entrypoint fails closed without `QNAI_JWT_SECRET` (good).
- `HEALTHCHECK` hits `/health`, which returns 503 while no strategy is admitted;
  a container with no admitted strategy will be marked unhealthy and restarted
  in a loop. This conflates "liveness" with "capital readiness".

## UI truth

- Dashboard dependencies are now present (`dashboard/node_modules`), so the
  readiness surface was executed on 2026-12-02:
  `cd dashboard && npx vitest run readiness` → **1 file, 8 tests passed**.
  This exercises the panel and API route against mocked fetch; it is not a
  browser render.
- No visual/browser verification was performed. Any UI statement here is read
  from code/tests, not from a rendered page.
- Two lockfiles exist (`package-lock.json`, `pnpm-lock.yaml`); `npm ci` uses the
  npm one, so the pnpm lock is unverified drift.

## Repo hygiene gate

Rerun 2026-12-02 after committing the wave evidence:

```
.venv/Scripts/python.exe scripts/repo_hygiene_gate.py
→ RESULT: 50/50 checks passed; exit 0
```

The earlier snapshot below is retained for provenance only.

`python scripts/repo_hygiene_gate.py` → **exit 1** (traceback at the end):

| Check | Result | Assessment |
|-------|--------|------------|
| removed trees absent | PASS | |
| CI intact | PASS | |
| archived doc status headers | FAIL 16/42 missing | real doc debt |
| "no source file modified by cleanup" | FAIL 17 tracked files | these are pre-existing user edits; the check assumes a clean tree |
| "only known scratch untracked" | FAIL 17 untracked | pre-existing user work |
| journal untouched | FAIL | hardcoded hash predates the current journal |
| kill switch level_3 active | **crash** | `data/kill_switch_state.json` absent; no guard for absence |

This script is a **one-time cleanup checkpoint**, not an operations gate. It
assumes a clean worktree, a specific journal hash, and a level_3 halt — none of
which hold, and restoring a level_3 halt to satisfy it would be unsafe. It is
therefore not used as the Q8 gate. Its crash on a missing state file and its
stale assertions are recorded as findings.

Replacement Q8 gate: DR drill + 48 fail-closed API/kill-switch tests.

```
python -m pytest tests/test_api_boots.py tests/test_kill_switch_halt_visibility.py \
  tests/test_kill_switch_reset_cannot_clear_level3.py \
  tests/test_api_fail_closed_partner_audit.py -q
48 passed, 1 warning in 21.25s
```

## Gate evidence
- Gate: Q8
- Generated: 2026-11-25
- Amended: 2026-11-26
- Amended: 2026-12-02
- Amended: 2026-12-04 — PASS withdrawn; see Result
- Commands: DR drill `--quick` exit 0 (Failures 0, Critical 0); corrected load probe 114 × HTTP 200 at 1.9 req/s (150 req/s claim withdrawn); dashboard readiness Vitest 8/8; `repo_hygiene_gate.py` 50/50 exit 0; `verify_q_gate.py Q8 --task Q8.3` exit 0
- Scope limits: Docker image build remains **UNVERIFIED** (Docker not installed); V2 restored 0 cached CSVs, so no market-data recovery claim; no multi-hour soak
- Result: FAIL — the 114-request probe is not a sustained soak, Docker build is UNVERIFIED, and the hygiene gate is a one-time cleanup checkpoint that assumes a clean worktree. Q8.3 remains blocked.
- Negative control: `tests/test_verify_q_gate.py::test_missing_artifact_fails`; corrected 4xx accounting test `tests/test_load_test_http_errors.py::test_http_4xx_and_5xx_count_as_errors`
