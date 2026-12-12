> **ARCHIVED FILE_INVENTORY_REPORT.md — do not act on this file at the repo root.**
>
> SUPERSEDED by FILE_INVENTORY_REPORT_FINAL.md, which is archived alongside it. Retained so the earlier measurement is not lost.
>
> Moved by the 2026-10-02 repo classification. It was reachable from
> nothing: no doc linked to it, no code named it, no script read it.
> Content is preserved verbatim below. Original path: `FILE_INVENTORY_REPORT.md`.

---

# Quant-Nanggroe-AI-worktree — Complete File Inventory & Gap Analysis
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.

**Generated:** 2026-09-25 | **Repository:** D:/repositories/Quant-Nanggroe-AI-worktree

---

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
> validated edge. **Both the whole-book PF and the max drawdown are now UNKNOWN** —
> they derive from 364 journal rows whose `pnl` is exactly `0.0` (see
> `P4_JOURNAL_VERDICT.md`). What survives independently: `ensemble` **fails
> walk-forward at OOS PF 0.999**.
>
> **Current live state: `kill_switch_active: false` (`AUTO_EXPIRED`) — the system
> is ARMED with no validated edge behind it.**
>
> Read first: `STATUS_INDEX.md`, `TRADING_CAPITAL_VERDICT.md`,
> `ENSEMBLE_WALK_FORWARD.md`, `MD_DOCUMENTATION_MANIFEST.md`.


## 1. FILE COUNTS BY CATEGORY

| Category | Count | Notes |
|----------|-------|-------|
| **Python modules (.py)** | 1,414 | Non-archive, syntax-verified |
| **Markdown docs (.md)** | 1,026 | Includes docs/, dashboard docs, root |
| **JSON files (.json)** | 7,286 | Mostly dashboard build artifacts (.next) |
| **YAML configs (.yaml/.yml)** | 374 | Config files + dashboard config |
| **TOML configs (.toml)** | 10 | pyproject.toml + variants |
| **CSV data (.csv)** | 277 | Backtest results, market data |
| **Pickle files (.pkl)** | 12 | Model caches |
| **Shell scripts (.sh)** | 52 | Launcher scripts |
| **Batch scripts (.bat)** | 10 | Windows launchers |
| **Text files (.txt)** | 584 | Logs, docs |
| **JSONL (.jsonl)** | 19 | Streaming logs |
| **Config (.cfg/.ini)** | 9 | Misc configs |
| **Parquet (.parquet)** | 0 | None found |

**Total tracked files (excl. .venv, node_modules, .git, __pycache__, archive, .next): ~11,000**

---

## 2. PYTHON SYNTAX VERIFICATION
✅ **All 1,414 non-archive .py files compile without syntax errors**  
(One minor warning: `scripts/broker_diagnostic.py:7` invalid escape sequence `\\P` — benign)

---

## 3. CANONICAL.md CLAIMS vs REALITY (GAP ANALYSIS)

### 3.1 MISSING MODULES CLAIMED IN CANONICAL.md

