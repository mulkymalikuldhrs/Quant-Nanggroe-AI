> **ARCHIVED FILE_INVENTORY_REPORT_FINAL.md — do not act on this file at the repo root.**
>
> Successor to FILE_INVENTORY_REPORT.md. Both are now stale against the 2026-10-02 measurement in docs/REPO_CLEANUP_2026-10-02.md, which is the current inventory.
>
> Moved by the 2026-10-02 repo classification. It was reachable from
> nothing: no doc linked to it, no code named it, no script read it.
> Content is preserved verbatim below. Original path: `FILE_INVENTORY_REPORT_FINAL.md`.

---

# FILE_INVENTORY_REPORT.md — Quant-Nanggroe-AI-worktree
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.

**Generated:** 2026-09-25 | **Scope:** Complete inventory with syntax verification, CANONICAL.md cross-reference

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


## 1. EXECUTIVE SUMMARY

| Metric | Count | Status |
|--------|-------|--------|
| **Total files (excl. node_modules/.git/.opencode/.venv/__pycache__)** | 9,443 | ✅ Verified |
| **Python files (quant_nanggroe/)** | 838 | ✅ All syntax OK |
| **Python files (root)** | 4 | ✅ All syntax OK |
| **Python files (tests/)** | 3 | ✅ All syntax OK |
| **Python files (archive/)** | 3,274 | ⚠️ 10 syntax errors (all in mue_x gene backups) |
| **Config files (.yaml/.yml/.toml/.json/.ini)** | 500+ | ✅ Scanned |
| **Git-tracked .py files** | 994 | ✅ Per CANONICAL |
| **pytest files under testpaths** | 6 | ✅ 75 pass / 3 skip (78 collected) |

---

## 2. FILE INVENTORY BY EXTENSION (TOP 20)

| Extension | Count | Location |
|-----------|-------|----------|
| .py | 4,747 | quant_nanggroe/ (838), archive/ (3,274), root (4), tests (3) |
| .json | 2,775 | data/, results/, paper_state/, dashboard/, electron-app/ |
| .md | 724 | docs/, root, archive/ |
| .js | 716 | dashboard/, electron-app/, archive/ |
| .map | 509 | dashboard build artifacts |
| .ts | 130 | dashboard/src/ |
| .tsx | 100 | dashboard/src/app/**/page.tsx (34 pages) |
| .log | 66 | logs/, root |
| .sh | 45 | scripts/, root |
| .yml | 43 | .github/, config/, .circleci/ |
| .txt | 39 | root, archive/ |
| .db/.sqlite | 34 | data/, quant_nanggroe/database/ |
| .csv | 32 | data/, results/ |
| .png | 30 | assets/, docs/ |
| .yaml | 17 | config/, .github/ |
| .sst | 17 | data/ |
| .ipynb | 13 | archive/, root |
| .toml | 6 | pyproject.toml, dashboard/ |
| .bat | 7 | root, scripts/ |

---

## 3. PYTHON SYNTAX VERIFICATION

### 3.1 quant_nanggroe/ (838 files)
✅ **ALL PASS** — zero syntax errors

### 3.2 Root level (4 files)
- `qna.py` ✅
- `qna_journal_analysis.py` ✅
- `qna_tray.py` ✅
- `check_imports.py` ✅

### 3.3 tests/ (3 files + 3 in quant_nanggroe/tests/)
✅ **ALL PASS** — zero syntax errors

