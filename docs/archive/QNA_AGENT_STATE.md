> **ARCHIVED** — historical document; not current state.

⚠️ TIER 5 — read hearsay; CANONICAL.md is authoritative

# QNA Agent State — Quant Nanggroe AI (Quant Nation)
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


**Owner:** Mulky Malikul Dhaher | INFJ-T | Dhaher Labs
**Updated:** 2026-09-13 (P1-P5 overhaul + MSNR strategy + drawdown fix)
**Current Phase:** REAL-ONLY enforced. All execution paths crash (RuntimeError) if MT5 unavailable. No paper, no simulation, no silent degradation.

---

> ## 📊 VERIFIED STATE — 2026-09-28 (supersedes any figure below)
>
> This document predates a full repo audit. **Do not trust its counts without
> re-checking.** Measured against the live tree today:
>
> | Claim type | Document says | **Verified** |
> |---|---|---:|
> | Python files (live) | stale counts removed | see `TRUTH.md` |
> | Syntax failures | 11–12 | **0** (all failures are in `archive/external_backup/`) |
> | Strategies | stale counts removed | see `TRUTH.md` |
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
> ### Trading reality
> **`edge` does not exist** in any database or module. No strategy here has a
> validated edge. **Both the whole-book PF and the max drawdown are now UNKNOWN** —
> they derive from 364 journal rows whose `pnl` is exactly `0.0` (see
> `P4_JOURNAL_VERDICT.md`). What survives independently: `ensemble` **fails
> walk-forward at OOS PF 0.999**.
>
> ~~**Current live state: `kill_switch_active: false` (`AUTO_EXPIRED`) — the system~~
> ~~is ARMED with no validated edge behind it.**~~ ⛔ **2026-10-15 CORRECTION below**
>
> Read first: `STATUS_INDEX.md`, `TRADING_CAPITAL_VERDICT.md`,
> `ENSEMBLE_WALK_FORWARD.md`, `MD_DOCUMENTATION_MANIFEST.md`.


## SCORECARD (2026-09-13 — verified py_compile + grep clean)

| Item | Status | Evidence |
|------|--------|----------|
| Entry point resolution | ✅ | `qna.py` via `launch.bat` |
| REAL-ONLY enforcement | ✅ | All paper brokers removed, fail-closed RuntimeError |
| Live broker | ⛔ **NOT LIVE** | ~~✅ ValetaxIntl-Live2 372044706, $1,467~~ **2026-10-15** — `.env`=`QNA_MT5_LOGIN=<REDACTED>` (no 372044706); `broker_diagnostic.json` balance=1000.0, `tradeable_symbols:[]`; `mt5_phase5_probe.json initialize:false` IPC `-10003` |
| manager.py WIB | ✅ | `engine/execution/manager.py` — REAL-ONLY, no paper fallback |
| 84 strategy wiring | ✅ | `@StrategyRegistry.register` — 84 non-archive (58 archive opt-in = 142 files / 144 decorators; verified 2026-09-24) |
| MSNR strategy | ✅ | `engine/strategies/msnr.py` — S/R breakout, auto-imported |
| Exchange factory | ✅ | PaperExchangeBroker removed, no paper handler |
| Production bridge | ✅ | SyncPaperBroker removed, REAL-ONLY enforced |
| Drawdown re-baseline | ✅ | `engine/risk/drawdown.py` — first update re-baselines peak |
| Graph knowledge graph | ✅ | node/link counts unverified |

---

## REAL-ONLY HARDENING (2026-09-13)

### Commits
1. `81700f6b` — QNA REAL-ONLY hardening: remove all paper/simulation fallbacks (8 files)
2. `8765533e` — fix hardcoded 10000 + remove remaining paper refs (3 files)
3. `aca5d96f` — remove paper mode from API routes + ecosystem defaults (9 files)
4. `c012b3c1` — clean remaining paper references from agents + monitor docs (2 files)
5. `11821d95` — remove paper from monitor.py state dir + autonomous_self_loop.py trades (2 files)

### Files Modified (py_compile verified)
| File | Change |
|------|--------|
| `engine/execution/manager.py` | PaperBroker removed, REAL-ONLY fail-closed |
| `exchange/factory.py` | PaperExchangeBroker removed, no paper handler |
| `cli.py` | `--paper` default `True` → `False` |
| `engine_production_bridge.py` | SyncPaperBroker removed |
| `agents/tools/execution.py` | RuntimeError if MT5 unavailable |
| `agents/trader/tools.py` | REAL-ONLY, wired to ProductionExecutionManager |
| `live_engine.py` | Hardcoded 10000 → starting_capital |
| `engine/autonomous_self_loop.py` | reads trades.csv only |
| `api/routes/credentials.py` | paperTradingMode: False |
| `api/routes/ecosystem.py` | QNAI_TRADING_MODE: "live" |
| `api/routes/pipeline_status.py` | execution: "live", live_only: True |
| `api/routes/trading.py` | Paper docstrings removed |
| `api/routes/monitor.py` | /root/paper_runs → /root/qna-state |

### SOUL.md Created
Full HERMES Autonomous Quant & Hedge Fund Organization directive (25 sections) at repo root.

---

## WHAT'S MISSING

