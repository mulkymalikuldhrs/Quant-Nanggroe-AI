> **ARCHIVED** — historical document; not current state.

⚠️ TIER 5 — read hearsay; CANONICAL.md is authoritative

# COPILOT.md — Quant Nanggroe AI (Quant Nation)
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


See **AGENTS.md** (canonical). Below is a quick reference.

**Entry:** `python qna.py [daemon|api|status]` (hedge/unified/live legacy modes exist)

> ## 📊 VERIFIED STATE — 2026-09-28 (supersedes any figure below)
>
> This document predates a full repo audit. **Do not trust its counts without
> re-checking.** Measured against the live tree today:
>
> | Claim type | Document says | **Verified** |
> |---|---|---:|
> | Python files (live) | 838 / 1431 / 18079 / 3750 | **1,017 tree-wide · 806 in `quant_nanggroe/`** |
> | Syntax failures | 11–12 | **0** (all failures are in `archive/external_backup/`) |
> | Strategies | 83 / 212 / 142 files | **141 `@StrategyRegistry` registrations** |
> | Orphan modules | 464 / 542 / 133 | **scope-dependent — see below** |
> | Dashboard routes | — | **35 pages, 105 API handlers** |
> | Backend endpoints | — | **179 OpenAPI paths** |
>
> **Why the counts disagreed for months:** `docs/_attic/.audit-memory/` contained a
> full copy of the tree — 502 `.py`, 54% the size of the live code. Any scan
> that did not exclude it reported roughly double. **`docs/_attic/` was deleted
> on 2026-10-02** (8,466 files, 136.3 MB), so the double-counting source is
> gone, but the failure mode is not: the fix is a shared scope, not a deletion.
>
> **Regenerate any count in this table — do not copy it:**
>
> ```
> PYTHONPATH= python -c "import sys;sys.path.insert(0,'.');from pathlib import Path;\
> from quant_nanggroe.engine.scan_scope import walk_source;\
> print(sum(1 for p in walk_source(Path('.')) if p.suffix=='.py'))"
> ```
>
> The exclusion list lives in one place, `quant_nanggroe/engine/scan_scope.py`,
> and is pinned by `tests/test_scan_scope.py`. A tool that needs a different
> scope passes `extra_skip=...` so the deviation is visible at the call site.
> **A count written by hand into a document is the defect this table used to be.**
>
> ⚠️ **CORRECTION (2026-10-15).** `kill_switch_active: false / AUTO_EXPIRED / ARMED` and any Valetax acct/balance figure below are stale. Canon: `data/kill_switch_state.json` = `{level:0, is_active:false}` (fail-closed default, NOT AUTO_EXPIRED); `data/mt5_phase5_probe.json` = `initialize:false` IPC `-10003`; `.env` = `QNA_MT5_LOGIN=<REDACTED>` (no 372044706); `data/broker_diagnostic.json` = balance 1000.0, `tradeable_symbols:[]`; `data/trading_permission.json strategies={}`; `ORDER_EXECUTED:0`. The system is **NOT armed**; live-capital gate remains **SHUT**.
>
> Read first: `STATUS_INDEX.md`, `TRADING_CAPITAL_VERDICT.md`,
> `ENSEMBLE_WALK_FORWARD.md`, `MD_DOCUMENTATION_MANIFEST.md`.


**Key:**
- `PYTHONPATH=""` mandatory (Hermes venv leak)
- **MT5 C-API not thread-safe** — `copy_rates_from_pos` must run in thread that called `mt5.initialize()`. Executor threads fail silently.
- **get_rates returns numpy** — do NOT call `list()` on MT5 rates; destroys dtype names. Use `np.asarray()` directly.
- 84 strategies in `quant_nanggroe/engine/strategies/` via `@StrategyRegistry.register` (58 archive opt-in `QNA_ALLOW_ARCHIVE=1` = 142 files / 144 decorators; v8.2.0 CANONICAL SSOT — 9 admitted via CPCV, 207 WF-validated in walk_forward_registry.json; verified 2026-09-24)
- Scoring engine wiring disputed between audits — verify core/scoring imports before relying (FusionEngine + 8 scorers + MTFEngine 4-frame overlay + WeightEvolver in `run_once()`)
- KillSwitch C5 in `quant_nanggroe/engine/risk/kill_switch.py` — weekly 0 WIB via `launch.bat weekly-reset`, probe 0/32 CandleScheduler
- 4 git remotes, github2 diverged by 4141 files (full Next.js dashboard)
~~- Universal path auto-detect (no hardcoded `E:\` at runtime) — external deps in `quant_nanggre/engine/external/` (kronos, mue_x, hidden_regime) via `Path(__file__).parent / 'external'`; live broker ValetaxIntl-Live2 acct 372044706 BAL $1,445~~
 **2026-10-15 CORRECTION:** canonical `.env` has `QNA_MT5_LOGIN=<REDACTED>` (no `372044706`); `data/broker_diagnostic.json` balance `1000.0` (not `$1,445`), `tradeable_symbols:[]`. No live broker acct is published. Capital fail-closed; trading_permission admits 0 strategies.
- 10 exchange clients, 9 agents, 15-stage pipeline + `engine/execution/manager.py` (WIB weekly/PNL guard, one-position-per-symbol, fill-status gate)
- `archive/` = read-only orphan artifacts
- **SSOT:** `CANONICAL.md` v8.2.0 — ~~BAL 1445~~ (stale; 2026-10-15: balance=1000.0), weekly 0 WIB, probe 0/32, CPCV 207, launch.bat 1, manager.py WIB

**Ignore:** `paper_state/*.json`, `data/*`, `node_modules/`, `__pycache__/`, `archive/`
**Package:** `uv` (not pip, not poetry)
**Test env broken:** `pip uninstall langsmith` first

---

> **SSOT:** `CANONICAL.md` v8.2.0 — ~~BAL $1,445~~ (stale; 2026-10-15: balance=1000.0), weekly 0 WIB, probe 0/32, CPCV 207, launch.bat 1, manager.py WIB

---

> **SSOT:** `CANONICAL.md` v8.2.0 — ~~BAL $1,445~~ (stale; 2026-10-15: balance=1000.0), weekly 0 WIB, probe 0/32, CPCV 207, vector 6 modul live, risk per-symbol

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:18:18 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
