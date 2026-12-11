> **ARCHIVED FULL_FILE_INDEX.md — do not act on this file at the repo root.**
>
> Hand-built file index. Superseded by docs/REPO_CLEANUP_2026-10-02.md.
>
> Moved by the 2026-10-02 repo classification. It was reachable from
> nothing: no doc linked to it, no code named it, no script read it.
> Content is preserved verbatim below. Original path: `FULL_FILE_INDEX.md`.

---

# FULL_FILE_INDEX.md — Quant-Nanggroe-AI-worktree
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.

**Generated:** 2026-09-25 | **Scope:** Complete index of every source/config file with syntax/extension, wiring verification, gap/orphan/anomaly detection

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
| **Python files (tests/)** | 6 | ✅ All syntax OK |
| **Python files (archive/)** | 3,274 | ⚠️ 10 syntax errors (auto-generated gene backups) |
| **Config files (.yaml/.yml/.toml/.json/.ini)** | 500+ | ✅ Scanned |
| **Git-tracked .py files** | 994 | ✅ Per CANONICAL |
| **pytest files under testpaths** | 6 | ✅ 75 pass / 3 skip (78 collected) |
| **Dashboard .tsx pages** | 34 | ✅ Verified |
| **Dashboard API proxies** | 105 | ✅ Verified |

---

## 2. FILE INVENTORY BY EXTENSION

| Extension | Count | Primary Location |
|-----------|-------|------------------|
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
| .cfg | 2 | alembic.ini, .pre-commit-config.yaml |

---

## 3. CORE PRODUCTION CODEBASE (quant_nanggroe/)

### 3.1 Directory Structure (838 Python files, all syntax-verified)

```
quant_nanggroe/
├── __init__.py
├── agents/                    # 9 agent modules (mostly orphaned)
│   ├── __init__.py
│   ├── browser.py
│   ├── coder.py
│   ├── colony.py
│   ├── debate_engine.py
│   ├── executor.py
│   ├── gold_trader.py
│   ├── manuscripts.py
│   ├── marketplace.py
│   ├── personas/              # 6 persona files (orphaned)
│   ├── security.py
│   ├── smc/
│   │   ├── __init__.py
│   │   └── adapter.py         # imports missing agents.smc.enhanced
│   ├── telegram_bot.py
│   └── voice.py
├── api/                       # 38 FastAPI route modules
│   ├── __init__.py
│   ├── main.py
│   └── routes/
│       ├── __init__.py
│       ├── agents.py
│       ├── analytics.py
│       ├── auth.py
│       ├── backtest.py
│       ├── config.py
│       ├── dashboard.py
│       ├── data.py
│       ├── execution.py
│       ├── fedwatch.py
│       ├── health.py
│       ├── hedge_fund.py
│       ├── journal.py
│       ├── macro.py
│       ├── market_data.py
│       ├── ml.py
│       ├── monitoring.py
│       ├── mt5.py
│       ├── orchestrator.py
│       ├── pipeline.py
│       ├── portfolio.py
│       ├── providers.py
│       ├── research.py
│       ├── risk.py
│       ├── signal.py
│       ├── smc.py
│       ├── strategies.py
│       ├── system.py
│       ├── trading.py
│       ├── vector.py
│       └── ... (38 total)
├── backtest/                  # Backtesting engine
├── bridge/                    # Bridge components
├── channels/                  # Channel modules
├── config/                    # Configuration modules
├── connectors/                # External connectors
├── core/                      # Core utilities
├── daemons/                   # Daemon processes
├── data/                      # Data pipeline (22 provider files)
│   └── providers/             # Canonical provider tree
├── database/                  # Database layer + alembic
├── db/                        # Additional DB modules
├── engine/                    # Core trading engine
│   ├── __init__.py
│   ├── agentic/
│   │   └── adapters.py        # Line 536: imports missing agents.smc.enhanced
│   ├── data/
│   ├── risk/                  # 23 risk files (5 claimed missing in CANONICAL)
│   ├── strategies/            # 84 strategy files + 58 archive
│   │   └── archive/           # 58 archived strategies
│   ├── smc/                   # SMC modules
│   └── vector/                # Vector arbitrage (INCOMPLETE - 2/5 modules exist)
├── engine_bridge.py
├── engine_production_bridge.py
├── exceptions.py
├── execution.py
├── hedge_fund/                # Hedge fund modules
├── live_engine.py             # Main live engine
├── llm/                       # LLM integrations
├── macro/                     # Macro analysis
├── mcp/                       # MCP servers
├── memory/                    # Memory systems
├── notifier.py
├── paper_state/               # Paper trading state
├── providers/                 # **DUPLICATE** (3 files) - DELETE
│   ├── lse_provider.py        # DUP of data/providers/lse_provider.py
│   ├── proxy.py               # DUP of data/providers/proxy.py
│   └── warp.py                # DUP of data/providers/warp.py
├── qna_config.py
├── research/                  # Research modules
├── security/                  # Security modules
├── services.py
├── skill_autogen.py
├── skills/                    # Skill modules
├── strategies/                # Strategy registry (legacy dup)
├── tests/                     # 3 test files
├── types/                     # Type definitions
└── utils/                     # Utilities
```

