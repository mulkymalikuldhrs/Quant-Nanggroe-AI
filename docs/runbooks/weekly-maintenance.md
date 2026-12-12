# WEEKLY MAINTENANCE RUNBOOK

## Purpose
Automated weekly health check for the QNA repository. Runs three verification layers and produces a dated report. **Never mutates state. Never enables live trading.**

## Schedule

### Windows Task Scheduler
```powershell
# Run every Monday 06:00 UTC (adjust for local timezone)
$action = New-ScheduledTaskAction -Execute "C:\qna_main\.venv\Scripts\python.exe" -Argument "C:\qna_main\scripts\weekly_maintenance.py"
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At 06:00
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopOnIdleEnd
Register-ScheduledTask -TaskName "QNA Weekly Maintenance" -Action $action -Trigger $trigger -Settings $settings -RunLevel Highest -Force
```

### Cron (Linux/macOS/WSL)
```bash
# Run every Monday 06:00 UTC
0 6 * * 1 cd /path/to/qna_main && .venv/bin/python scripts/weekly_maintenance.py >> logs/weekly_maintenance.log 2>&1
```

## Checks Executed (in order)

| # | Check | Command | What It Validates |
|---|-------|---------|-------------------|
| 1 | Readiness Delta | `python scripts/readiness_score.py --compare` | Capital readiness score vs saved baseline. Fails if verdict regresses (GO → NO-GO) or any hard gate loses points. |
| 2 | Docs Drift Audit | `python scripts/docs_drift_audit.py --check` | Every `file:line` and backticked `path` claim in `docs/*.md` + root `*.md` resolves to an existing file with valid line range. |
| 3 | Quality Gate | `python scripts/quality_gate.py --quiet` | All `.py` files parse/compile (no MT5, no imports). |
| 4 | Phantom Gate | `python scripts/phantom_gate.py` | No new phantom imports (first-party `from X import Y` where `Y` doesn't exist). |
| 5 | Verify Truth | `python scripts/verify_truth.py --check` | `TRUTH.md` matches current measured repo state (code counts, journal P&L, doc staleness). |

## Report Output
- Location: `data/weekly/YYYY-Www.md` (ISO week, e.g., `2026-W48.md`)
- Contains: per-check PASS/FAIL, tail of each command output, full outputs in collapsible sections

## Failure Meanings & Escalation

| Check | FAIL Means | Immediate Action |
|-------|------------|------------------|
| Readiness Delta | Capital readiness regressed (score dropped, hard gate failed, verdict flipped to NO-GO) | **Do not deploy.** Inspect `readiness_score.py --compare` output. Fix the failing gate (OOS evidence, GAPS.md, TRUTH.md, kill-switch/circuit-breaker presence, plan hygiene). Re-run with `--save-baseline` only after fix verified. |
| Docs Drift | A markdown file references a non-existent file, or a `file:line` points past EOF | Fix the claim in the source `.md` file (update path, correct line number, or remove stale reference). Re-run `docs_drift_audit.py --check`. |
| Quality Gate | Syntax/compile error in a `.py` file | Fix the Python syntax error. Run `python -m py_compile <file>` to verify. |
| Phantom Gate | New `from X import Y` where `Y` is not exported by module `X` | Remove the phantom import or add the missing export. Run `phantom_gate.py` to verify. |
| Verify Truth | `TRUTH.md` stale vs measured state (code counts, P&L, doc counts) | Regenerate: `python scripts/verify_truth.py` (writes new TRUTH.md). Commit the update. |

## Escalation Rule
**Any FAIL blocks the weekly "green" signal.** The report is the artifact; no manual override. Fix the root cause, re-run the failed check individually until PASS, then re-run the full weekly script.

## Manual Run (for debugging)
```bash
# Dry run (no report written)
python scripts/weekly_maintenance.py --dry-run

# Full run with custom report path
python scripts/weekly_maintenance.py --report data/weekly/manual-2026-W48.md

# Individual checks
python scripts/readiness_score.py --compare
python scripts/docs_drift_audit.py --check
python scripts/quality_gate.py --quiet
python scripts/phantom_gate.py
python scripts/verify_truth.py --check
```

## Baseline Management (Readiness)
The readiness delta compares against `data/readiness_baseline.json`.

- **Save new baseline** (after verified fix):
  ```bash
  python scripts/readiness_score.py --save-baseline
  ```
- **Compare against custom baseline**:
  ```bash
  python scripts/readiness_score.py --compare path/to/baseline.json
  ```

**Never** save a baseline when the verdict is NO-GO. Only save when all hard gates pass and you intend to lock in that "good" state as the new reference.

## Logs & Artifacts
- Report: `data/weekly/YYYY-Www.md`
- Baseline: `data/readiness_baseline.json`
- Script logs: `logs/weekly_maintenance.log` (if cron redirects)

## No-Go Conditions
The weekly maintenance **must not** be used to:
- Enable live trading (no broker calls, no order sends)
- Mutate any repo state (all checks are read-only)
- Override a FAIL with a manual "looks fine" — fix the check instead