> **ARCHIVED 2026-11-30** — Historical execution prompt for the 2026-11 17-repo E: integration drive. Superseded: integration waves are governed by plan/UNIFIED_MASTER_PLAN.md and plan/qna_plan.json (see T15 E-repo feature integration). Kept under docs/archive per AGENTS §8.1.

> **⚠️ TIER 5 — read hearsay: a claim, not a measurement. Verify with `python scripts/verify_truth.py --check`; policy lives in `CANONICAL.md`.**

# Quant Nanggroe Algorithmics — QNA Integration Master Prompt

## Objective
Strengthen Quant Nanggroe Algorithmics (QNA) by auditing 17 E: drive repositories, extracting reusable components (UI, frontend, backend, engine, backtest, strategies, algorithms, infrastructure), applying selected integrations to the canonical repo, and completing full wiring, documentation, testing, and deployment.

## Scope
- Canonical repo: `D:\repositories\Quant-Nanggroe-AI-worktree`
- Python venv: `D:\repositories\Quant-Nanggroe-AI-worktree\.venv\Scripts\python.exe` (3.13.14)
- No live trades until Phase 2 approval
- Fail-closed semantics: empty/zero/200 OK means "measured as zero/none"
- Never print/persist tokens, passwords, or credentials

## Repositories to Audit
1. `E:\FinancePy`
2. `E:\FinceptTerminal`
3. `E:\freqtrade`
4. `E:\OpenAlice`
5. `E:\open-bloomberg-terminal`
6. `E:\OpenStock`
7. `E:\openterm`
8. `E:\openticker`
9. `E:\puck`
10. `E:\PyPortfolioOpt`
11. `E:\qlib`
12. `E:\QuantDinger`
13. `E:\QuantMuse`
14. `E:\RD-Agent`
15. `E:\TradeBobbyTerminal`
16. `E:\tradingagents`
17. `E:\Vibe-Trading`

## Phase 1: Audit
For each repository, produce a structured summary covering:
- **Purpose**: one-line description
- **Language/Stack**: primary language, framework, dependencies
- **License**: identify copyleft risks (GPLv3/AGPL-3.0)
- **Key Components**:
  - UI/frontend: panels, components, dashboards, terminal patterns
  - Backend/engine: API routes, services, data pipelines
  - Backtest: engines, metrics, slippage models
  - Strategies: base classes, registries, signal models
  - Algorithms: specific strategies (momentum, mean reversion, etc.)
  - Infrastructure: brokers, data feeds, risk guards, logging
- **Reusability**: what can QNA extract without license contamination
- **Effort/Risk**: estimate integration effort and copyleft risk

Output: `docs/E_DRIVE_AUDIT_SUMMARY.md` with one section per repo.

## Phase 2: Integration Planning
Synthesize audits into P0/P1/P2/P3 priority matrix.

**P0 — Immediate QNA Strengthening**
- **freqtrade**: backtest engine, strategy interface, risk protections
- **PyPortfolioOpt**: portfolio optimization, risk models, discrete allocation
- **open-bloomberg-terminal**: Next.js dashboard panels, chart components, quant UI
- **openterm**: FastAPI + WebSocket backend, real-time streaming

**P1 — Near-Term Enhancements**
- **QuantDinger**: Flask API + Celery worker separation, strategy registry
- **QuantMuse**: dashboard, strategy registry, backtest engine, risk controls
- **QLib**: data pipeline, backtest harness, model training loops
- **RD-Agent**: agentic research loop, factor/model proposal/experiment
- **FinancePy**: pricing models, greeks, curve/surface for risk

**P2 — Future Expansion**
- **FinceptTerminal**: desktop UI patterns, analytics wrappers
- **tradingagents**: LLM-driven trading agent architectures
- **Vibe-Trading**: alternative execution/risk overlays, quantlib
- **TradeBobbyTerminal**: terminal UX patterns, ICT/SMC strategies
- **OpenAlice**: execution broker patterns (partial integration exists)
- **OpenStock**: auth/alert/watchlist data models
- **openticker**: market data adapter patterns

