⚠️ TIER 5 — read hearsay; CANONICAL.md is authoritative

# CLEANUP_PLAN.md — Tree Classification

**Date:** 2026-10-09
**Repo:** D:\repositories\Quant-Nanggroe-AI-worktree
**HEAD:** 6d425965 (after fedwatch gitignore commit)
**Working tree:** CLEAN — 0 modified, 0 untracked, 1946 tracked files

## Verified state
- `.git` EXISTS. Prior worker claim of "no .git metadata" was FALSE — it read the stale decoy at `D:\D\repositories\...`.
- `pyproject.toml` EXISTS (199 lines, version 8.2.0).
- `conftest.py` EXISTS at root (68 lines, kill-switch + live-trading isolation).
- `.github/workflows/` EXISTS: `ci.yml`, `auto-label.yml`, `cto-watch.yml`, `issue-helper.yml`, `pullfrog.yml`.
- 127 tracked test files. Prior "7 test files" claim was FALSE.

## Classification

### KEEP (canonical, must stay)
- `quant_nanggroe/` — the package. 1946 tracked files, canonical source.
- `tests/` — 127 test files, load-bearing.
- `dashboard/` — Next.js UI, owns `dashboard/src/**` only.
- `scripts/` — canonical scripts.
- `docs/` — 28-file whitelist hand-written docs; ~486 USD_* machine snapshots are gitignored.
- `config/`, `cache/`, `assets/`, `deploy/`, `electron-app/`, `fedwatch/`, `results/`, `logs/`, `archive/`, `Obsidian/`, `.zcode/` — tracked, active.
- Root config: `pyproject.toml`, `conftest.py`, `.gitignore`, `.github/`, `.pre-commit-config.yaml`, `.dockerignore`, `.gitattributes`, `.env.example`, `.env.template`, `.coderabbit.yaml`, `Dockerfile`, `docker-compose.yml`, `alembic.ini`, `uv.lock`.
- Root docs: `AGENTS.md`, `README.md`, `TRUTH.md`, `STATE.md`, `STATUS_INDEX.md`, `CHANGELOG.md`, `CANONICAL.md`, `SOUL.md`, `CONFIG.md`, `API.md`, `CONTROL_PANEL.md`, `QNA_AGENT_STATE.md`, `loop-budget.md`, `loop-constraints.md`, `WATCHDOG.yml`, `LICENSE`.
- Root scripts: `qna.py`, `qna_tray.py`, `qna_journal_analysis.py`, `launch.bat`, `launch.sh`, `run_qna.sh`, `_backend_routes.json`, `_tmp_guard_probe.py`, `annual.txt`, `pytest-full-output.txt`, `pytest-output.txt`, `pytest_output.txt`, `.pytest_paper_mode.out`, `.pytest_summary.txt`, `usd_s1.txt`..`usd_s10.txt`, `usd_DOC.txt`, `usd_doc.json`, `usd_doc_1333.md`, `usd_impact_S1.txt`, `usd_sec.json`, `usdalert_parts.json`, `usdalert_paths.json`, `usdnews_stamp.json`, `usd-news-alert-cron-skill.md`.
- Root stale-but-tracked docs: `ADR.md`, `ADVISOR.md`, `AUDIT_REPORT.md`, `CLAUDE.md`, `CONTRIBUTING.md`, `COPILOT.md`, `CURSOR.md`, `DEPLOY.md`, `ENSEMBLE_WALK_FORWARD.md`, `FINAL_STATUS_REPORT.md`, `FORENSIC_AUDIT_2026-09-28.md`, `GEMINI.md`, `HEDGE_FUND_READINESS_REPORT.md`, `LERS_RESEARCH_RESULT.md`, `MD_DOCUMENTATION_MANIFEST.md`, `MIGRATION.md`, `ORCHESTRATION.md`, `P4_JOURNAL_VERDICT.md`, `QUICKSTART.md`, `RESEARCH_REPORT.md`, `RISK_CONSTANTS_VERIFIED.md`, `STRATEGY_AUDIT_REPORT.md`, `TRADING_CAPITAL_VERDICT.md`, `TROUBLESHOOTING.md`.

### ARCHIVE (dead/rotated, safe to move under archive/)
- `archive/` — already archive. Contents verified dead (no tracked file references them).
- `data/` (repo-root) — STALE RIVAL of `quant_nanggroe/data/`. Per AGENTS.md must be reconciled. NOT deleted — moved to `archive/data-rival/` after confirmation.

### ORPHAN (untracked scratch, DELETED)
- 26 root `.tmp_*.py` probe files — DELETED 2026-10-09.
- `unused/`, `pip_install.log`, `paper_trade_debug2.log`, `paper_trade_debug3.log`, `audit.db`, `audit_trail.json` — DELETED 2026-10-09.
- 6 `fedwatch/data/fedwatch_*.json` runtime files — DELETED 2026-10-09; `.gitignore` now excludes `fedwatch/data/*.json`.

### RUNTIME (gitignored, must stay on disk)
- `.venv/`, `.next/`, `.pytest_cache/`, `.ruff_cache/`, `__pycache__/`, `node_modules/`, `quant_nanggroe_ai.egg-info/`, `.backup_strategy_stats_20261005_024932/`, `.tmp_freshclone/`, `.tmp-gate-blindspot-file-21420/`, `guardian_issues/`, `graphify-out/`, `backups/`, `audit_evidence/`, `paper_state/`.

## Cleanup orders executed
1. Deleted 26 untracked `.tmp_*.py` probe files.
2. Deleted 6 untracked junk files (`unused`, `pip_install.log`, `paper_trade_debug2/3.log`, `audit.db`, `audit_trail.json`).
3. Deleted 6 untracked `fedwatch/data/*.json` runtime files.
4. Committed `.gitignore` patch excluding `fedwatch/data/*.json` (commit 6d425965).

## Safety gates verified
- All 38 deleted files: 0 references in tracked files.
- All 38 deleted files: confirmed absent from disk.
- HEAD clean before deletion.
- No tracked file deleted.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:18:18 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
