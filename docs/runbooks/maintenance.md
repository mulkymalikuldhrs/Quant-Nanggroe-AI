# MAINTENANCE CADENCE RUNBOOK

Consolidated weekly and monthly maintenance schedule for the QNA repository.
Cross-links existing per-domain runbooks in `docs/runbooks/`.

---

## Weekly Cadence (7 entries)

### 1. Readiness Delta Check
**Schedule**: Monday 06:00 UTC (same as weekly maintenance)
**Command**: `python scripts/readiness_score.py --compare data/readiness_baseline.json`
**Report**: `audit/readiness-weekly.md`
**Linked runbook**: `docs/runbooks/weekly-maintenance.md` → "Readiness Delta" check
**Acceptance**: Score delta reported; verdict regression = FAIL

### 2. Secret & Dependency Scan
**Schedule**: Monday 06:30 UTC (after readiness)
**Commands**:
- `gitleaks detect --no-banner --exit-code 0`
- `python -m pip_audit . --local`
**Report**: `audit/security-weekly.md`
**Acceptance**: 0 critical findings; findings count recorded

### 3. Documentation Drift Audit
**Schedule**: Monday 07:00 UTC
**Command**: `python scripts/docs_drift_audit.py --check`
**Report**: `data/weekly/YYYY-Www.md` (via weekly_maintenance.py)
**Linked runbook**: `docs/runbooks/weekly-maintenance.md` → "Docs Drift Audit"
**Acceptance**: 0 unresolved references

### 4. Quality Gate (Syntax/Compile)
**Schedule**: Monday 07:15 UTC
**Command**: `python scripts/quality_gate.py --quiet`
**Report**: `data/weekly/YYYY-Www.md`
**Linked runbook**: `docs/runbooks/weekly-maintenance.md` → "Quality Gate"
**Acceptance**: All `.py` files parse without MT5 imports

### 5. Phantom Import Gate
**Schedule**: Monday 07:30 UTC
**Command**: `python scripts/phantom_gate.py`
**Report**: `data/weekly/YYYY-Www.md`
**Linked runbook**: `docs/runbooks/weekly-maintenance.md` → "Phantom Gate"
**Acceptance**: No new phantom imports

### 6. Truth Verification
**Schedule**: Monday 07:45 UTC
**Command**: `python scripts/verify_truth.py --check`
**Report**: `data/weekly/YYYY-Www.md`
**Linked runbook**: `docs/runbooks/weekly-maintenance.md` → "Verify Truth"
**Acceptance**: `TRUTH.md` matches measured repo state

### 7. Orphan/Dead Code Scan
**Schedule**: Monday 08:00 UTC
**Command**: `python scripts/orphan_report.py` → writes `audit/orphans.md`
**Report**: `audit/orphans.md`
**Linked task**: T10.2 (depends on T5.4)
**Acceptance**: Report generated; exit code 0

---

## Monthly Cadence

### 1. Dependency Update Review
**Schedule**: 1st Monday of month
**Commands**:
- `python -m pip_audit . --local --format json > audit/deps-monthly.json`
- Review `audit/security-weekly.md` trends from past 4 weeks
**Report**: `audit/deps-monthly.md` (summary)
**Action**: Plan upgrades for HIGH/CRITICAL CVEs; document rationale for deferrals

### 2. Kill-Switch & Circuit-Breaker Drill
**Schedule**: 2nd Monday of month
**Commands**:
- Windows: `.venv\Scripts\python.exe scripts\kill_switch_drill.py`
- Linux/macOS/WSL: `.venv/bin/python scripts/kill_switch_drill.py`
- Read-only production check: add `--verify-prod-inactive` (exit 1 means the
  production switch is active; that is an incident, not a drill step)
**Report**: `audit/kill-switch-drill-YYYY-MM.md`
**Linked runbook**: `docs/runbooks/incident-kill-switch.md`
**Acceptance**: `DRILL PASSED`, exit 0; the production state file and broker
are untouched. The drill forces a temporary state/audit path, removes live
environment flags, stubs the flatten factory, and installs a dead
`MetaTrader5` module before constructing `KillSwitch`.

