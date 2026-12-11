# QNA Status — Ground Truth (2026-09-13)
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.

## REAL-ONLY Mode: ✅ ENFORCED + P1-P5 OVERHAUL

**All paper/simulation/mock fallbacks REMOVED from core execution path.**

> ## 📊 VERIFIED STATE — 2026-09-28 (supersedes any figure below)
>
> This document predates a full repo audit. **Do not trust its counts without
> re-checking.** Measured against the live tree today:
>
> | Claim type | Document says | **Verified** |
> |---|---|---:|
> | Python files | 838 / 1431 / 18079 / 3750 | **924** |
> | Syntax failures | 11–12 | **0** (all failures are in `archive/external_backup/`) |
> | Strategies | 83 / 212 / 142 files | **141 `@StrategyRegistry` registrations** |
> | Orphan modules | 464 / 542 / 133 | **scope-dependent — see below** |
> | Dashboard routes | — | **35 pages, 105 API handlers** |
> | Backend endpoints | — | **179 OpenAPI paths** |
>
> **Why the counts disagreed for months:** `docs/_attic/.audit-memory/` contains a
> full copy of the tree — 502 `.py`, 54% the size of the live code. Any scan
> that did not exclude it reported roughly double. Correct exclusions:
> `.git .venv node_modules __pycache__ .next graphify-out archive backups docs/_attic docs/vault`.
>
> ### Trading reality
> **`edge` does not exist** in any database or module. No strategy here has a
> validated edge: whole-book **PF 1.071** against a **−1,852.90** max drawdown,
> and `ensemble` — the only candidate — **fails walk-forward at OOS PF 0.999**.
>
> **Current live state: `kill_switch_active: false` (`AUTO_EXPIRED`) — the system
> is ARMED with no validated edge behind it.**
>
> Read first: `STATUS_INDEX.md`, `TRADING_CAPITAL_VERDICT.md`,
> `ENSEMBLE_WALK_FORWARD.md`, `MD_DOCUMENTATION_MANIFEST.md`.

**P5 CRITICAL: DrawdownMonitor re-baseline fix deployed.**

### Core Execution Files (verified py_compile clean)
| File | Change | Status |
|------|--------|--------|
| `engine/execution/manager.py` | PaperBroker import removed, REAL-ONLY fail-closed | ✅ |
| `exchange/factory.py` | PaperExchangeBroker removed, `supports_paper_trading` field removed | ✅ |
| `cli.py` | `--paper` default `True` → `False` | ✅ |
| `engine_production_bridge.py` | SyncPaperBroker removed, REAL-ONLY enforced | ✅ |
| `agents/tools/execution.py` | `_get_paper_broker` → RuntimeError if MT5 unavailable | ✅ |
| `agents/trader/tools.py` | REAL-ONLY, wired to ProductionExecutionManager | ✅ |
| `live_engine.py` | Hardcoded 10000 → `starting_capital` variable | ✅ |
| `engine/autonomous_self_loop.py` | `_get_recent_trades` reads `trades.csv` only | ✅ |

### API Routes (verified py_compile clean)
| File | Change | Status |
|------|--------|--------|
| `api/routes/credentials.py` | `paperTradingMode: True` → `False` | ✅ |
| `api/routes/ecosystem.py` | `QNAI_TRADING_MODE` default `"paper"` → `"live"` | ✅ |
| `api/routes/pipeline_status.py` | execution mode `"paper"` → `"live"`, `live_only: True` | ✅ |
| `api/routes/trading.py` | Paper/MT5/crypto docstrings removed | ✅ |
| `api/routes/monitor.py` | `/root/paper_runs/qna-paper-run-001` → `/root/qna-state` | ✅ |