- ~~**Live MT5 verification** — need terminal64.exe running + real ticket from Valetax 372044706~~ ⛔ **2026-10-15 CORRECTION** — MT5 IPC `initialize:false` (-10003); `.env` `QNA_MT5_LOGIN=<REDACTED>` (no 372044706). No live ticket possible. See correction below.
- **credentials.md.txt** — 100+ secrets, waiting for Mulky
- **docs/Rencana.md** — FASE 0 gaps G1-G12

> ⚠️ **CORRECTION (2026-10-15).** The 2026-09-13 state above (LIVE daemon, ARMED,
> 113901763 / Valetax 372044706 "fixed") was sourced from the `D:/D/` decoy mirror,
> **not** this tracked tree. Canonical evidence today:
> - `data/mt5_phase5_probe.json`: `initialize: false`, IPC error (-10003,
>   "Process create failed 'C:\Program Files\MetaTrader 5 Valetax\terminal64.exe'")
> - `.env`: `QNA_MT5_LOGIN=<REDACTED>` (no 113901763, no 372044706)
> - `data/broker_diagnostic.json`: balance 1000.0, `tradeable_symbols: []`, 0 positions
> - `data/execution_audit.jsonl`: 0 `ORDER_EXECUTED`
> - `data/kill_switch_state.json`: `level:0, is_active:false` (NOT level_3/AUTO_EXPIRED)
> - `data/trading_permission.json`: `strategies={}` — 0 admitted strategies
>
> Daemon PID, strategy counts and "113901763" claims are **unverified on canonical disk**.
> No live autonomous run has been launched. The decoy mirror edits at `D:/D/`
> are **not** part of this tracked repo.

## ARCHITECTURE TRUTH

**What actually works:**
- Single entry point `qna.py` ✅
- Risk layer: KillSwitch C5 + RiskGuard — fail-closed, weekly veto ✅
- Execution: REAL-ONLY — no paper/sim/mock fallback ✅
- **84 strategies** (142 incl archive = 84+58 files / 144 decorators) — 9 CPCV-admitted, 207 WF-validated ✅ (verified 2026-09-24)
- **launch.bat** single — WIB, PYTHONPATH="" ✅
- **manager.py** — weekly PnL, daily/weekly veto, one-position-per-symbol ✅
- **Universal path** — no hardcoded `E:\` ✅
- **node/link counts unverified** — graphify knowledge graph ✅

**Blocked:**
- MT5 terminal64.exe must be running for live trading
- `autonomous_cycle.py` hangs silently if MT5 not started (see qna-ops pitfall)

---

> **SSOT:** This file + `CANONICAL.md`
> **Last verification:** 2026-09-13 — all core files py_compile clean, zero paper in execution path


## 2026-09-22 CURRENT STATUS (Auto-updated)
- Daemon: LIVE (19160 PID) via watchdog
- Mode: WAITING for MT5 (no simulation, no mock)
- LERS Engine: BUILT and INTEGRATED
- Phantom Veto: FIXED (manager.py:603,625)
- Drawdown: FIXED (rebaseline working)
- OMP Sessions: PERSISTENT (PI_CODING_AGENT_DIR)
- CandleScheduler: sleep(5) idle-wait for MT5
- 3 Agents: researcher, trader, strategist
- RiskManager: 9-gate active
- Master Loop: 30m auto-check
- Calyx MCP: v1.0.8 Fly-LSH D=2048
- 11 Python procs alive
- All-clear: 100/100

## 2026-10-11 Safety Audit Checkpoint

- Test coverage from successful disjoint file batches: **2,009 passed, 1 skipped** across 142 test files; focused post-fix PID regression file rerun: **11 passed**.
- Fixed Windows PID liveness checks in `monitor.health` and `live_engine.is_running`: Windows now probes with kernel process handles instead of `os.kill(pid, 0)`. The only remaining `os.kill(pid, 0)` is the POSIX branch of the shared helper.
- Focused Ruff on the four PID-related files, `py_compile` on the three changed production modules, and `git diff --check` pass. Repository-wide Ruff remains failing with 314 findings; `mypy` and `gitleaks` are not installed in this environment.
- Read-only canonical-journal measurement (2026-10-11): default-magic bucket has 38 in-sample and 38 OOS measured trades; headline OOS PF **2.255**, net **+89.37**. It is not strategy-attributable; 15 OOS trades straddle the split, and purging them changes OOS to PF **0.245**, net **−22.37** on 23 trades. The bucket has 328 rows, only 76 measured into folds; the journal has 861 total rows with 336 lacking P&L measurement. This is diagnostic only, not permission evidence.
- `data/trading_permission.json` admits zero strategies. Real-capital trading remains NO-GO; no orders were sent and no permission evidence was manufactured.
- `scripts/audit_all_strategies.py` is absent from this checkout; older strategy audit figures are not current evidence.
- `verify_truth.py --check` output/exit could not be captured; `TRUTH.md` was already user-modified and was left untouched.
- C: had about 1.3 GB free. Only recent temp files and ~27 MB environment package cache were found; no files were deleted.
- GBrain sync is unavailable because its executable/config and orchestrator were not found. No unsupported search guidance was added.
- This checkpoint supersedes older “100/100”, live-daemon and strategy-count claims unless freshly verified.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:18:18 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
