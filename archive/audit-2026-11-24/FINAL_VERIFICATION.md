# FINAL VERIFICATION — 2026-11-24 Wave

## What changed (git log --oneline 741e3641..HEAD)

```
7e70a39d feat(rebrand): close Wave G — live docs, dashboard copy, TRUTH generator, remote descriptions (G1.3/G2.2/G2.3/G3.1)
5ee66b6b docs(agents): rewrite AGENTS.md as Repository Guidelines; reconcile plan ledger
8b14c900 Rewrite README in English and add generated repository diagrams
e06f7cfd feat(ops): portable tool discovery + repo-root paths (part 2)
f89a3bd5 chore(plan): T0.10 path invariant, T3.3 evidence, STATUS_INDEX, TRUTH
f21d7129 fix(execution): one sanctioned close path; unpriced close stays open (T3.3 Cat D)
847ffb30 feat(execution): route every order_send through the gateway (A1)
08c364ae feat(self-eval): T2b.6-9 self-evaluation, HTTP route, dashboard panel
4697d7b3 feat(ops): path portability gate; de-pin 115 machine paths
52af870b chore(root): archive stray artefacts, delete empty stubs (A9/A11)
03dc1659 docs(wave-a): retire superseded docs, tier every live document (A6/A7)
```

## Measured baseline (from recorded run, cited)

**Source:** `PYTHONPATH=. .venv/Scripts/python.exe -m pytest tests/ -q --basetemp C:/.pytest-tmp -p no:cacheprovider` (completed at 2026-11-25 00:04 UTC, 155s)

| Metric | Value |
|--------|-------|
| Passed | 1922 |
| Failed | 77 |
| Skipped | 7 |
| Errors | 3 |
| Total | 2009 |

**Dominant failure causes (real regressions, not flakes):**

1. **EVIDENCE_TIMESTAMP_REQUIRED** — `engine/risk/trading_permission.py` now refuses evidence without `measured_at`; 28 test fixtures in `tests/test_trailing_stop_broker_apply.py` + `test_inert_guards.py` + `test_prop_rules.py` + `test_unmeasured_exits_causes.py` + `test_oos_boundary_purge.py` still write permission/evidence JSON without it.

2. **Prometheus DuplicateTimeseries** — metric collectors registered at import time; TestClient re-imports the app and re-registers in `test_api_boots.py`, `test_api_fail_open.py`, `quant_nanggroe/tests/test_health_semantics.py`.

## What is proven vs unproven

| Claim | Status | Evidence |
|-------|--------|----------|
| 46 ORPHAN candidates from `find_orphans.py` | PROVEN | `python scripts/find_orphans.py --orphans` output captured |
| USD news files in `archive/root-2026-11-24/usd-news-2026-10/` | PROVEN | `ls -la archive/root-2026-11-24/usd-news-2026-10/` |
| CLAUDE.md has no direct USD pointer | PROVEN | `grep -r usd CLAUDE.md` → no matches |
| 3 runbooks created with real script references | PROVEN | Files exist at `docs/runbooks/{deploy,incident-kill-switch,journal-recovery}.md` |
| `ci_local.sh` mirrors CI quality job steps | PROVEN | Script reads `.github/workflows/ci.yml` and replicates truth gate, import check, ruff, mypy, gitleaks, pytest, dashboard |
| `ci_local.sh` runs and fails on truth gate (expected) | PROVEN | Exit code 1; TRUTH.md stale due to new files added this wave |
| Test baseline 1922 passed / 77 failed | PROVEN | Recorded pytest run output (see above) |
| Kill switch logic in `quant_nanggroe/engine/risk/kill_switch.py` | PROVEN | Read file; runbook references actual enums, state file env var, reset script |
| Journal sync logic in `quant_nanggroe/engine/journal_sync.py` | PROVEN | Read file; runbook references actual functions: `sync_mt5_deals`, `get_journal_stats`, `migrate_unresolved_exits`, `_get_db` |
| Backfill script `scripts/backfill_journal.py` | PROVEN | Read file; runbook references actual usage |

## Open list (unresolved after this wave)

1. **Test fixtures need `measured_at`** — 28+ fixtures across 5 test files write evidence without timestamp; blocks trailing stop, inert guards, prop rules, unmeasured exits, OOS boundary tests.

2. **Prometheus metric re-registration** — collectors registered at module import; TestClient re-imports app causing `DuplicateTimeseries` in 3 test files (api_boots, api_fail_open, health_semantics).

3. **TRUTH.md stale gate** — `verify_truth.py --check` fails when repo state changes (new files added); requires manual regenerate + commit cycle. Working as designed but adds friction.

4. **Journal unresolved exits growing** — 22 rows, 12 with no exit evidence (pnl null/0 AND exit_price null/0); win rate is lower bound, not proven edge.

5. **46 ORPHAN candidates** — need human review before deletion; may be deliberate public APIs.

## Artifacts created this wave

| File | Lines | Command |
|------|-------|---------|
| `archive/REPO_CLEANUP_MANIFEST.md` | 231 | `wc -l archive/REPO_CLEANUP_MANIFEST.md` |
| `archive/ORPHANS_2026-10-23.md` | 98 | `wc -l archive/ORPHANS_2026-10-23.md` |
| `docs/USD_NEWS_ARTIFACTS.md` | 41 | `wc -l docs/USD_NEWS_ARTIFACTS.md` |
| `docs/runbooks/deploy.md` | 58 | `wc -l docs/runbooks/deploy.md` |
| `docs/runbooks/incident-kill-switch.md` | 96 | `wc -l docs/runbooks/incident-kill-switch.md` |
| `docs/runbooks/journal-recovery.md` | 102 | `wc -l docs/runbooks/journal-recovery.md` |
| `scripts/ci_local.sh` | 49 | `wc -l scripts/ci_local.sh` |
| `archive/audit-2026-11-24/FINAL_VERIFICATION.md` | (this file) | — |

## Unverified claims (marked as such)

- [UNVERIFIED] Dashboard typecheck + vitest steps in `ci_local.sh` — node/npm not installed in this environment; step skipped with notice.
- [UNVERIFIED] Gitleaks step in `ci_local.sh` — gitleaks not installed; step skipped with notice.
- [UNVERIFIED] Docker image build + smoke test job — requires Docker daemon; not run locally.
- [UNVERIFIED] Deploy job — manual dispatch only; not tested.
- [UNVERIFIED] Kill switch flatten via `scripts/reset_ks.py` — requires MT5 terminal and shared state file; not exercised.
- [UNVERIFIED] Journal backfill — requires live MT5 terminal with history; not exercised.

All other claims carry a command or path above.