| Module (per CANONICAL) | Status | Notes |
|------------------------|--------|-------|
| `engine/vector_manifold.py` | ❌ **MISSING** | Archived at `archive/dead_code/vector_manifold.py` |
| `engine/grid_executor.py` | ❌ **MISSING** | Archived at `archive/engine_legacy/grid_executor.py` |
| `engine/shadow/scanner.py` | ❌ **MISSING** | Not in archive either |
| `engine/vector/observability.py` | ❌ **MISSING** | Planned per v8.0.22 §15.9 |
| `engine/orderflow` (dir) | ❌ **MISSING** | No orderflow directory in engine/ |
| `engine/indicators` (dir) | ❌ **MISSING** | Not present |
| `engine/projection` (dir) | ❌ **MISSING** | Not present |
| `engine/alerting` (dir) | ❌ **MISSING** | Not present |
| `engine/data_quality` (dir) | ❌ **MISSING** | Not present |
| `engine/external` (dir) | ❌ **MISSING** | External deps in archive/external_backup/ |
| `engine/risk/quick_veto.py` | ❌ **MISSING** | Archived at `archive/engine_legacy/quick_veto.py` |
| `engine/risk/profile_mapper.py` | ❌ **MISSING** | Not found anywhere |
| `engine/risk/vix_gate.py` | ❌ **MISSING** | Not found anywhere |
| `engine/risk/orderflow_monitor.py` | ❌ **MISSING** | Not found anywhere |
| `engine/risk/causal_engine.py` | ❌ **MISSING** | Not found anywhere |
| `scripts/qna_tray.py` | ❌ **MISSING** | Archived at `archive/qna_tray.py` |
| `scripts/run_multisymbol_wf.py` | ❌ **MISSING** | Not found; `scripts/run_walkforward.py` exists |
| `scripts/auto_release.py` | ❌ **MISSING** | `scripts/AUTO_RELEASE_SYSTEM.py` exists instead |
| `api/routes/pipeline_status.py` | ❌ **MISSING** | Archived at `archive/dead_routes/pipeline_status.py` |

### 3.2 MODULES CLAIMED MISSING BUT EXIST

| Module | CANONICAL Claim | Reality |
|--------|-----------------|---------|
| `engine/integration` | MISSING | ✅ EXISTS (2 files) |
| `engine/evolution` | MISSING | ✅ EXISTS (9 files) |

### 3.3 MODULES EXISTING BUT NOT IN CANONICAL'S ENGINE SUBDIRS LIST (39 claimed)

**Actual engine/ subdirectories found:** 31  
**Missing from CANONICAL's 39:** indicators, projection, alerting, data_quality, orderflow, external, vector/, euclidean/, grid/

---

## 4. ORPHANED / DEAD CODE

### 4.1 Files with Same Name in Multiple Locations (True Duplicates)
The `docs/_attic/.audit-memory/` directory mirrors the entire `quant_nanggroe/` tree — **~800 duplicate files** from an old audit snapshot. These are in `.gitignore`'d `docs/_attic/` but still tracked in the file count.

### 4.2 Modules Never Imported (Potential Orphans)
Top candidates (exclude `__init__.py`, entry points):
- `quant_nanggroe/engine/bond_scorer.py` (also in `core/scoring/`)
- `quant_naggroe/engine/macro_scorer.py` (also in `core/scoring/`)
- `quant_naggroe/engine/positioning_scorer.py` (also in `core/scoring/`)
- `quant_naggroe/engine/sentiment_scorer.py` (also in `core/scoring/`)
- `quant_naggroe/engine/technical_scorer.py` (also in `core/scoring/`)
- `quant_naggroe/engine/volatility_scorer.py` (also in `core/scoring/`)
- `quant_naggroe/engine/observability.py` (generic OTel, not vector/)
- `quant_naggroe/engine/autoswitch.py` (legacy)
- `quant_naggroe/engine/nim_provider.py` (referenced in old `__init__.py`)
- `quant_naggroe/engine/market_state.py` (legacy)
- `quant_naggroe/engine/pressure.py` (legacy)

**Core scorers duplicated between `core/scoring/` (canonical) and `engine/` (legacy)** — 6 files.

---

## 5. ANOMALIES & CONFLICTS

### 5.1 Duplicate Implementations
| Module | Locations | Notes |
|--------|-----------|-------|
| `mean_reversion.py` | `engine/strategies/`, `engine/strategy/strategies/`, `strategies/` | 4 copies |
| `pairs_trade*` | `engine/strategies/`, `engine/strategy/strategies/`, `strategies/` | 3 variants |
| `trend_follow*` | `engine/strategies/`, `strategies/` | 2 copies |
| `tsmom*` | `engine/strategies/`, `strategies/` | 2 copies |
| `xgboost_alpha*` | `engine/strategies/`, `strategies/` | 2 copies |
| `mt5_broker.py` | `connectors/`, `exchange/` | Same file, different imports |