---

## 4. ROOT LEVEL FILES

| File | Type | Status | Notes |
|------|------|--------|-------|
| qna.py | .py | ✅ Syntax OK | Main entry point (51KB) |
| qna_journal_analysis.py | .py | ✅ Syntax OK | Journal analysis |
| qna_tray.py | .py | ✅ Syntax OK | System tray |
| check_imports.py | .py | ✅ Syntax OK | Import verification |
| pyproject.toml | .toml | ✅ Valid | Project config, pytest testpaths |
| alembic.ini | .ini | ✅ Valid | DB migrations |
| docker-compose.yml | .yml | ✅ Valid | Docker compose |
| docker-compose.override.yml | .yml | ❌ MISSING | Local dev overrides |
| .env | .txt | ⚠️ In git history | Secrets - rotate |
| .env.example | .txt | ✅ Valid | Template |
| .env.template | .txt | ✅ Valid | Template |
| .pre-commit-config.yaml | .yaml | ✅ Valid | Pre-commit hooks |
| .gitignore | .txt | ✅ Valid | |
| .dockerignore | .txt | ✅ Valid | |
| README.md | .md | ✅ Valid | |
| CHANGELOG.md | .md | ✅ Valid | |
| LICENSE | .txt | ✅ Valid | |
| CONTRIBUTING.md | .md | ✅ Valid | |
| QUICKSTART.md | .md | ✅ Valid | |
| DEPLOY.md | .md | ✅ Valid | |
| TROUBLESHOOTING.md | .md | ✅ Valid | |
| MIGRATION.md | .md | ✅ Valid | |
| CONFIG.md | .md | ✅ Valid | |
| AGENTS.md | .md | ✅ Valid | |
| ADR.md | .md | ✅ Valid | |
| COPILOT.md | .md | ✅ Valid | |
| CURSOR.md | .md | ✅ Valid | |
| GEMINI.md | .md | ✅ Valid | |
| CLAUDE.md | .md | ✅ Valid | |
| SOUL.md | .md | ✅ Valid | |
| CANONICAL.md | .md | ⚠️ Stale | 7 false claims, needs update |
| STATE.md | .md | ✅ Current | |
| STATUS_INDEX.md | .md | ✅ Current | |
| QNA_AGENT_STATE.md | .md | ✅ Current | |
| QNA_READINESS_GRADE.md | .md | ✅ Current | |
| AUDIT_REPORT.md | .md | ✅ Current | |
| HEDGE_FUND_READINESS_REPORT.md | .md | ✅ Current | |
| RESEARCH_REPORT.md | .md | ✅ Current | |
| FILE_INVENTORY_REPORT.md | .md | ✅ Current | |
| FILE_INVENTORY_REPORT_FINAL.md | .md | ✅ Current | |
| COMPETITIVE_RESEARCH_2026.md | .md | ✅ Current | |
| launch.bat | .bat | ✅ Valid | Windows launcher |
| launch.sh | .sh | ✅ Valid | Unix launcher |
| QNA Launcher.sh | .sh | ✅ Valid | Alt launcher |
| run_qna.sh | .sh | ✅ Valid | Run script |
| scan_secrets.sh | .sh | ✅ Valid | Secret scanner |
| uv.lock | .txt | ✅ Valid | UV lockfile (1.3MB) |
| all_py_files.txt | .txt | ✅ Index | Generated index |
| all_other_files.txt | .txt | ✅ Index | Generated index |

---

## 5. CONFIGURATION FILES