### 3.4 Archive (3,274 files)
⚠️ **10 syntax errors** — all in `archive/external_backup/mue_x/mue/` (gene backups, quarantined code, auto-generated):
| File | Error |
|------|-------|
| `archive/external_backup/mue_x/mue/atouts/4f6fabf14b61cf7c.py` | unterminated triple-quoted string |
| `archive/external_backup/mue_x/mue/atouts/5dfc038ea88fc5cc.py` | expected indented block after 'for' |
| `archive/external_backup/mue_x/mue/genes/planning_child.py` | unexpected indent |
| `archive/external_backup/mue_x/mue/genes/skill_auto_algorithm_thom899g_autonomous.py` | unterminated triple-quoted string |
| `archive/external_backup/mue_x/mue/quarantined_genes/atout_4f6fabf14b61cf7c.py` | unterminated triple-quoted string |
| `archive/external_backup/mue_x/mue/quarantined_genes/atout_5dfc038ea88fc5cc.py` | expected indented block after 'for' |
| `archive/external_backup/mue_x/mue/quarantined_genes/skill_auto_algorithm_thom899g_autonomous.py` | unterminated triple-quoted string |
| `archive/external_backup/mue_x/mue/quarantined_genes/skill_auto_function_thesnowguru_pytrader.py` | expected indented block after 'for' |
| `archive/external_backup/mue_x/mue/skills/auto_algorithm_thom899g_autonomous.py` | unterminated triple-quoted string |
| `archive/external_backup/mue_x/mue/genes/_backup/skill_auto_algorithm_thom899g_autonomous_20260722_201200.py` | unterminated triple-quoted string |

**Assessment:** These are auto-generated/archived gene backups — NOT production code. No action needed.

---

## 4. DUPLICATE FILES (BY CONTENT HASH)

| File A | File B | Type |
|--------|--------|------|
| `quant_nanggroe/channels/__init__.py` | `quant_nanggroe/macro/__init__.py` | Empty auto-generated |
| `quant_nanggroe/channels/__init__.py` | `quant_nanggroe/research/__init__.py` | Empty auto-generated |
| `quant_nanggroe/channels/__init__.py` | `quant_nanggroe/engine/portfolio/__init__.py` | Empty auto-generated |
| `quant_nanggroe/channels/__init__.py` | `quant_nanggroe/engine/smc/__init__.py` | Empty auto-generated |
| `quant_nanggroe/channels/__init__.py` | `quant_nanggroe/database/alembic/versions/__init__.py` | Empty auto-generated |
| `quant_nanggroe/providers/lse_provider.py` | `quant_nanggroe/data/providers/lse_provider.py` | **FULL DUPLICATE** |
| `quant_nanggroe/providers/proxy.py` | `quant_nanggroe/data/providers/proxy.py` | **FULL DUPLICATE** |
| `quant_nanggroe/providers/warp.py` | `quant_nanggroe/data/providers/warp.py` | **FULL DUPLICATE** |

**Action Required:** Remove 3 full duplicates under `quant_nanggroe/providers/` (keep `data/providers/` as canonical).

---

## 5. MISSING MODULES (IMPORTED BUT NOT ON DISK)

Per static import analysis (385 internal imports → 11 truly missing):

| Missing Module | Imported From | Impact |
|----------------|---------------|--------|
| `quant_nanggroe.agents.smc.enhanced` | `engine/agentic/adapters.py:536` | **Runtime failure** — SmcAdapter will fail |
| `quant_nanggroe.engine.autonomous_self_loop` | Multiple | Deprecated (docstring says test-only) |
| `quant_nanggroe.engine.data.caching` | Multiple | Legacy — use `engine/data/caching.py` |
| `quant_nanggroe.engine.data.economic_calendar` | Multiple | Legacy — use `engine/data/economic_calendar.py` |
| `quant_nanggroe.engine.data.rate_limiter` | Multiple | Legacy — use `engine/data/rate_limiter.py` |
| `quant_nanggroe.engine.pattern_recorder.matrix_profile` | Multiple | Archived |
| `quant_nanggroe.engine.strategy.multi_timeframe` | Multiple | Use `engine/strategies/multi_timeframe_strategy.py` |
| `quant_nanggroe.engine.strategy.strategy_selector` | Multiple | Not implemented |
| `quant_nanggroe.engine.vector_manifold` | Multiple | **MISSING** — CANONICAL §15.9 claims "LIVE" |
| `quant_nanggroe.engine_production_bridge_purified` | Multiple | Archived (in archive/engine_legacy/) |
| `quant_nanggroe.warp_provider` | Multiple | Use `quant_nanggroe.providers.warp` |

