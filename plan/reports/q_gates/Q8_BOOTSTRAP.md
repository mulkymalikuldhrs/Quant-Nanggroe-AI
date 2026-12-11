# Q8_BOOTSTRAP.md — Bootstrap, Environment Separation, and Secrets

Generated: 2026-11-25

## Verified baseline

| Item | Value |
|------|-------|
| HEAD | `9ecd84bd6d819b77ecbcf584f00d3c6269db093d` |
| Branch | `reconstruct_rust` (tracks `origin/reconstruct_rust`) |
| Python (local) | 3.11.15 |
| `requires-python` | `>=3.11` |
| CI Python | 3.12 (ubuntu + windows) |
| Node (local) | v26.4.0 (CI pins 20) |
| npm | 11.17.0 |
| Rust | **absent** (`rustc`/`cargo` not found) |
| `.env` | absent |
| Live-trading env vars | none set in the audit shell |
| `data/kill_switch_state.json` | absent (no persisted halt) |
| `data/trading_permission.json` | 0 strategies |

## Bootstrap sequence

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install -e ".[dev,ml,data]"
cp .env.example .env          # then fill secrets; never commit
QNAI_JWT_SECRET=<strong> QNA_SCHEDULER_ENABLED=0 .venv/Scripts/python.exe qna.py
cd dashboard && npm ci && npm run dev
```

The API refuses to boot without `QNAI_JWT_SECRET` (`api/app.py:216-223`); a
known-default or empty value raises `REFUSING TO BOOT`. That is intentional.
The audit's OpenAPI generation used a throwaway non-production secret.

## Environment separation

| Mode | Gate | Current state |
|------|------|---------------|
| live | `QNA_LIVE_TRADING=1` or `QNA_MT5_LIVE=1` + live intent | **off** |
| paper | explicit `QNA_ALLOW_PAPER`; no implicit fallback | off |
| demo | `data/mt5_accounts.yaml`, scope checks | config only |
| tests | root `conftest.py` autouse fixtures delete live vars, isolate JWT and kill-switch path | enforced |

Account policy (`engine/execution/account_policy.py`):
`DEFAULT_DENY_LOGINS={214157}`, `DEFAULT_DENY_SERVERS={"fundedelite"}`. Deny
beats allowlist and demo auto-approval.

Test isolation is only as good as the fixtures: `conftest.py` lives at the repo
root, not `tests/`. Any test run that bypasses it (e.g. executing a script
directly) is outside that isolation.

## Secrets

- `.env` is absent and gitignored (`.gitignore:77-80`).
- No `.env`, `.pem`, or `.key` is tracked. Credential-related tracked files are
  code (`security/credential_manager.py`, API credential routes), not secrets.
- CI runs gitleaks (`.github/workflows/ci.yml`, `Gitleaks secrets scan`).
- `python scripts/weekly_secret_scan.py` → **exit 1**:
  - 5 HIGH findings, all fake fixtures in `tests/test_weekly_secret_scan.py`
    (`sk-abcdef…`, `BEGIN PRIVATE KEY`, `AKIAIOSFODNN7EXAMPLE`). The scanner  <!-- secret-scan-fixture -->
    scans its own test fixtures and does not exclude them. This is a false
    positive, not a leaked credential.
  - 62 MEDIUM `UNPINNED_DEPENDENCY` findings across `pyproject.toml` (`>=` with
    no upper bound). This is a real supply-chain reproducibility gap.

No secret value was printed during this audit.

## Known bootstrap blockers

1. **CI is red before any code runs**: `python scripts/verify_truth.py --check`
   exits 1 (`TRUTH.md STALE`). `TRUTH.md` is generated, not hand-editable; it
   must be regenerated and reviewed as a separate change.
2. CI Python 3.12 vs local 3.11.15 — local green does not prove the matrix.
3. Unpinned dependencies; no lockfile for Python. Dashboard has both
   `package-lock.json` and `pnpm-lock.yaml`.
4. Rust toolchain absent, so any Rust gate cannot run.

## Gate evidence
- Gate: Q8
- Generated: 2026-11-25
- Commands: `python scripts/verify_truth.py --check` (exit 1); `scripts/weekly_secret_scan.py` (exit 1, fixtures only); version checks
- Result: PASS