| File | Path | Purpose | Status |
|------|------|---------|--------|
| system_config.yaml | config/system_config.yaml | System config | ✅ Exists |
| mt5_accounts.yaml | config/mt5_accounts.yaml | MT5 credentials | ✅ Exists |
| mt5_accounts.example.yaml | config/mt5_accounts.example.yaml | Template | ✅ Exists |
| mt5_accounts.yaml.example | config/mt5_accounts.yaml.example | Template | ✅ Exists |
| prompts.yaml | config/prompts.yaml | LLM prompts | ✅ Exists |
| risk_config.json | config/risk_config.json | Risk config | ✅ Exists |
| risk_config.json.sample | config/risk_config.json.sample | Sample | ✅ Exists |
| .coderabbit.yaml | .coderabbit.yaml | CodeRabbit config | ✅ Exists |
| .github/dependabot.yml | .github/dependabot.yml | Dependabot | ✅ Exists |
| .github/renovate.json | .github/renovate.json | Renovate | ✅ Exists |
| .github/semantic.yml | .github/semantic.yml | Semantic release | ✅ Exists |
| .github/settings.yml | .github/settings.yml | Repo settings | ✅ Exists |
| .github/lock.yml | .github/lock.yml | Lock bot | ✅ Exists |
| .github/no-response.yml | .github/no-response.yml | No response bot | ✅ Exists |
| .github/autofix.yaml | .github/autofix.yaml | Auto-fix | ✅ Exists |
| .github/FUNDING.yml | .github/FUNDING.yml | Funding | ✅ Exists |
| .github/repo-metadata.json | .github/repo-metadata.json | Metadata | ✅ Exists |
| .github/workflows/*.yml | .github/workflows/ | CI/CD (10 files) | ✅ Valid |
| .circleci/config.yml | .circleci/config.yml | CircleCI | ✅ Valid |
| .gitlab-ci.yml | .gitlab-ci.yml | GitLab CI | ✅ Valid |

---

## 6. DASHBOARD (Next.js/TypeScript)

| Category | Count | Location |
|----------|-------|----------|
| Pages (.tsx) | 34 | dashboard/src/app/**/page.tsx |
| API Proxies (.ts) | 105 | dashboard/src/app/api/**/route.ts |
| Components (.tsx) | 100+ | dashboard/src/components/ |
| Lib/Utils (.ts) | 130 | dashboard/src/lib/ |

---

## 7. TESTS

| Test File | Tests | Pass | Skip | Fail |
|-----------|-------|------|------|------|
| tests/test_engine/test_autonomous_wiring.py | 4 | 4 | 0 | 0 |
| tests/test_engine/test_fedwatch.py | 10 | 10 | 0 | 0 |
| tests/test_engine/test_fedwatch_impact.py | 3 | 3 | 0 | 0 |
| quant_nanggroe/tests/test_dcc_garch.py | 37 | 34 | 3 | 0 |
| quant_nanggroe/tests/test_engine_price_provider.py | 1 | 1 | 0 | 0 |
| quant_nanggroe/tests/test_new_modules.py | 13 | 13 | 0 | 0 |
| **TOTAL** | **78** | **75** | **3** | **0** |

Standalone scripts: 9 `scripts/test_*.py` (not under pytest testpaths)

---

## 8. ARCHIVE (3,274 Python files - QUARANTINED)

| Subdirectory | Files | Status |
|--------------|-------|--------|
| external_backup/backtesting/ | ~100 | External library backup |
| external_backup/hidden_regime/ | ~2,000 | External library backup |
| external_backup/mue_x/mue/ | ~1,000 | Gene backups (10 syntax errors) |
| external_backup/smc/ | ~50 | SMC backup |
| dead_code/ | 17 | Dead code |
| dead_routes/ | 10 | Dead API routes |
| engine_legacy/ | 6 | Legacy engine |
| tests_backup/ | 200+ | Old tests |
| strategy_legacy_2026-08-28/ | 7 | Legacy strategies |
| scripts_rot_*/ | 17 | Old scripts |
| root_junk_2026-09-04/ | 3 | Root cleanup |
| orphaned_v6.2/ | 3 | Orphaned |
| _archived_pipeline_final/ | 6 | Pipeline archive |
| Various individual files | ~20 | Misc |

**Assessment:** Archive is massive (3,274 .py files) — mostly external backups. Can be pruned.

---

## 9. CRITICAL ANOMALIES & GAPS

### 9.1 MISSING MODULES (Runtime Failures)

| Missing Module | Imported From | Severity |
|----------------|---------------|----------|
| `quant_nanggroe.agents.smc.enhanced` | `engine/agentic/adapters.py:536` | **CRITICAL** - SmcAdapter fails at runtime |
| `quant_nanggroe.engine.vector_manifold` | Multiple (CANONICAL §15.9 claims LIVE) | **CRITICAL** - 4 vector modules missing |
| `quant_nanggroe.engine.grid_executor` | Multiple | **CRITICAL** - Missing |
| `quant_nanggroe.engine.shadow.scanner` | Multiple | **CRITICAL** - Missing |
| `quant_nanggroe.engine.vector.observability` | Multiple | **CRITICAL** - Missing |