**Do not use `scripts/reset_ks.py` for the drill.** It loads the production
`.env` and resets the real halt. The drill covers LEVEL_2 containment,
risk-reducing exit at LEVEL_2, LEVEL_3 full shutdown, and the approval-gated
reset (`approve_level3_deactivation()` then `deactivate()`); `reset()` alone
returns `APPROVAL_REQUIRED` at LEVEL_3.

**Platform note (P1-21)**: `scripts/qna-heartbeat.sh` is POSIX-only.
`scripts/qna-watchdog.py` has a Windows PID probe and
`QNA_WATCHDOG_STATE_DIR` / `QNA_WATCHDOG_LAUNCHER`, but its defaults remain
legacy; the sanctioned Windows path is `scripts\qna-watchdog.ps1` plus
`scripts\install_windows_tasks.ps1` (see Automation below).

### 3. Journal Integrity & Backfill Validation
**Schedule**: 3rd Monday of month
**Commands**:
- `python scripts/backfill_journal.py --dry-run`
- `python -c "from quant_nanggroe.engine.journal_sync import get_journal_stats; print(get_journal_stats())"`
**Report**: `audit/journal-monthly.md`
**Linked runbook**: `docs/runbooks/journal-recovery.md`
**Acceptance**: Row counts consistent; unresolved exits documented

### 4. Deployment Readiness Check
**Schedule**: 4th Monday of month
**Commands**:
- `docker compose -f deploy/docker/docker-compose.yml config --quiet`
- `docker compose -f deploy/docker/docker-compose.yml pull`
- `$QNA_HERMES_PYTHON -c "from quant_nanggroe.exchange.mt5_broker import MT5Broker; print('MT5 adapter import: OK')"`
**Report**: `audit/deploy-readiness-YYYY-MM.md`
**Linked runbook**: `docs/runbooks/deploy.md`
**Acceptance**: Compose validates; image pulls; adapter imports

### 5. Plan Hygiene & Evidence Audit
**Schedule**: Last Monday of month
**Commands**:
- `python plan/plan_lint.py`
- `python scripts/verify_truth.py --check`
- Review `plan/reports/` for stale evidence
**Report**: `audit/plan-hygiene-YYYY-MM.md`
**Acceptance**: Plan lint PASS; TRUTH.md current; no evidence gaps > 30 days

### 6. Architecture Decision Record Review
**Schedule**: Last Friday of month
**Commands**:
- `ls docs/adr/` → list all ADRs
- Check `docs/adr/INDEX.md` index current
**Report**: `audit/adr-review-YYYY-MM.md`
**Action**: Mark superseded ADRs; propose new ADRs for pending decisions

### 7. Security Posture Review
**Schedule**: Last Saturday of month
**Commands**:
- Aggregate 4x `audit/security-weekly.md` into trend
- `gitleaks detect --no-banner --report-format json --report-path audit/gitleaks-monthly.json`
- Review `.audit_all_remaining.txt`, `.hermes/desktop-attachments/credentials.md.txt` for credential hygiene
**Report**: `audit/security-monthly.md`
**Action**: Rotate any exposed credentials found; update `.gitleaksignore` if false positives confirmed

---

## Cross-Reference Index

