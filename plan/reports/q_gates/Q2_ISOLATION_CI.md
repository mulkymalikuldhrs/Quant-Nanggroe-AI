# Q2_ISOLATION_CI.md — Test Isolation and CI Controls for the Money Path

Generated: 2026-11-25

## Isolation controls

`conftest.py` (repo root) installs three autouse fixtures:

| Fixture | Effect |
|---------|--------|
| `_isolate_kill_switch_state` | Every `KillSwitch()` in the session points at a `tmp_path_factory` file; the real `data/kill_switch_state.json` is untouched |
| `_set_test_jwt_secret` | Sets a test-only strong `QNAI_JWT_SECRET` so the app can boot without real credentials |
| `_isolate_live_trading_opt_in` | Deletes `QNA_LIVE_TRADING`, `QNA_MT5_LIVE`, `QNA_ALLOW_PAPER`; sets `QNA_PAPER_ONLY=1` |

The comment at the top of `conftest.py` states the rule: a `0`, a `VETOED`, or a
halt must mean “measured”, never “a file happened to be on disk”.

## CI wiring

`.github/workflows/ci.yml` runs on push to `master` and on pull requests, matrix
`ubuntu-latest` + `windows-latest`, Python 3.12:

| Step | Command |
|------|---------|
| Truth gate | `python scripts/verify_truth.py --check` |
| Import integrity | `python scripts/check_imports.py` |
| **Order path gate (added 2026-11-25)** | `python scripts/order_send_gate.py` |
| Ruff / Mypy | `ruff check .` / `mypy quant_nanggroe/ --ignore-missing-imports` |
| Gitleaks | action |
| Pytest | `pytest tests/ quant_nanggroe/tests/ --cov ... -x` |
| Dashboard | `npm ci`, `tsc`, `npm run test` |

`yaml.safe_load` parsed the edited workflow successfully (`jobs:
['deploy', 'image', 'quality']`).

## Gaps

1. CI Python is **3.12**; the local audit environment is **3.11.15**. A pass here
   does not prove the 3.12 matrix.
2. CI runs the full pytest suite, but does **not** run `quality_gate.py`,
   `phantom_gate.py`, or the Q-gate script as separate steps. The full suite
   covers the money-path tests, but dedicated gate names are clearer in logs.
3. Dashboard install uses `npm ci` while the repo also carries
   `dashboard/pnpm-lock.yaml`; lockfile choice is not enforced.
4. No CI job performs a live/demo broker connection. That is correct for safety,
   but it means broker-integration failures are not caught by CI.

## Gate evidence
- Gate: Q2
- Generated: 2026-11-25
- Commands: `python -c "import yaml; yaml.safe_load(...)"`; `python -m pytest <Q2 suite> -q`
- Result: PASS
