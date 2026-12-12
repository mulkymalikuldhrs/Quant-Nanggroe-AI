ARCHIVED 2026-11-24 — superseded by plan/UNIFIED_MASTER_PLAN.md

# ORCH-WAVE0 — Quant-Nanggroe-AI Wave 0 Audit

**Date:** 2026-11-12 (audit run)
**Repo:** D:\repositories\Quant-Nanggroe-AI-worktree
**Mode:** read-only audit; no code changes; no full pytest; no app import.

## 1. Git state
- `git status --short`: working tree VERY dirty — hundreds of modified/tracked files + new untracked (`docs/QNA_FULL_AUDIT_AND_IMPLEMENTATION_PLAN.md`, `plan/opencode/`, `quant_nanggroe/...e_feature_*`, `scripts/debug_smc_signal.py`, etc.). Treat as pre-existing operator work; do not touch.
- Recent commits (top 10):
  1. `99989404e chore(truth): regenerate TRUTH.md after strategy name fix`
  2. `166ab4b13 fix(strategy): align momentum_breakout name with registry`
  3. `72744ebc3 fix(mt5): dynamic filling mode in place_order + 6-pair verification`
  4. `5fb4c7c61 docs(plan): single plan system (PLAN_TODO + plan/)`
  5. `e0157beeb docs(truth): regenerate TRUTH.md for W0 baseline`
  6. `43783e489 docs(agents): reconcile AGENTS.md with verified code anchors`
  7. `c9af14359 fix(pnl): gross/net P&L computation + smoke test session log`
  8. `ad24630dd docs(verification): final verification + 6 new strategies`
  9. `ff49ab7ba docs: list all 6 new strategies in README`
  10. `170be15ad Add 3 additional strategies: amihud_reversal, hawkes_momentum, vol_managed_momentum`

## 2. Registered strategies
- `StrategyRegistry.list_strategies()` → **96 strategies** (file: `quant_nanggroe/engine/strategies/registry.py`, imported via `quant_nanggroe.engine.strategies.registry`).
- Includes new additions: amihud_reversal, hawkes_momentum, vol_managed_momentum, momentum_breakout_strategy, native_smc, x_trend_few_shot, etc. Admission state (live vs archived) UNVERIFIED by this audit (57 archived under `engine/strategies/archive/` per AGENTS.md; TRUTH.md is generator-only).

## 3. Risk gates (file:line)
- `quant_nanggroe/engine/risk/trading_permission.py:29` `MIN_OOS_PROFIT_FACTOR = 1.30`
- `:31` `MIN_OOS_TRADES = 200`
- `:34` `MAX_PLAUSIBLE_OOS_TRADES = 1_000_000`
- `:179` `evaluate_permission` (default-deny with reason codes); `:415` `enforce_trading_permission` raises `TradingPermissionDenied`.
- `quant_nanggroe/engine/risk/constants.py:224` `MT5_SYMBOL_MAP: dict[str, str] = {`
- `quant_nanggroe/exchange/mt5_broker.py:958` `def _resolve(self, symbol: str) -> str:`; `:186` `_resolve_policy_identity`.
- `quant_nanggroe/engine/risk/kill_switch.py` exists (1853 lines). Trigger surface UNVERIFIED beyond file presence.

## 4. MT5 connection status
- `MetaTrader5.initialize()` (default) and with `C:\Program Files\MetaTrader 5\terminal64.exe` both return **False**; `last_error() = (-10005, 'IPC timeout')`; `account_info() = None`.
- Verdict: **MT5 terminal not running / not connected.** Broker identity UNRESOLVED this run (consistent with AGENTS.md capital NO-GO until MT5 account identity resolved).

## 5. Journal stats (sqlite3, no app import)
- Canonical journal per `engine/journal_sync.py:12` `_JOURNAL_DB` = `quant_nanggroe/data/qna_trade_journal.db` (811,008 bytes).
- Tables/rows: `trades 904`, `signal_context 2380`, `broker_ticket_claims 12`, `_sync_meta 1`, `sqlite_sequence 1`.
- Root `data/qna_trade_journal.db` = 0 bytes (stale/empty) — confirms docs authority note that root copy is stale; use canonical path.
- `JOURNAL_DB` export handle: `engine/journal_sync.py:16`.

## 6. Docs drift
- `docs/*.md` count = **117** (top-level docs dir).
- `plan/plan_lint.py` → **PASS** (91 tasks, 73 done, 18 waves, 12 domains; 0 errors, 17 warnings: empty write_scope / missing context paths — T12.x–T14.x).

## 7. Import/quality gates
- `python scripts/check_imports.py` → `check_imports: clean -- no module imports an undefined package name` (exit 0).
- `python plan/plan_lint.py` → RESULT: PASS (verbatim above).

## Unverified / gaps flagged
- Strategy admission state (live vs archived) not re-verified this run (TRUTH.md generator-only; AGENTS.md says 57 archived).
- kill_switch trigger surface and MT5 account identity: UNVERIFIED (terminal not running).
- Working tree is heavily dirty; audit did not modify or commit anything.

**No code changes made. No commit performed.**