### Remaining Paper References (acceptable — non-functional)
- `quant_nanggroe/engine/execution/brokers/paper.py` — legacy file, not imported anywhere
- `quant_nanggroe/data/providers/alpaca.py` — external Alpaca service `paper` parameter
- `quant_nanggroe/config/settings.py` — `alpaca_paper` config field
- `quant_nanggroe/cli.py` — `--paper` flag exists but `default=False`
- `quant_nanggroe/api/routes/credentials.py` — JSON field name `paperTradingMode`

### Graphify Knowledge Graph
- `graphify-out/graph.json`: 28,208 nodes, 52,870 links
- Updated via `graphify update .` (AST-only, no LLM)

### Live Trading Verification
**REQUIRED:** MT5 terminal64.exe running + Valetax account 372044706
- Code enforces: `RuntimeError` if MT5 not connected
- No silent degradation to paper/simulation
- Real ticket from Valetax 372044706 = proof of REAL-ONLY

### Next Actions
1. Start MT5 terminal64.exe
2. Run live cycle: `launch.bat daemon`
3. Capture real ticket as proof

### P5 Fixes (2026-09-13)
| Fix | File | Change | Status |
|-----|------|--------|--------|
| DrawdownMonitor re-baseline | `engine/risk/drawdown.py:71` | First `update()` re-baselines peak to real equity | ✅ |
| MSNR strategy added | `engine/strategies/msnr.py` | S/R breakout (HH/LL + ATR SL/TP), @StrategyRegistry.register | ✅ |
| MSNR auto-import | `engine/strategies/__init__.py` | Auto-loaded by `list_strategies()`, 79 live strategies total | ✅ |

### Known Open Issues
- MSNR NOT yet WF-validated or CPCV-admitted — will generate signals but allocation gate blocks execution
- 8 pre-existing ruff violations (trading.py E402×3 E501×3, scheduler.py E902) — untouched
- `qna_trade_journal.db` 0 bytes — journal table never created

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
- Combined safety-focused targeted rerun: **103 passed** across five test files for account identity, kill switch, lifecycle evidence, retcodes, and order attribution.
- A post-fix full-suite run is unverified: an earlier run stopped on the now-fixed missing `account_info()` fake. Subsequent runner handles were lost near 32%; duplicate runs were stopped. No complete post-fix suite result is available.
- Current permission evidence admits zero strategies (`data/trading_permission.json`); real-capital trading is NO-GO.
- `scripts/audit_all_strategies.py` is absent from this checkout; legacy audit counts are not current permission evidence.

## 2026-10-11 Safety Audit Checkpoint

- Test coverage from successful disjoint file batches: **2,009 passed, 1 skipped** across 142 test files; focused post-fix PID regression file rerun: **11 passed**.
- Windows PID liveness checks in `monitor.health` and `live_engine.is_running` now use a shared kernel-handle probe. `os.kill(pid, 0)` remains only in that helper's POSIX branch.
- Focused Ruff on the four PID-related files, `py_compile` on the three changed production modules, and `git diff --check` pass. Repository-wide Ruff remains failing with 314 findings; `mypy` and `gitleaks` are unavailable.
- Read-only canonical-journal measurement (2026-10-11): the unattributable default-magic bucket has 38 in-sample and 38 OOS measured trades; headline OOS PF **2.255**, net **+89.37**. Fifteen OOS trades straddle the split; purging them changes OOS to PF **0.245**, net **−22.37** on 23 trades. Only 76 of 328 bucket rows enter folds; 336/861 journal rows lack P&L measurement. Diagnostic only; not permission evidence.
- Current permission registry admits zero strategies (`data/trading_permission.json`); real-capital trading is NO-GO. No orders were sent and no permission evidence was added.
- `scripts/audit_all_strategies.py` is absent from this checkout; legacy strategy audit counts are not current permission evidence.
- `verify_truth.py --check` output/exit could not be captured; `TRUTH.md` was already user-modified and was left untouched.
- Full mission remains open pending complete CI gate evidence, attributable strategy OOS evidence, and release-readiness review.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