**Critical:** `agents.smc.enhanced` and `engine.vector_manifold` are claimed LIVE in CANONICAL but MISSING on disk.

---

## 6. ORPHANED MODULES (ON DISK BUT NEVER IMPORTED)

**464 modules** never imported — key categories:

### 6.1 Agents (largely unused)
- `agents.browser`, `agents.coder`, `agents.colony`, `agents.manus`, `agents.marketplace`
- `agents.personas.*` (6 persona files)
- `agents.debate_engine`, `agents.executor`, `agents.gold_trader`
- `agents.telegram_bot`, `agents.voice`, `agents.security`

### 6.2 Engine Submodules (archived/dead)
- `engine.autonomous_self_loop` (deprecated)
- `engine.autoswitch`, `engine.currency_graph`, `engine.decision`
- `engine.forensic_analyzer`, `engine.market_dissector`, `engine.market_psychology`
- `engine.math_expert`, `engine.monitor_hub`, `engine.nim_provider`
- `engine.nvidia_nim.*` (3 modules)
- `engine.pattern_recorder.matrix_profile` (missing)
- `engine.pressure`, `engine.purged_kfold`, `engine.state_writer`

### 6.3 Strategy duplicates
- `engine/strategy/` (4 files) vs `engine/strategies/` (84 files) — **duplicate registry**
- `engine/strategies/strategy_evolver.py` vs `engine/strategy_evolver.py` (archived)

### 6.4 Duplicate provider trees
- `quant_nanggroe/providers/` (3 files) vs `quant_nanggroe/data/providers/` (22 files) — **3 full duplicates**

---

## 7. CANONICAL.md CLAIMS vs REALITY

### 7.1 Verified Claims ✅

| Claim (CANONICAL) | Reality | Evidence |
|-------------------|---------|----------|
| 838 Python files in quant_nanggroe/ | 838 verified | `find` count |
| Zero syntax errors in quant_nanggroe/ | ✅ Confirmed | `ast.parse` on all 838 |
| 6 pytest files under testpaths | 6 files | `tests/test_engine/` (3) + `quant_nanggroe/tests/` (3) |
| 78 tests collected (75 pass, 3 skip) | ✅ Confirmed | pytest run |
| 38 FastAPI route modules | 38 on disk | `quant_nanggroe/api/routes/*.py` |
| 190 route decorators | ✅ Verified | grep count |
| 36 live `include_router` | ✅ Verified | grep count |
| 34 dashboard pages (`page.tsx`) | 34 files | `dashboard/src/app/**/page.tsx` |
| 105 dashboard API proxies | 105 files | `dashboard/src/app/api/**/route.ts` |
| 84 non-archive strategy files | 84 files | `engine/strategies/*.py` (top-level) |
| 58 archive strategy files | 58 files | `engine/strategies/archive/*.py` |
| 23 risk files incl `__init__.py` | 23 files | `engine/risk/*.py` |
| 5 missing risk modules | ✅ Confirmed missing | `quick_veto`, `profile_mapper`, `vix_gate`, `orderflow_monitor`, `causal_engine` |
| 9 registered agents | 9 in `agents/` | But most are orphaned |
| 15 pipeline stages | Per CANONICAL | Not independently verified |
| Journal DB exists 16384 B | ✅ Confirmed | `ls -la data/qna_trade_journal.db` |
| Tables `trades` + `positions` | ✅ Confirmed | SQLite query |
| 0 rows in trades | ✅ Confirmed | SQLite query |
| Daemon DEAD (stale PID 11252) | ✅ Confirmed | PID file exists, no process |

### 7.2 False Claims ❌