### 5.2 Conflicting Configurations
- **Risk constants**: `engine/risk/constants.py` (hardcoded) vs `config/risk_config.json` (hot-reload UI) — 4-axis layering added in v8.1.2 but `MAX_RISK_PER_TRADE` still referenced directly in some paths
- **Journal DB**: `data/qna_trade_journal.db` exists (16384 bytes, tables `trades`+`positions`, 0 rows) — CANONICAL confirms, but earlier claimed "0 bytes no table"

### 5.3 Stale Documentation References
- CANONICAL §3 lists 39 engine subdirs — **actual: 31**
- CANONICAL §7 claims 38 FastAPI route modules — **verified: 38 on disk, 36 live, 2 commented** ✅
- CANONICAL §15 claims 994 git-tracked .py — **actual non-archive: 1,414** (git ls-files includes archive)
- CANONICAL §15.9 claims `vector_manifold.py` LIVE — **actually archived**
- CANONICAL §15.9 claims `grid_executor.py` LIVE — **actually archived**
- CANONICAL §15.9 claims `shadow/scanner.py` LIVE — **missing entirely**

---

## 6. MISSING MODULES REFERENCED IN CODE

Based on import analysis (partial), these internal modules are imported but not found on disk:
- `quant_naggroe.engine.vector_manifold` (imported by `api/routes/vector.py`)
- `quant_naggroe.engine.grid_executor` (imported by vector status)
- `quant_naggroe.engine.shadow.scanner` (imported by shadow module)
- `quant_naggroe.engine.orderflow` (referenced in CANONICAL but no dir)
- `quant_naggroe.external.*` (kronos, mue_x, hidden_regime, backtesting, smc, orderflow_map — all in `archive/external_backup/`)

---

## 7. ARCHIVE CONTENTS (Not in Active Tree)

| Archive Section | Size | Key Contents |
|----------------|------|--------------|
| `archive/dead_code/` | ~30 files | vector_manifold, autonomous_self_loop, cli, event_engine, matrix_profile, launch_purified |
| `archive/dead_routes/` | 11 files | agentic, analytics, ecosystem, ensemble, fred, otto_proxy, personas, pipeline_status, sec_edgar, security_tools, wiring_compat |
| `archive/engine_legacy/` | 7 files | engine_production_bridge_purified, grid_executor, limits, quick_veto, strategy_auto_disable, tail_risk_hedge |
| `archive/external_backup/` | 4 full repos | backtesting, hidden_regime, kronos, mue_x, orderflow_map, smc |
| `archive/scripts_rot_*/` | ~30 files | Old optimization/backtest scripts |
| `archive/tests_backup/` | ~200 files | Old test suite |
| `archive/strategy_legacy_*/` | ~10 files | Old strategy registry |

---

## 8. DASHBOARD STATUS

- **Pages (`page.tsx`)**: 34 verified (CANONICAL: 34 ✅)
- **API proxies (`route.ts`)**: 105 (CANONICAL: 105 ✅)  
- **Mock fallbacks remaining** (per CANONICAL §8.4):
  - Agents roster: `FALLBACK_AGENTS` at `agents/page.tsx:28`
  - Security events: `FALLBACK_EVENTS` at `security/page.tsx:24`
  - Tools list: `FALLBACK_TOOLS` at `tools/page.tsx:24`
- **Build artifacts**: `.next/` directory present (excluded from counts)

---

## 9. TEST INVENTORY

| Test Location | Files | Status |
|---------------|-------|--------|
| `tests/` (pytest testpaths) | 3 | `test_agentic/`, `test_engine/`, etc. |
| `quant_naggroe/tests/` (pytest testpaths) | 3 | Unit tests |
| `scripts/test_*.py` | 9 | Standalone test scripts |
| **Total pytest collected** | **78** | 75 pass / 3 skip (per CANONICAL) |

---

## 10. KEY METRICS SUMMARY