| Domain | Runbook | Weekly Check | Monthly Check |
|--------|---------|--------------|---------------|
| Readiness | `weekly-maintenance.md` | #1, #6 | Plan Hygiene (#5) |
| Security | — | #2 | Security Posture (#7) |
| Docs | `weekly-maintenance.md` | #3 | ADR Review (#6) |
| Code Quality | `weekly-maintenance.md` | #4, #5 | — |
| Orphans | — | #7 | — |
| Kill Switch | `incident-kill-switch.md` | — | Drill (#2) |
| Journal | `journal-recovery.md` | — | Integrity (#3) |
| Deploy | `deploy.md` | — | Readiness (#4) |

---

## Execution Notes

- **Never mutate state** during weekly checks (all read-only).
- **Never enable live trading** from maintenance runs.
- Weekly reports accumulate in `data/weekly/`; monthly in `audit/`.
- A single FAIL in weekly cadence blocks the "green" signal for that week.
- The monthly drill is isolated: it does not activate the production switch.
- All timestamps UTC; adjust cron/Task Scheduler for local timezone.

---

## Automation

### Windows (PowerShell 5.1)

Register or update both tasks idempotently:
```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\install_windows_tasks.ps1
```

Preview without changing Task Scheduler, or remove the tasks:
```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\install_windows_tasks.ps1 -DryRun
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\install_windows_tasks.ps1 -Uninstall
```

Tasks:

| Task | Trigger | Action |
|---|---|---|
| `QNA-Backup` | daily at `-BackupAt` (default 02:30) | snapshot each non-empty SQLite database through `Connection.backup()` + `PRAGMA integrity_check`, then zip it with state JSON, `config\`, `paper_state\`, and `logs\` into `backups\windows\qna-backup-<timestamp>.zip`; keep `-BackupKeep` (default 7) |
| `QNA-Watchdog` | every `-WatchdogMinutes` (default 5) | `scripts\qna-watchdog.ps1 -ProjectRoot <repo>` |

The canonical journal (`quant_nanggroe\data\qna_trade_journal.db`) must exist
and be non-empty or the backup fails. Zero-byte `.db` decoys are skipped, and
`-wal`/`-shm` files are not copied separately: the SQLite backup API produces
a consistent snapshot. The backup excludes `.env`, `credentials.json`,
`secrets.json`, all `mt5_accounts*` YAML (including examples), `*.key`,
`*.pem`, `*.pfx`, `*.p12`, and files matching `*credentials*` or `*secret*`.
Env-var placeholders remain in non-account configuration such as
`config\system_config.yaml`; the archive is not encrypted. A manual backup:
```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\install_windows_tasks.ps1 -RunBackup
```

The watchdog is **detection-only** in Task Scheduler. An unset
`QNA_LIVE_TRADING` does not prove the bound MT5 account is demo, so the
watchdog must not decide to start a trading-capable daemon. Manual:
```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\qna-watchdog.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts\qna-watchdog.ps1 -Loop -IntervalSeconds 300
```

It prints `WATCHDOG_STATUS=healthy|degraded|halted` and exits 0/1/2. It reads
the canonical PID (`data\daemons\qna_daemon.pid`, falling back to
`paper_state\daemon.pid`), `paper_state\state.json` freshness, the kill-switch
file, stale `*.csv` cache, and stale `*.pid` files (`-Repair` removes a stale
PID file; never the canonical one).

Restart is explicit operator opt-in and is never installed:
```powershell
& .\scripts\qna-watchdog.ps1 -EnableRestart -LauncherPath .\.venv\Scripts\python.exe -LauncherArgs @('qna.py','daemon')
```
It refuses when the watchdog shell is marked live, when the kill switch is
halted, or after `-MaxRestartsPerHour` (default 3) launches. The child gets
`QNA_LIVE_TRADING=0` and `QNA_TRADING_ENABLED=false` so a `.env` cannot
re-enable live mode through `load_dotenv(override=False)`.

### Cron (Linux/macOS/WSL only)
```bash
# Weekly (Monday 06:00)
0 6 * * 1 cd /path/to/qna_main && .venv/bin/python scripts/weekly_maintenance.py

# Monthly (1st Monday 09:00 - deps)
0 9 1-7 * 1 cd /path/to/qna_main && .venv/bin/python -m pip_audit . --local > audit/deps-monthly.json

# Monthly (2nd Monday 09:00 - kill-switch drill)
0 9 8-14 * 1 cd /path/to/qna_main && .venv/bin/python scripts/kill_switch_drill.py
```

The PowerShell watchdog and installer are Windows-only; on Linux/macOS/WSL
use `scripts/qna-watchdog.py` or `scripts/qna-heartbeat.sh`.

---

## Failure Escalation

| Cadence | FAIL Action |
|---------|-------------|
| Weekly | Fix root cause; re-run failed check individually until PASS; then re-run full weekly |
| Monthly | Document in monthly report; create GitHub issue with `maintenance` label; assign owner |

---

*Generated: 2026-11-26 | Consolidates 4 existing runbooks + adds monthly cadence*