### 9.2 DUPLICATE FILES (Remove Immediately)

| File A | File B | Action |
|--------|--------|--------|
| `quant_nanggroe/providers/lse_provider.py` | `quant_nanggroe/data/providers/lse_provider.py` | **DELETE providers/** |
| `quant_nanggroe/providers/proxy.py` | `quant_nanggroe/data/providers/proxy.py` | **DELETE providers/** |
| `quant_nanggroe/providers/warp.py` | `quant_nanggroe/data/providers/warp.py` | **DELETE providers/** |

### 9.3 ORPHANED MODULES (464 never imported)

Key categories:
- **Agents:** browser, coder, colony, debate_engine, executor, gold_trader, manuscripts, marketplace, 6 personas, security, telegram_bot, voice (40+ files)
- **Engine:** autonomous_self_loop (deprecated), autoswitch, currency_graph, decision, forensic_analyzer, market_dissector, market_psychology, math_expert, monitor_hub, nim_provider, nvidia_nim (3), pattern_recorder, pressure, purged_kfold, state_writer
- **Strategy duplicates:** engine/strategy/ (4) vs engine/strategies/ (84)
- **Provider duplicates:** quant_nanggroe/providers/ (3) vs quant_nanggroe/data/providers/ (22)

### 9.4 CANONICAL.md FALSE CLAIMS (7)

| Claim | Reality |
|-------|---------|
| Vector 5 modules LIVE | Only 2 exist: euclidean_mispricing.py, shadow/extractor.py |
| engine/grid_executor.py exists | **MISSING** |
| engine/vector_manifold.py exists | **MISSING** |
| engine/shadow/scanner.py exists | **MISSING** (only extractor.py, codegen.py, account.py) |
| engine_production_bridge_purified.py exists | **MISSING** (archived) |
| agents.smc.enhanced exists | **MISSING** (runtime failure) |
| "83 registered strategies" | 142 files (84 + 58 archive) |

---

## 10. WIRING VERIFICATION

### 10.1 API Routes → Main App
- ✅ 38 route modules in `quant_nanggroe/api/routes/`
- ✅ 190 route decorators verified
- ✅ 36 live `include_router` calls in main.py

### 10.2 Database
- ✅ `data/qna_trade_journal.db` exists (16,384 B)
- ✅ Tables: `trades`, `positions` confirmed
- ✅ 0 rows in trades (fresh DB)

### 10.3 Daemon
- ❌ Daemon DEAD (stale PID 11252 in PID file, no process)

### 10.4 Imports
- ✅ 385 internal imports analyzed
- ❌ 11 truly missing modules (see §9.1)

---

## 11. RECOMMENDED ACTIONS (Priority Order)

### P0 - CRITICAL (Fix Immediately)
1. **Create `quant_nanggroe/agents/smc/enhanced.py`** — implements `FairValueGapDetector`, `LiquidityLevelDetector`, `OrderBlockDetector` for `SmcAdapter`
2. **Create missing vector modules** per CANONICAL §15.9:
   - `engine/vector_manifold.py`
   - `engine/grid_executor.py`
   - `engine/shadow/scanner.py`
   - `engine/vector/observability.py`
3. **Remove 3 duplicate providers** under `quant_nanggroe/providers/` — keep `data/providers/` as canonical

### P1 - HIGH
4. Fix import paths for 11 missing modules
5. Remove orphaned agent modules (40+ files)
6. Consolidate strategy registries: `engine/strategy/` vs `engine/strategies/`
7. Update CANONICAL.md — correct false claims

### P2 - MEDIUM
8. Archive pruning — remove `external_backup/` (3,200+ files)
9. Clean up `archive/dead_code/` — verify nothing referenced
10. Fix `.env` in git history — rotate secrets + `git filter-repo`

### P3 - LOW
11. Standardize `__init__.py` — 5 empty auto-generated files with identical content
12. Add `docker-compose.override.yml` for local dev
13. Document orphaned modules in `ARCHIVE_LEDGER.md`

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
        actual.add('quant_nanggroe.' + str(rel.parent).replace('\\','.').replace('/','.'))
    else:
        actual.add('quant_nanggroe.' + str(rel.with_suffix('')).replace('\\','.').replace('/','.'))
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
