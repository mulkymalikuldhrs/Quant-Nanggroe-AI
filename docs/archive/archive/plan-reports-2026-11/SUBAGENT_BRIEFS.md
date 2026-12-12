ARCHIVED 2026-11-24 — superseded by plan/UNIFIED_MASTER_PLAN.md

# Subagent Briefs — QNA Orchestration

## Resource constraints
- Host: 4 cores/8 threads, 16 GB RAM. Max 2 concurrent workers; 1 heavy job at a time.
- Empty PYTHONPATH always. Targeted tests only.
- No git add -A / commit / push without human approval.

## Division briefs

### Research (researchbot)
- Read scope: docs/, research/, *.md. Write scope: plan/reports/, docs/STRATEGY_DOSSIER_TEMPLATE.md.
- Tasks: weekly dossiers, hypothesis sheets, arXiv triage.

### Architecture (architect)
- Read scope: engine/, api/, quant_nanggroe/. Write scope: plan/, docs/adr/.
- Tasks: ADRs, boundaries, scheduler ownership decision.

### Backend/Engine (devbot/opencode)
- Read scope: quant_nanggroe/, engine/, data/, scripts/, tests/. Write scope: same (explicit paths).
- Tasks: DXY wiring, execution bypass fix, signal contract, evidence hash, exit_manager wiring, kill-switch.

### Frontend/UI (omp)
- Read/write scope: dashboard/src/** only.
- Tasks: Today screen, honesty sweep, 4-state contract.

### Risk/Safety (traderbot + hackerbot)
- Read scope: engine/risk/, exchange/. Write scope: tests/ only (no risk constant changes without CRO).
- Tasks: veto path verification, kill-switch drill, pending-order sweep audit.

### Documentation (doc agent)
- Read scope: all *.md. Write scope: docs/, README, CHANGELOG, PLAN_TODO, *.md root.
- Tasks: doc collapse, canonical sync, vault sync.

### QA/Verification (clawbot)
- Read scope: all. Write scope: tests/ (new tests only).
- Tasks: targeted pytest, gate runs, behavioral assertions.

### Self-Evolution (autobot)
- Read scope: lessons.json, SOUL.md, cron. Write scope: memory, lessons.
- Tasks: record lessons, patch SOUL, cron health.

### Vault Sync (export)
- Read scope: repo. Write scope: D:\Obsidian\DhaherLabs\.
- Tasks: vault-sync after each wave.

## Brief template (mandatory per dispatch)
- task_id, objective (1 sentence), wave, deps
- read_scope, write_scope (closed file list + forbidden files)
- acceptance command + expected output
- forbidden: commit, push, git add -A, .env/credential edits, risk/permission bypass, lot/risk changes, broker orders
- report format: status, diff, command output verbatim, file:line, UNVERIFIED for unproven