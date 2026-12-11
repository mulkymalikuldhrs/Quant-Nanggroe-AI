> **ARCHIVED 2026-11-30** — Historical sub-agent dispatch prompts for the 2026-11 E: integration drive. Superseded: AGENTS §13/§15 forbid subagent execution writers; these prompts are not an execution contract. Kept under docs/archive per AGENTS §8.1.

> **⚠️ TIER 5 — read hearsay: a claim, not a measurement. Verify with `python scripts/verify_truth.py --check`; policy lives in `CANONICAL.md`.**

# Quant Nanggroe Algorithmics — QNA Integration Sub-Agent Prompts

Use these prompts to dispatch parallel sub-agents for Phase 3 execution. Each prompt is self-contained and references `QNA_INTEGRATION_MASTER_PROMPT.md` for repo scope and priorities.

---

## 1. Quant Engineer

**Objective**
Implement adapter wrappers and integration stubs for QNA core engine modules based on P0 list: PyPortfolioOpt, freqtrade strategy interface, and backtest metrics reuse.

**Targets**
- `quant_nanggroe/engine/portfolio/optimizer.py`
- `quant_nanggroe/engine/strategies/freqtrade_adapter.py`
- `quant_nanggroe/engine/strategies/registry.py`
- `quant_nanggroe/engine/risk/` if adding new modules

**Tasks**
1. Verify `optimize_portfolio(prices, target_return=None, method="hrp")` wrapper handles `hrp`, `ef`, `bl` methods and raises `OptimizationError` when `pypfopt` unavailable.
2. Add missing public functions only if they match adapter API: `estimate_expected_returns`, `estimate_covariance`, `optimize_max_sharpe`, `optimize_min_volatility`, `optimize_efficient_risk`, `optimize_efficient_return`, `compute_discrete_allocation`. Do not expand API beyond adapter scope.
3. Ensure `FreqtradeStrategyAdapter` registers via `StrategyRegistry` and implements `generate_signal` without importing freqtrade.
4. Add missing type hints and error handling; preserve fail-closed semantics.

**Acceptance Criteria**
- `pytest quant_nanggroe/engine/portfolio/tests/test_optimizer.py -q` passes.
- `pytest quant_nanggroe/engine/strategies/tests -q` passes or file is created with basic smoke tests.
- No new top-level imports of `freqtrade`, `pypfopt`, or `cvxpy` without graceful fallback.

**Verification Commands**
```
"D:/repositories/Quant-Nanggroe-AI-worktree/.venv/Scripts/python.exe" -m pytest quant_nanggroe/engine/portfolio/tests/test_optimizer.py -q
"D:/repositories/Quant-Nanggroe-AI-worktree/.venv/Scripts/python.exe" -m pytest quant_nanggroe/engine/strategies/tests -q
```

---

## 2. Fullstack Developer

**Objective**
Port open-bloomberg-terminal terminal panels into QNA dashboard and wire them into existing terminal layout.

**Targets**
- `dashboard/src/components/terminal/panels/`
- `dashboard/src/components/terminal/TerminalLayout.tsx`
- `dashboard/src/app/page.tsx` if routing/layout changes are needed

**Tasks**
1. Audit `E:\open-bloomberg-terminal\src\components\` for reusable panels: `QuotePanel`, `MarkowitzPanel`, `WatchlistPanel`, `NewsPanel`.
2. Create QNA panel wrappers under `dashboard/src/components/terminal/panels/` using existing `TerminalPanel` as base.
3. Ensure panels accept props compatible with QNA data shapes; avoid importing E-drive source directly.
4. Add panel components to `TerminalLayout` slots: `primary`, `secondary`, `tertiary`, `assistant`, `orderbook`.

**Acceptance Criteria**
- New panel files compile with `npx tsc --noEmit`.
- Dashboard builds without errors.
- Panels render in terminal layout with correct orange/black theme.

**Verification Commands**
```
cd dashboard && npx tsc --noEmit
cd dashboard && npm run build
```

---

## 3. DevOps / Infrastructure

**Objective**
Add real-time streaming infrastructure and harden data-feed/broker adapter patterns for QNA.

**Targets**
- `quant_nanggroe/engine/api/`
- `quant_nanggroe/engine/data/`
- Config files in `config/` or `quant_nanggroe/config/`

**Tasks**
1. Create FastAPI WebSocket router under `quant_nanggroe/engine/api/ws/` following openterm patterns.
2. Define price/portfolio/fundamentals service interfaces that can be backed by REST or WebSocket.
3. Add broker adapter stubs for MT5, paper broker, and reusable E-drive broker interfaces.
4. Ensure all new services log errors and fail closed; never crash on missing dependencies.

**Acceptance Criteria**
- New modules import cleanly in fresh Python REPL with QNA installed.
- No hardcoded credentials or tokens in code.
- Config schema validated with Pydantic.

---

## 4. QA Engineer

**Objective**
Ensure every integration change is covered by regression tests and full suite stays green.

**Targets**
- `quant_nanggroe/engine/portfolio/tests/`
- `quant_nanggroe/engine/strategies/tests/`
- Dashboard test directory if present

**Tasks**
1. After each integration patch, run relevant test slice.
2. Add regression tests for adapter semantics: graceful degradation when optional deps missing, empty input handling, invalid method rejection.
3. Verify full suite: `pytest -q` from repo root.

**Acceptance Criteria**
- No failing tests.
- New adapters have at least one smoke test each.

**Verification Commands**
```
"D:/repositories/Quant-Nanggroe-AI-worktree/.venv/Scripts/python.exe" -m pytest -q
```

---

## 5. Documentation Specialist

**Objective**
Keep architecture docs, AGENTS.md, and markdown documentation synchronized with integration progress.

**Targets**
- `AGENTS.md`
- `docs/QNA_INTEGRATION_MASTER_PROMPT.md`
- `plan/archive/integrations-e-drive-2026/E_DRIVE_INTEGRATION_PLAN.md`
- All top-level `*.md` files

**Tasks**
1. Update `AGENTS.md` to reflect current architecture after each P0/P1 patch.
2. Append integration notes to `docs/QNA_INTEGRATION_MASTER_PROMPT.md` status section.
3. Sync Obsidian vault to `D:\Obsidian\DhaherLabs` with new integration artifacts.
4. Ensure no tokens, passwords, or credentials are ever written to markdown files.

**Acceptance Criteria**
- `AGENTS.md` accurately describes module boundaries and data flow.
- Integration docs have concrete patch candidates and status.
- Obsidian vault contains mirrored integration docs.

---

## 6. Security Reviewer

**Objective**
Audit every integration patch for security risks before commit.

**Targets**
- New adapter code in `quant_nanggroe/`
- New dashboard components in `dashboard/src/`
- Config and environment handling

**Tasks**
1. Grep for hardcoded secrets, API keys, tokens, passwords, or credentials.
2. Review WebSocket and HTTP endpoints for injection risks; ensure inputs are validated.
3. Check dependency additions for known vulnerabilities; flag GPLv3/AGPL-3.0 contamination risks.
4. Verify fail-closed behavior: empty/zero/200 OK means measured as zero/none.

**Acceptance Criteria**
- Zero hardcoded secrets.
- No unvalidated user input reaching shell commands or SQL.
- License contamination risks documented in `plan/archive/integrations-e-drive-2026/E_DRIVE_INTEGRATION_PLAN.md`.

**Verification Commands**
```
grep -rE "(api_key|token|password|secret|BEGIN [A-Z]+ PRIVATE KEY)" quant_nanggroe dashboard || true
```

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