**P3 — Reference Only**
- **puck**: dashboard page composer (low priority)

Output: `plan/archive/integrations-e-drive-2026/E_DRIVE_INTEGRATION_PLAN.md` and `docs/archive/archive/consolidated-2026-11-26/INTEGRATION_EXECUTION_PLAN.md`.

## Phase 3: Implementation
Use parallel sub-agents for independent slices:

1. **Quant Engineer**: adapter wrappers, backtest metrics alignment, strategy interface
2. **Fullstack Developer**: dashboard panels, API endpoints, WebSocket wiring
3. **DevOps**: deployment, config management, CI/CD updates
4. **QA**: regression tests, integration tests, paper trading validation
5. **Docs Writer**: regenerate AGENTS.md, update all MD docs, sync Obsidian
6. **Security Reviewer**: audit for secrets leakage, injection risks, boundary violations

**P0 Integration Patches**:
1. **freqtrade strategy interface adapter** (`quant_nanggroe/engine/strategies/freqtrade_adapter.py`)
2. **PyPortfolioOpt discrete allocation** (`quant_nanggroe/engine/portfolio/optimizer.py`)
3. **open-bloomberg-terminal panel components** (`dashboard/src/components/terminal/panels/`)
4. **openterm WebSocket patterns** (`quant_nanggroe/engine/api/ws/market_stream.py`)

**Execution rules**:
- Each sub-agent owns a slice; never edit same file concurrently
- Adapter-only integration; no wholesale code drops from GPLv3/AGPL-3.0 repos
- Fail-closed: missing deps log and return sentinel values
- After each adapter: run targeted tests, then stage/commit

## Phase 4: Verification
- Run full test suite: `"D:/repositories/Quant-Nanggroe-AI-worktree/.venv/Scripts/python.exe" -m pytest -q`
- UI build check: `cd dashboard && npm run build` (or equivalent)
- Type check: `cd dashboard && npx tsc --noEmit`
- Git status: verify all changes staged/committed
- Obsidian vault: confirm files synced to `D:\Obsidian\DhaherLabs`
- Security: grep for hardcoded secrets in changed files
- Re-audit: scan new code for quality/security issues

## Phase 5: Deployment
- Commit with conventional commits
- Push to remote: `git push origin master`
- Update Hermes memory via `learn`/`retain`
- Update goal status to complete

## Constraints
- Never treat compile-only as benchmark
- No fabricated outputs; all claims must be grounded
- No scope creep; fix source, never suppress symptoms
- Parallelize via `task` sub-agents for independent slices
- Each phase must produce verifiable artifacts before advancing

## Current Status
- 17/17 E: drive audits complete
- P0 integrations complete and committed:
  - quant_nanggroe/engine/portfolio/optimizer.py — PyPortfolioOpt wrapper, tests green
  - quant_nanggroe/engine/strategies/freqtrade_adapter.py — strategy interface adapter, tests green
  - dashboard/src/components/terminal/panels/TerminalQuotePanel.tsx — quote panel committed
  - dashboard/src/components/terminal/panels/TerminalMarkowitzPanel.tsx — Markowitz panel committed
  - quant_nanggroe/engine/api/ws/market_stream.py — WebSocket router stub
- Docs updated: QNA_INTEGRATION_MASTER_PROMPT.md, SUBAGENT_PROMPTS.md, E_DRIVE_INTEGRATION_PLAN.md
- Remaining: full-suite re-test, Obsidian sync, graphify rebuild, re-audit, final push

## Success Criteria
1. All 17 E: repos audited and summarized
2. Integration plan with P0/P1/P2/P3 priorities documented
3. At least one P0 integration fully implemented and tested
4. Full test suite passes
5. Documentation updated
6. Obsidian vault synced
7. Changes pushed to remote
8. Hermes memory updated

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
