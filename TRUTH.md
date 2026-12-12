# TRUTH.md — measured repo state

**Generated file. Do not hand-edit.** Regenerate with `python scripts/verify_truth.py`; CI runs it with `--check`.

Generated: **2026-12-12 03:20 UTC** · HEAD-derived, not doc-derived.

Every other `*.md` in this repo is hearsay. This file is measured.

## Product

**Quant Nanggroe Algorithmics**

## Capital verdict

<!-- truth:local:start -->
- Trading permission map: **BLOCKED_ALL — no strategy holds OOS validation** (`data/trading_permission.json`, 0 strategies admitted).
- Kill switch: **active** (level `level_3`, reason `manual`).
- MT5 account identity: **UNRESOLVED** (`.env` login is SET (9-digit login, sha256:31b56e29) — the credential itself is never printed; live terminal has been reported under a different number).

**No validated edge exists. Real capital is NO-GO, enforced in code, not by policy.**
<!-- truth:local:end -->

## PnL

<!-- truth:local:start -->
- **SPLIT-BRAIN PnL SSOT.** Two `qna_trade_journal.db` files exist. Only one holds trades:
  - `quant_nanggroe\data\qna_trade_journal.db` — 135,168 bytes, trades=146
  - `data\qna_trade_journal.db` — 0 bytes, trades=n/a
  Canonical: `quant_nanggroe/data/qna_trade_journal.db` (146 trades). Any reader resolving a different path sees an empty ledger.
  - **`data\qna_trade_journal.db` holds 0 rows and is NOT a result.** It is a stale copy while the canonical journal holds 146 trades. Any statistic read from it is VOID -- it is not a measured 'no trading happened'. Use the canonical path or read nothing.
- `quant_nanggroe\data\qna_trade_journal.db`: 24 of 146 rows are `outcome='unresolved'` -- **exits whose P&L was never observed**; 1 carry `pnl` = 0.0; 142 carry no close reason; 137 are `strategy='unknown'`.
- `quant_nanggroe\data\qna_trade_journal.db`: net PnL **+9.95**, profit factor **3.564**, max drawdown **-3.81** over 146 rows (4 win / 5 loss / 1 measured flat), ordered by `close_time, rowid`. 24 further rows are `outcome='unresolved'` with a NULL P&L -- exits the broker never priced. They are excluded from every ratio above and must not be read as measured flat outcomes.
- **These figures reproduce exactly from the journal, but 136 rows carry no exit evidence** (pnl null/0.0 *and* exit_price null/0.0) — exits that were never recorded. They are booked as zero PnL. That does **not** move the profit factor — a 0.0 lands in neither gross leg, so gross profit and gross loss are identical with and without them (verified by SQL against this journal). What they do inflate is the trade count `n`, which deflates the win rate and per-trade expectancy. Read the edge as **unproven in both directions**; read the win rate as a **lower** bound, not the profit factor as an upper one.
<!-- truth:local:end -->

## Code

- Live `.py` (excludes archive/, docs/_attic/, node_modules, venv): **1555**
- Parse failures: **0**
- `@StrategyRegistry.register` decorators: **116** across **114** files (LIVE only)
- Archived strategies under `engine/strategies/archive/`: **57** decorators across **57** files — **not live, not counted above**
- Naive sum of both trees: 173 — this is the number older docs quoted, and it was always wrong.
- `@AgentRegistry.register` registrations: **9**
- Dashboard pages (`page.tsx`): **46**
- API route files: **47**

## Git

<!-- truth:local:start -->
- `reconstruct_rust` vs its upstream: ahead **0**, behind **0** — **snapshot at generation, not live.** Excluded from the staleness check because the commit that regenerates this file increments it. Run `git rev-list --left-right --count reconstruct_rust...@{upstream}` for the current value.
<!-- truth:local:end -->

## Docs

<!-- truth:local:start -->
- `*.md` on disk (live tree): **0**
- Tracked by git: **644** · **not visible to git: 141**
- `docs/`: 65 on disk, 64 committable (git check-ignore). `.gitignore` sets `docs/*` and carries 47 `!docs/` allow-patterns; `.git/info/exclude` does not list `/docs`. **1 docs under `docs/` cannot be committed, reviewed, or restored from history.**
- Files quoting the fabricated P&L as a reference point: **0**
- Files carrying the `SUPERSEDED` banner (superseded by this file, still on disk and still quotable): **1**

The injected `Doc status` banner now appears on **0** files — the sweep replaced it everywhere. The count above is the remaining superseded backlog, not the injected banner: those two were the same number until the detector was pointed at the string actually on disk.
<!-- truth:local:end -->

<!-- truth:local:start -->
Superseded by this file. Full list:

- `docs/adr/0001-initial-decisions.md`
<!-- truth:local:end -->