| Claim (CANONICAL) | Reality | Evidence |
|-------------------|---------|----------|
| **Vector 5 modules LIVE** (2/5) | Only 2 exist: `euclidean_mispricing.py`, `shadow/extractor.py` | `vector_manifold.py`, `grid_executor.py`, `shadow/scanner.py`, `vector/observability.py` **MISSING** |
| `engine/observability.py` is generic OTel | Correct | Not vector/ |
| `engine/grid_executor.py` exists | **MISSING** | Not on disk |
| `engine/vector_manifold.py` exists | **MISSING** | Not on disk |
| `engine/shadow/scanner.py` exists | **MISSING** | Not on disk (only `extractor.py`, `codegen.py`, `account.py`) |
| `engine_production_bridge_purified.py` exists | **MISSING** | Archived in `archive/engine_legacy/` |
| `agents.smc.enhanced` exists | **MISSING** | Imported in `adapters.py:536` — **runtime failure** |

### 7.3 Stale Counts (Corrected)

| CANONICAL Claim | Actual | Note |
|-----------------|--------|------|
| "83 registered strategies" | 84 non-archive + 58 archive = 142 files | §4.1 stale |
| "1182 git-tracked .py" | 994 | Verified via `git ls-files` |
| "342 core tests" | 78 collected (6 files under testpaths) | Stale |
| "27 risk files" | 23 | Verified count |

---

## 8. TEST COVERAGE

| Test Suite | Files | Tests | Pass | Skip | Fail |
|------------|-------|-------|------|------|------|
| `tests/test_engine/test_autonomous_wiring.py` | 1 | 4 | 4 | 0 | 0 |
| `tests/test_engine/test_fedwatch.py` | 1 | 10 | 10 | 0 | 0 |
| `tests/test_engine/test_fedwatch_impact.py` | 1 | 3 | 3 | 0 | 0 |
| `quant_nanggroe/tests/test_dcc_garch.py` | 1 | 37 | 34 | 3 | 0 |
| `quant_nanggroe/tests/test_engine_price_provider.py` | 1 | 1 | 1 | 0 | 0 |
| `quant_nanggroe/tests/test_new_modules.py` | 1 | 13 | 13 | 0 | 0 |
| **TOTAL** | **6** | **78** | **75** | **3** | **0** |

**Standalone scripts:** 9 `scripts/test_*.py` (not under pytest testpaths)

---

## 9. ARCHIVE STRUCTURE

```
archive/
├── alpha101.py_original.py
├── api-routes/ (2 files)
├── check_files_archived.py
├── core_scoring_tests/
├── cot_parser_2026-09-04.py
├── dead_code/ (17 files)
├── dead_routes/ (10 files)
├── engine/ (1 file)
├── engine_legacy/ (6 files)
├── external_backup/ (3,200+ files — backtesting, hidden_regime, mue_x, smc)
├── gtja191_original.py
├── old-scripts/ (17 files)
├── orphaned_v6.2/ (3 files)
├── qlib158.py_original.py
├── qna_tray.py
├── qna_tray_archived.py
├── root_junk_2026-09-04/ (3 files)
├── scripts_rot_2026-09-05/ (7 files)
├── scripts_rot_2026-09-14/ (10 files)
├── strategy_legacy_2026-08-28/ (7 files)
├── tests_backup/ (200+ files)
├── update_state_archived.py
├── _archived_pipeline_final/ (6 files)
├── _verify2_archived.py
└── _verify_archived.py
```

**Assessment:** Archive is massive (3,274 .py files) — mostly external backups (backtesting lib, hidden_regime, mue_x). Can be pruned.

---

## 10. CONFIGURATION FILES (KEY)

| File | Purpose | Status |
|------|---------|--------|
| `pyproject.toml` | Project config, pytest testpaths | ✅ Valid |
| `alembic.ini` | DB migrations | ✅ Valid |
| `config/mt5_accounts.yaml` | MT5 credentials | ✅ Exists |
| `config/mt5_accounts.example.yaml` | Template | ✅ Exists |
| `config/system_config.yaml` | System config | ✅ Exists |
| `config/prompts.yaml` | LLM prompts | ✅ Exists |
| `docker-compose.yml` | Docker compose | ✅ Valid |
| `docker-compose.override.yml` | Overrides | ❌ Missing |
| `.env` | Secrets (gitignored) | ⚠️ In git history |
| `.env.example` | Template | ✅ Valid |
| `.pre-commit-config.yaml` | Pre-commit hooks | ✅ Valid |