| Metric | CANONICAL Claim | Verified Reality |
|--------|-----------------|------------------|
| Git-tracked .py files | 994 | 1,414 non-archive (git includes archive) |
| Strategy files (non-archive) | 84 | Need recount — `engine/strategies/` has ~100+ |
| Strategy files (archive) | 58 | Archived strategies exist |
| FastAPI route modules | 38 | ✅ 38 on disk |
| Route decorators | 190 | Need recount |
| Live routers (include_router) | 36 | ✅ 36 live, 2 commented |
| Dashboard pages | 34 | ✅ 34 |
| Dashboard API proxies | 105 | ✅ 105 |
| Risk modules (incl `__init__`) | 23 | ✅ 22 files found |
| Missing risk modules | 5 | ✅ quick_veto, profile_mapper, vix_gate, orderflow_monitor, causal_engine |
| Pipeline stages | 15 | Architecture diagram shows 15 |
| Registered agents | 9 | ✅ 9 in `agents/` subdirs |
| Engine subdirs | 39 | ❌ Actual: 31 |
| Commits | 743 | Need `git rev-list --count HEAD` |
| Journal DB | 16384 bytes, 0 rows | ✅ Confirmed |
| Daemon PID | 11252 (stale) | ✅ Confirmed dead |
| LiveModeGuard | 0 hits (not exist) | ✅ Confirmed |

---

## 11. RECOMMENDED ACTIONS

### Priority 1: Fix Documentation Drift
1. Update CANONICAL.md §3 engine subdirs list (39 → 31)
2. Mark `vector_manifold.py`, `grid_executor.py`, `shadow/scanner.py` as ARCHIVED not LIVE
3. Remove `engine/indicators`, `engine/projection`, `engine/alerting`, `engine/data_quality`, `engine/orderflow`, `engine/external` from claimed modules
4. Add `engine/integration`, `engine/evolution` to documented modules

### Priority 2: Resolve Duplicates
1. Delete legacy scorer duplicates in `engine/` (6 files) — keep `core/scoring/`
2. Consolidate `mean_reversion`, `pairs_trade*`, `trend_follow*`, `tsmom*`, `xgboost_alpha*` — pick canonical location
3. Unify `mt5_broker.py` — single source in `connectors/`

### Priority 3: Missing Modules Decision
For each MISSING module claimed in CANONICAL:
- **Restore from archive**: `vector_manifold.py`, `grid_executor.py`, `quick_veto.py`, `pipeline_status.py`
- **Implement**: `shadow/scanner.py`, `engine/orderflow/`, `engine/indicators/`, `profile_mapper.py`, `vix_gate.py`, `orderflow_monitor.py`, `causal_engine.py`
- **Remove from docs**: `scripts/qna_tray.py` (archived), `scripts/run_multisymbol_wf.py` (superseded), `scripts/auto_release.py` (renamed)

### Priority 4: Clean Archive Mirror
Remove `docs/_attic/.audit-memory/` from git tracking (add to `.gitignore`) — 800+ duplicate files inflating counts.

---

## 12. VERIFICATION COMMANDS

```bash
# Count non-archive Python files
find . -name "*.py" ! -path "./.venv/*" ! -path "./node_modules/*" ! -path "./.git/*" ! -path "./__pycache__/*" ! -path "./archive/*" ! -path "./docs/_attic/*" ! -path "./dashboard/node_modules/*" ! -path "./dashboard/.next/*" | wc -l

# Verify all syntax
python -c "
import os, ast
for root, dirs, files in os.walk('.'):
    dirs[:] = [d for d in dirs if d not in {'.venv','node_modules','.git','__pycache__','.pytest_cache','archive','dashboard'}]
    for f in files:
        if f.endswith('.py'):
            full = os.path.join(root, f)
            try:
                ast.parse(open(full).read(), filename=full)
            except SyntaxError as e:
                print(f'SYNTAX ERROR: {full}: {e}')
"

# Check for missing modules referenced in CANONICAL
for f in quant_nanggroe/engine/vector_manifold.py quant_naggroe/engine/grid_executor.py quant_naggroe/engine/shadow/scanner.py quant_naggroe/engine/vector/observability.py; do test -f $f && echo EXISTS $f || echo MISSING $f; done
```
<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