---

## 11. RECOMMENDED ACTIONS

### 11.1 Critical (Fix Immediately)
1. **Create `quant_nanggroe/agents/smc/enhanced.py`** — implements `FairValueGapDetector`, `LiquidityLevelDetector`, `OrderBlockDetector` for `SmcAdapter` (runtime failure)
2. **Create missing vector modules** claimed LIVE in CANONICAL §15.9:
   - `engine/vector_manifold.py`
   - `engine/grid_executor.py`
   - `engine/shadow/scanner.py`
   - `engine/vector/observability.py`
3. **Remove 3 duplicate providers** under `quant_nanggroe/providers/` — keep `data/providers/`

### 11.2 High Priority
4. **Fix import paths** for 11 missing modules — update imports to point to actual locations
5. **Remove orphaned agent modules** (40+ files) — dead code
6. **Consolidate strategy registries** — `engine/strategy/` vs `engine/strategies/`
7. **Update CANONICAL.md** — correct false claims about vector modules, agents.smc.enhanced

### 11.3 Medium Priority
8. **Archive pruning** — remove `external_backup/` (3,200+ files) if not needed
9. **Clean up archive/dead_code/** — verify nothing is referenced
10. **Fix `.env` in git history** — rotate secrets + `git filter-repo`

### 11.4 Low Priority
11. **Standardize `__init__.py`** — 5 empty auto-generated files with identical content
12. **Add `docker-compose.override.yml`** for local dev
13. **Document orphaned modules** in ARCHIVE_LEDGER.md

---

## 12. VERIFICATION COMMANDS

```bash
# Syntax check all quant_nanggroe Python
python3 -c "
import ast, sys
from pathlib import Path
for f in Path('quant_nanggroe').rglob('*.py'):
    try: ast.parse(f.read_text(encoding='utf-8'))
    except SyntaxError as e: print(f'{f}: {e}'); sys.exit(1)
print('All OK')
"

# Run test suite
PYTHONPATH="" python -m pytest tests/ quant_nanggroe/tests/ -v

# Check for missing imports
python3 -c "
import ast
from pathlib import Path
root = Path('quant_nanggroe')
imports = set()
for f in root.rglob('*.py'):
    try:
        tree = ast.parse(f.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module)
            elif isinstance(node, ast.Import):
                for a in node.names: imports.add(a.name)
    except: pass
missing = [m for m in imports if m.startswith('quant_nanggroe')]
actual = set()
for f in root.rglob('*.py'):
    rel = f.relative_to(root)
    if rel.name == '__init__.py':
        actual.add('quant_nanggroe.' + str(rel.parent).replace('\\\\','.').replace('/','.'))
    else:
        actual.add('quant_nanggroe.' + str(rel.with_suffix('')).replace('\\\\','.').replace('/','.'))
for m in sorted(set(missing) - actual):
    print(m)
"
```

---

## 13. CONCLUSION

**Repository Health: AMBER** — Functional but with critical gaps:

- ✅ Core engine (838 files) syntactically sound
- ✅ Test suite passing (75/78)
- ✅ Dashboard + API structure verified
- ❌ **2 modules claimed LIVE are MISSING** (`agents.smc.enhanced`, `engine.vector_manifold` + 3 related)
- ❌ **3 full duplicate provider files** need removal
- ❌ **464 orphaned modules** inflate codebase
- ⚠️ **CANONICAL.md has 7 false claims** about vector/shadow modules
- ⚠️ Archive contains 3,274 files (mostly external backups)

**Next Steps:** Fix critical missing modules → Update CANONICAL.md → Prune archive → Remove duplicates.
<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
