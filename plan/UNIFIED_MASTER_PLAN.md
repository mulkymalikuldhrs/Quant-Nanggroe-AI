> **⚠️ TIER 5 — read hearsay: a claim, not a measurement. Verify with `python scripts/verify_truth.py --check`; policy lives in `CANONICAL.md`.**
> This file is the single active plan of record: it schedules work and absorbs all other plans. It measures nothing.

# QNA Unified Master Plan — Reconstruction & Validation Roadmap

> Single source of truth. Consolidates ALL prior plans, audit findings, external repo extraction, and repo tidy-up into one unified execution roadmap. Created 2026-11-17.

## 0. Historical baseline (superseded; do not treat as current verified state)

### Gates (all green)
- quality_gate: PASS (1214 files, 0 failures)
- phantom_gate: PASS (0 new phantom imports)
- verify_truth: PASS (TRUTH.md up to date)
- targeted pytest: 523+ pass
- vault sync: clean

### What's done (verified code changes)
1. Phantom imports fixed (config_source → risk_config)
2. Dead DXY composite removed (get_dxy retained, regime classes deleted)
3. Kill-switch gap fixed (LEVEL_2/LEVEL_3 cancels resting orders)
4. Backtest SMA silent fallback → fail-loud
5. Walk-forward per-fold fit() added (rolling + CPCV)
6. Evidence freshness check (MAX_EVIDENCE_AGE_DAYS=90)
7. Scheduler cross-process file lock
8. Fail-closed fixes: live_mode_guard cache, liquidity guard, manager.py pnl-sync, MT5_PATH env, None conflation, broker_pack CWD
9. Journal record_open added to orders.py + multipair.py
10. Signal contract: real refit per fold + evidence hash in permission map

### What's done (docs/plans)
- AGENTS.md, PLAN_TODO.md (H1-H14), GAPS.md (G-90-G-97), CHANGELOG.md, ARCHITECTURE.md, README.md
- plan/SINGLE_MASTER_PLAN.md (23 sections), MASTER_PLAN.md, EXECUTION_PLAN.md
- plan/NATIVE_GUI_PLAN.md, MULTI_BROKER_MULTI_ACCOUNT_PLAN.md, EXNESS_BROKER_INTEGRATION_PLAN.md
- plan/QNA_AUTONOMOUS_HEDGE_FUND_ROADMAP.md
- plan/reports/: 7 audit reports + 4 extraction reports
- 71 superseded .md archived to docs/archive/
- External repo extraction: 22 repos, 4 reports, top 10 patterns identified

## 1. Remaining Work (consolidated from all plans)

> **HISTORICAL — superseded by §37/§38 and the Q0–Q9 ledger.** Wave counts and durations below are pre-inventory estimates. Execute `plan/qna_plan.json`, not this section.

### Wave A — Autonomous (no human gate, ~8-10 days)

| # | Task | Source Plan | Est. | Depends On | Verify |
|---|---|---|---|---|---|
| A1 | Execution bypass: route remaining raw order_send (scripts/, main.py, cot_position_guard.py) through ExecutionManager | PLAN_TODO H, ORCHESTRATION | 1-2d | — | grep order_send → only ExecutionManager |
| A2 | Scheduler single-process guard (in-process lock, deployment topology verify) | GAPS G-93, PLAN_TODO | 0.5d | — | daemon+API no duplicate |
| A3 | Signal contract: verify real refit per fold on real strategies | GAPS, PLAN_TODO | 1d | — | fit() called per fold, evidence hash present |
| A4 | Create docs/adr/ + move decisions from root ADR.md | AGENTS, PLAN_TODO | 0.5d | — | docs/adr/ exists with index |
| A5 | Fix 11 doc-vs-code contradictions | AGENTS, CANONICAL | 1d | — | grep stale anchors → 0 |
| A6 | Retire 15 superseded docs (71 already archived) | REPO_TIDY_UP | 0.5d | — | archive count = 86 |
| A7 | Read+update 216 tracked .md (Tier 5→4 reconciliation) | REPO_TIDY_UP | 2-3d | A4, A5 | all .md have correct tier |
| A8 | Repo tidy-up: audit scripts/, tests/, research/, results/, archive/, paper_state/, graphify-out/ for orphans | REPO_TIDY_UP | 1-2d | — | orphan count documented |
| A9 | Clean scratchpad/ (20+ temp files) | REPO_TIDY_UP | 0.5d | — | scratchpad/ empty except .gitkeep |
| A10 | Verify duplicate directories (quant_nanggroe/ vs engine/, stale root journal) | REPO_TIDY_UP | 0.5d | — | canonical paths documented |
| A11 | Clean stray root files (pytest outputs, temp files, accidental dirs -p, 0?, egg-info, caches) | REPO_TIDY_UP | 0.5d | — | root clean, only tracked files remain |

### Wave B — Human-gated (Mulky/CRO decision)

| # | Task | Blocker | Owner |
|---|---|---|---|
| B1 | Capital go/no-go | OOS evidence (PF 0.999/131 vs 1.30/200) | CRO |
| B2 | Risk limit changes | CRO ratification | CRO |
| B3 | Strategy admission | Sign-off per strategy (175 families → walk-forward → admit) | Head of Research |
| B4 | Kill-switch drill | Test environment | Ops Desk |
| B5 | Exness credentials | API secret | Mulky |
| B6 | Grabify API | Licensing decision | Mulky |
| B7 | Evidence freshness threshold | 90 days hardcoded; ratifikasi | CRO |

### Wave C — omp-owned (dashboard/src)

| # | Task | Owner | Status |
|---|---|---|---|
| C1 | Today screen + honesty sweep (42 routes, ~18/41 honesty-compliant) | omp | Pending |
| C2 | Native GUI shell (PyQt6, 6 phases) | omp | Planning only |
| C3 | Multi-broker UI toggle (auto-detect, simultaneous trading) | omp | Planning only |

### Wave D — Strategic (Phase A adoption from external repos)

| # | Pattern | Source | License | Target in QNA | Status |
|---|---|---|---|---|---|
| D1 | risk_models (cov, shrinkage, PSD fix) | PyPortfolioOpt | MIT | quant_nanggroe/engine/risk/ | Pending |
| D2 | expected_returns (mean/EMA/CAPM) | PyPortfolioOpt | MIT | quant_nanggroe/engine/ | Pending |
| D3 | objective_functions (variance, Sharpe, L2, tx cost) | PyPortfolioOpt | MIT | quant_nanggroe/engine/ | Pending |
| D4 | Result-with-info wrappers + aggregate_risk | GS Quant | Apache 2.0 | quant_nanggroe/engine/risk/ | Pending |
| D5 | PricingContext context-manager | GS Quant | Apache 2.0 | quant_nanggroe/engine/ | Pending |
| D6 | Camel-case coercion / HashableDict / DictBase | GS Quant | Apache 2.0 | quant_nanggroe/utils/ | Pending |
| D7 | Provider ABCs + Wrapper registry | qlib | MIT | quant_nanggroe/data/ | Pending |
| D8 | PIT financials (avoid look-ahead) | qlib | MIT | quant_nanggroe/engine/ | Pending |
| D9 | Model ABC contract (fit/predict) | qlib | MIT | quant_nanggroe/engine/ | Pending |
| D10 | LoopBase/LoopMeta step framework | RD-Agent | MIT | quant_nanggroe/engine/agentic/ | Pending |
| D11 | ExperimentFeedback decision object | RD-Agent | MIT | quant_nanggroe/engine/risk/ | Pending |
| D12 | Generator-based evolve/eval lockstep | RD-Agent | MIT | quant_nanggroe/hedge_fund/ | Pending |
| D13 | ExecutionHooks lifecycle observer | Financial-Orchestrator | MIT | quant_nanggroe/engine/ | Pending |
| D14 | ConfirmationService paper-mode auto-approve | Financial-Orchestrator | MIT | quant_nanggroe/engine/execution/ | Pending |
| D15 | Bounded logger + atomic JSON + safe read | TradeBobbyTerminal | MIT | quant_nanggroe/utils/ | Pending |
| D16 | Daemon one-shot/daemon pattern | TradeBobbyTerminal | MIT | qna.py | Pending |
| D17 | Tolerant JSON reader | TradeBobbyTerminal | MIT | quant_nanggroe/utils/ | Pending |

### Wave E — Clean-room (Phase B, copyleft repos)

| # | Pattern | Source | License | Target in QNA | Status |
|---|---|---|---|---|---|
| E1 | Env-driven risk params + min() clamps | astra-quant-agent | AGPLv3+Commons | quant_nanggroe/engine/risk/constants.py | Pending |
| E2 | Pure pre-send risk gates | astra-quant-agent | AGPLv3+Commons | quant_nanggroe/engine/execution/ | Pending |
| E3 | Decimal comparison helpers | astra-quant-agent | AGPLv3+Commons | quant_nanggroe/exchange/ | Pending |
| E4 | Candles fetch/normalize pure module | astra-quant-agent | AGPLv3+Commons | dashboard/src/lib/ | Pending |
| E5 | SSVI/SVI vol functions + derivatives | FinancePy | GPL-3.0 | quant_nanggroe/engine/ (clean-room) | Pending |
| E6 | Black-Scholes analytic greeks | FinancePy | GPL-3.0 | quant_nanggroe/engine/ (clean-room) | Pending |
| E7 | Implied vol (Newton + bisection) | FinancePy | GPL-3.0 | quant_nanggroe/engine/ (clean-room) | Pending |
| E8 | NormalizeLots/NormalizeVolume | EA31337-Libre | GPLv3 | quant_nanggroe/exchange/ (clean-room) | Pending |
| E9 | Pips→price SL/TP with stop-level clamp | EA31337-Libre | GPLv3 | quant_nanggroe/exchange/ (clean-room) | Pending |
| E10 | Suspended-strategy-on-margin-failure | EA31337-Libre | GPLv3 | quant_nanggroe/engine/risk/ (clean-room) | Pending |
| E11 | Key-pool rotation + SWR cache | OpenStock | AGPL-3.0 | quant_nanggroe/hedge_fund/tools/ (clean-room) | Pending |
| E12 | Multi-source sentiment normalization | OpenStock | AGPL-3.0 | quant_nanggroe/agents/ (clean-room) | Pending |
| E13 | EntityStore (tracked entities + wikilinks) | OpenAlice | AGPL-3.0 | Obsidian vault (clean-room) | Pending |
| E14 | Issue-as-markdown model | OpenAlice | AGPL-3.0 | PLAN_TODO (clean-room) | Pending |
| E15 | File-scanning scheduler (60s) | OpenAlice | AGPL-3.0 | quant_nanggroe/engine/ (clean-room) | Pending |

### Wave F — Reference only (Phase C, no license)

| # | Pattern | Source | License | Status |
|---|---|---|---|---|
| F1 | Adapter base + circuit breaker | openterm | MIT-claimed (no file) | Verify license first |
| F2 | Terminal command parser + aliases | openterm | MIT-claimed (no file) | Verify license first |
| F3 | Realtime WS hooks with reconnect | openterm | MIT-claimed (no file) | Verify license first |
| F4 | Draggable/resizable panel hook | turing-terminal | No license | Reimplement independently |
| F5 | Squeeze+volume breakout | tv-indicators | No license | Port to Python |
| F6 | Multi-TF EMA confluence | tv-indicators | No license | Port to Python |
| F7 | Discrete rating buckets | tv-indicators | No license | Port to Python |
|F8|Three-tier reading curriculum|Financial_freedom|No license|Content only|

### Wave R — Rust Rewrite (rust-anything, core wave — runs after Wave A)

|#|Task|Depends On|Verify|
|---|---|---|---|
|R0.1|Full repo inventory + per-module classification|—|INVENTORY manifest, counts per module|
|R0.2|Document external behavior per module (API, order path, risk gates, scheduler, journal)|R0.1|behavior contract list + expected output|
|R0.3|Record behavior baseline (rust-anything record) — first unit engine/risk|R0.2|replay suite green in Python pre-port|
|R0.4|Tidy-up + port/keep-as-is decision per directory|R0.1|every dir has explicit decision|
|R1|Port engine/risk (trading_permission, manager, constants, kill_switch, exit_manager)|R0.3, R0.4|replay PASS, deny-by-default preserved|
|R2|Port engine/execution + exchange/mt5_broker|R1|replay PASS, single order path|
|R3|Port engine/agentic (vote_chamber, committee) + journal_sync + scheduler|R1|replay PASS|
|R4|Port api/ (FastAPI → axum), contracts /health, /order, /api/system/doctor|R1|contract test Python-vs-Rust PASS|
|R5|Port strategies + backtest + walk_forward + utilities; full lift|R1|full replay PASS, app lifted|

Rules: satu unit per siklus (record → port → replay → review); fallback dilarang saat lift; gate O0–O6 tetap; Wave A selesai di Python dulu — jangan port kode yang belum dirouting; capital NO-GO tak berubah. Detail metode: https://github.com/erkamyaman/rust-anything

## 2. Dependencies Between Waves

> **HISTORICAL — superseded by §37/§38 and the Q0–Q9 ledger.** The authoritative dependency graph is `plan/qna_plan.json`; validate it with `python plan/plan_lint.py`.

```
Wave A (autonomous, no gate) ──┐
                                ├──→ Wave D (Phase A adoption, MIT/Apache)
Wave B (human gates) ──────────┤
                                ├──→ Wave E (Phase B clean-room, copyleft)
Wave C (omp dashboard) ────────┘
                                └──→ Wave F (Phase C reference, no license)
                                └──→ Wave R (Rust rewrite, after A)
```

- Wave A can start immediately (no dependencies).
- Wave D depends on Wave A (execution bypass must be done before adopting new patterns into execution path).
- Wave E depends on Wave A + Wave B (clean-room patterns touch risk/execution which are human-gated).
- Wave F depends on Wave A (reference patterns need clean codebase first).
- **Wave R depends on Wave A** (audit dulu, jangan port kode yang belum dirouting; record → port → replay per unit).
- Wave B and Wave C are independent of each other and of Wave A.

## 3. Execution Priority

> **HISTORICAL — superseded by §37/§38 and the Q0–Q9 ledger.** "TIDY UP FIRST" was explicitly reversed in §37; safety and evidence precede cleanup.

### Immediate (start now) — TIDY UP FIRST (user priority)
1. A9 (clean scratchpad/ — 25 temp files) — quick win, 0.5d
2. A10 (verify duplicate directories + delete accidental dirs -p, 0?) — quick win, 0.5d
3. A6 (retire 15 superseded docs) — hygiene, 0.5d
4. A8 (repo tidy-up: audit scripts/, tests/, research/, results/, archive/, paper_state/, graphify-out/ for orphans) — 1-2d
5. A4 (docs/adr/ creation) — docs structure, 0.5d
6. A5 (fix 11 doc-vs-code contradictions) — docs accuracy, 1d
7. A7 (read+update 216 tracked .md) — docs reconciliation, 2-3d
8. A1 (execution bypass) — safety, 1-2d
9. A2 (scheduler guard) — reliability, 0.5d
10. A3 (signal contract verify) — safety, 1d

### Short-term (after immediate)
6. A3 (signal contract verify)
7. A7 (read+update all .md)
8. A8 (repo tidy-up audit)
9. A9 (clean scratchpad)
10. A10 (verify duplicates)

### Medium-term (human-gated)
11. B1-B7 (capital, risk, strategy, kill-switch drill, Exness, Grabify, evidence threshold)

### Long-term (strategic)
12. D1-D17 (Phase A adoption)
13. E1-E15 (Phase B clean-room)
14. F1-F8 (Phase C reference)

## 4. Verification Criteria (per wave)

> **HISTORICAL — superseded by §37/§38 and the Q0–Q9 ledger.** Per-wave criteria now live in each task's `acceptance`/`negative_control` in `plan/qna_plan.json`.

### Wave A
- `grep order_send` → only in ExecutionManager
- `python scripts/quality_gate.py` → PASS
- `python scripts/phantom_gate.py` → PASS
- `python scripts/verify_truth.py --check` → PASS
- Targeted pytest → all pass
- `docs/adr/` exists with index
- 11 contradictions fixed (grep stale anchors → 0)
- 86 archived docs
- scratchpad/ clean

### Wave B
- Capital verdict document updated with evidence
- Kill-switch drill executed in test env
- Exness credentials configured
- Risk limits ratified by CRO
- Strategy admission sign-off documented

### Wave C
- Today screen live with honesty contract
- Native GUI shell running
- Multi-broker toggle working

### Wave D
- Each pattern has tests
- Each pattern has file:line evidence
- License attribution in code comments

### Wave E
- Clean-room reimplementation (no verbatim copy)
- License attribution in ADRs
- Tests for each pattern

### Wave F
- License verified or reimplemented
- No verbatim copy from unlicensed repos

### Wave R
- R0.1: inventory manifest exists with per-module file counts (`.git`, `.venv`, `.uv-cache`, `__pycache__` excluded)
- R0.3: `rust-anything` replay suite green in Python BEFORE any port lands
- Per unit (R1–R5): record → port → replay → review cycle complete; replay PASS with no fallback code
- R1: deny-by-default preserved (`evaluate_permission` denies without explicit reason code)
- R4: contract test Python-vs-Rust PASS on `/health`, `/order`, `/api/system/doctor`
- R5: full replay PASS, Python app lifted; `TRUTH.md` regenerated per generator after each lift
- Capital NO-GO unchanged throughout

## 5. All Source Plans Referenced

| Plan File | Location | Status |
|---|---|---|
| UNIFIED_MASTER_PLAN.md | plan/ | ✅ This file |
| SINGLE_MASTER_PLAN.md | plan/ | ✅ Consolidated (23 sections) |
| MASTER_PLAN.md | plan/ | ✅ AS-IS/TO-BE/wiring/conflict/migration |
| EXECUTION_PLAN.md | plan/ | ✅ Waves, concurrency, success criteria |
| ORCHESTRATION_QNA_AUTONOMOUS.md | plan/opencode/ | ✅ Divisions, waves, constraints |
| NATIVE_GUI_PLAN.md | plan/ | ✅ PyQt6, 6 phases |
| MULTI_BROKER_MULTI_ACCOUNT_PLAN.md | plan/ | ✅ Auto-detect, toggle, simultaneous trading |
| EXNESS_BROKER_INTEGRATION_PLAN.md | plan/ | ✅ RSA signing, host discovery, account #26000014437 |
| QNA_AUTONOMOUS_HEDGE_FUND_ROADMAP.md | plan/ | ✅ 27 divisions |
| RISET_QNA_INTEGRATION_PLAN.md | C:\Users\Hi\.opencode\plan\ | ✅ P0-P5 |
| QNA_PLAN_RECONSTRUCTION.md | C:\Users\Hi\.opencode\plan\ | ✅ 13-step planning protocol |
| EXTERNAL_REPO_EXTRACTION_PLAN.md | C:\Users\Hi\.opencode\plan\ | ✅ All waves complete |
| REPO_TIDY_UP_AND_STATUS_PLAN.md | C:\Users\Hi\.opencode\plan\ | ✅ All items documented |
| EXTERNAL_REPO_EXTRACTION_WAVE1.md | plan/reports/ | ✅ 5 repos |
| EXTERNAL_REPO_EXTRACTION_WAVE2.md | plan/reports/ | ✅ 8 repos |
| EXTERNAL_REPO_EXTRACTION_WAVE3.md | plan/reports/ | ✅ 6 repos |
| EXTRACTION_SUMMARY.md | plan/reports/ | ✅ Consolidated |
| MD_INVENTORY.md | plan/archive/plan-reports-2026-11/ | ⛔ retired 2026-11-24 (2415-row snapshot, stale) |
| GRAPHIFY_AUDIT.md | plan/reports/ | ✅ Graph audit |
| CONFLICT_REGISTER.md | plan/reports/ | ✅ Conflicts |
| ORPHAN_DECISIONS.md | plan/reports/ | ✅ Orphan decisions |
| SUBAGENT_BRIEFS.md | plan/archive/plan-reports-2026-11/ | ⛔ retired 2026-11-24 |
| CANONICAL_UPDATE_PLAN.md | plan/archive/plan-reports-2026-11/ | ⛔ retired 2026-11-24 (plan D4 executed) |
| STRATEGY_UI_RESEARCH.md | plan/reports/ | ✅ Strategy UI research |
| PLAN_TODO.md | repo root | ✅ H1-H14 |
| GAPS.md | docs/ | ✅ G-90-G-97 |
| AGENTS.md | repo root | ✅ Conventions + antislop pointer |
| ARCHITECTURE.md | repo root | ✅ 16 sections |
| README.md | repo root | ✅ Updated with architecture link |
| CHANGELOG.md | repo root | ✅ Updated |
| TRUTH.md | repo root | ✅ Auto-generated |
| CANONICAL.md | repo root | ✅ Policy |
| STATUS_INDEX.md | repo root | ✅ Defect/verdict index |

## 6. Key Metrics

> **HISTORICAL — superseded by §37/§38 and the Q0–Q9 ledger.** Counts below are snapshots; use `TRUTH.md` (generated) for measurements, never this list.

- 216 tracked .md files (ALL need Tier 5→4 reconciliation)
- 1310 tracked .py files
- 143 tracked .ts files
- 128 tracked .tsx files
- 84 registered strategies
- 8 scorers (100% wired)
- 7-stage pipeline
- 42 dashboard routes (~18/41 honesty-compliant)
- 10 design tokens
- 2 admitted strategies (momentum, momentum_breakout_strategy)
- Best OOS: PF 0.999/131 trades (gate: 1.30/200)
- 57 archived strategies
- 22 planned strategies
- 25 scratchpad temp files (need cleanup)
- 216 tracked .md (need audit: 5 Tier 1-3, 10 Tier 4, 201 Tier 5)
- 34 top-level directories (many are build artifacts/orphans)
- 30+ stray root files (pytest outputs, temp files, accidental dirs)

## 6.1 Repo Structure — Actual vs Intended

### Intended structure (from AGENTS.md §5.5)
```
/
├── README.md, AGENTS.md, CLAUDE.md, ...
├── src/
├── tests/
├── scripts/
├── assets/
├── docs/ (00_VISION.md through 49_PROJECT_BOOTSTRAP.md)
└── templates/
```

### Actual structure (messy)
```
D:\repositories\Quant-Nanggroe-AI-worktree/
├── .github/          # CI workflows (keep)
├── .mypy_cache/      # build cache (gitignored, delete)
├── .next/            # Next.js build (gitignored, delete)
├── .pytest_cache/    # pytest cache (gitignored, delete)
├── .qna_basetemp/    # pytest basetemp (gitignored, delete)
├── .ruff_cache/      # ruff cache (gitignored, delete)
├── .venv/            # Python venv (gitignored, keep)
├── __pycache__/      # Python cache (gitignored, delete)
├── -p/               # ACCIDENTAL dir (delete)
├── 0?/               # ACCIDENTAL dir (delete, corrupted)
├── archive/          # old archived docs (audit)
├── assets/           # static assets (audit)
├── audit_evidence/   # audit evidence (audit)
├── backups/          # backup files (audit)
├── cache/            # cached data (gitignored candidate)
├── config/           # risk config, settings (keep)
├── dashboard/        # Next.js frontend (keep, omp-owned)
├── data/             # journal, ledger, permission map (keep)
├── deploy/           # deployment scripts (audit)
├── docs/             # documentation (PARTIAL — archive stale, reconcile)
├── electron-app/     # Electron app (audit — unclear relevance)
├── fedwatch/         # Fed watch data (audit — unclear relevance)
├── graphify-out/     # knowledge graph output (audit — verify if used)
├── guardian_issues/  # Guardian issues (audit — unclear relevance)
├── logs/             # log files (gitignored candidate)
├── node_modules/     # Node deps (gitignored, keep)
├── paper_state/      # paper trading state (audit — verify if current)
├── plan/             # plan documents (keep)
├── quant_nanggroe/   # core Python package (keep)
├── quant_nanggroe_ai.egg-info/  # stale package metadata (delete)
├── research/         # research bundles (audit — verify relevance)
├── results/          # backtest results (audit — verify staleness)
├── scratchpad/       # 25 temp files (clean)
├── scripts/          # utility scripts (audit — verify which are called)
├── tests/            # test suite (keep)
├── usd_preview_0327/ # USD preview (audit — unclear relevance)
├── [30+ stray root files]  # pytest outputs, temp files, accidental dirs
└── ...
```

### Stray root files to clean
Resolved 2026-12-11 (`archive/root_tidy_2026-12-11/MANIFEST.md`). Every temp
entry in the prior list is gone; `audit_trail.json` (empty stub written by the
`engine/audit.py` CWD fallback) and `unused` (stale `self_improvement` tune-state
JSON left by an older `state_path` literal) were moved to that archive, not
deleted. `.freebuff/project-id` and a stray root `node_modules/.vitest-cache`
went to the same archive. `qna_journal_analysis.py` and `qna_tray.py` stay: they
are two of the four root `.py` files the root allowlist permits (`qna_tray.py`
is launched by `launch.bat:142`).
| File | Action |
|---|---|
| audit_trail.json | Archived 2026-12-11 (empty fallback stub) |
| unused (no extension) | Archived 2026-12-11 (stale tune-state) |
| qna_journal_analysis.py | Keep (root allowlist; audited 2026-11-29) |
| .env, .env.example, .env.template | Keep (config) |
| alembic.ini | Keep (if used) |
| launch.bat, launch.sh, run_qna.sh | Keep (entry scripts) |
| vault-sync-wrapper.bat | Keep (ops script) |
| WATCHDOG.yml | Keep (ops config) |

### Directories to audit (orphan check)
| Dir | Files | Pipeline-relevant? | Action |
|---|---|---|---|
| scripts/ | 20+ | PARTIAL | Audit: which are called by cron/daemon? |
| tests/ | 50+ | YES | Keep; verify all pass |
| research/ | 1 bundle | PARTIAL | Audit: still referenced? |
| results/ | ? | PARTIAL | Audit: current backtest results? |
| archive/ | 4 files | PARTIAL | Audit: still needed? |
| paper_state/ | ? | PARTIAL | Audit: current paper trading state? |
| graphify-out/ | ? | PARTIAL | Audit: still used for knowledge graph? |
| audit_evidence/ | ? | PARTIAL | Audit: still referenced? |
| backups/ | ? | NO | .gitignore candidate |
| cache/ | ? | NO | .gitignore candidate |
| logs/ | ? | NO | .gitignore candidate |
| electron-app/ | ? | UNCLEAR | Audit: relevance to QNA? |
| fedwatch/ | ? | UNCLEAR | Audit: relevance to QNA? |
| guardian_issues/ | ? | UNCLEAR | Audit: relevance to QNA? |
| usd_preview_0327/ | ? | UNCLEAR | Audit: relevance to QNA? |
| assets/ | ? | UNCLEAR | Audit: relevance to QNA? |
| deploy/ | ? | PARTIAL | Audit: still used for deployment? |

### Duplicate/overlap directories to verify
| Issue | Details | Action |
|---|---|---|
| quant_nanggroe/ vs engine/ (if exists at root) | Verify canonical path | Check if engine/ exists at root |
| data/qna_trade_journal.db (root) vs quant_nanggroe/data/qna_trade_journal.db (canonical) | Root is stale | Delete root copy |
| docs/ vs plan/ vs research/ | Potential overlap in documentation | Audit for duplicates |
| .qna_basetemp/ vs .pytest_cache/ | Both pytest-related | Consolidate |

## 7. Definition of Done (QNA autonomous hedge fund)

## 7. Complete .md File Inventory (216 tracked)

### Tier 1 (GENERATED) — auto-generated, verify via script
| File | Status |
|---|---|
| TRUTH.md | ✅ up-to-date (verify_truth PASS) |

### Tier 2 (POLICY) — allowed behavior, file:line citations
| File | Status |
|---|---|
| CANONICAL.md | ⚠️ needs audit (file:line citations) |

### Tier 3 (CONVENTIONS) — how to work
| File | Status |
|---|---|
| AGENTS.md | ✅ updated (orchestration + antislop pointer) |
| CLAUDE.md | ⚠️ needs audit |
| COPILOT.md | ⚠️ needs audit (if exists) |
| CURSOR.md | ⚠️ needs audit (if exists) |

### Tier 4 (REGISTER) — defect/verdict index
| File | Status |
|---|---|
| STATUS_INDEX.md | ⚠️ needs audit (counts unverified) |
| docs/GAPS.md | ✅ G-90–G-97 |
| docs/SHIP_REVIEW.md | ⚠️ needs audit |

### Tier 5 (OTHER) — reconciled 2026-11-24 (setiap dokumen live punya satu tier claim)
| Category | Count | Status |
|---|---|---|
| docs/archive/ (71 archived + 10 sub-dirs) | ~81 | ✅ arsip historis — tidak dihitung `TRUTH.md` |
| docs/ (active, non-archive) | 12 | ✅ reconciled 2026-11-24 |
| plan/ (active) | 8 | ✅ reconciled 2026-11-24 |
| plan/reports/ | 4 | ✅ reconciled 2026-11-24 |
| plan/opencode/ | 0 | ✅ retired to `plan/archive/opencode-2026-11/` |
| archive/ (orphaned_v6.2) | ~4 | ⚠️ needs audit |
| Root .md (AGENTS, CANONICAL, CHANGELOG, CLAUDE, README, STATE, STATUS_INDEX, TRUTH) | 8 | ✅ reconciled 2026-12-11: verdict registers moved to `docs/verdicts/` |
| research/ | 0 | ✅ retired to `plan/archive/research-2026-10/` |
| dashboard/ | 2 | ✅ reconciled 2026-11-24 |
| quant_nanggroe/ (READMEs) | 4 | ✅ reconciled 2026-11-24 |
| usd_preview_0327/ | 1 | ✅ reconciled 2026-11-24 (report, Tier 5) |
| .qna_basetemp/ | 0 | ✅ retired to `plan/archive/basetemp-2026-11/` |
| .github/ (templates) | 5 | ✅ template repo-tooling — bukan dokumen (sengaja tanpa banner) |

### Scratchpad (25 temp files, not tracked)
| File | Size | Action |
|---|---|---|
| anchors.txt, anchors2.txt | 2.3KB, 0.3KB | Delete (temp) |
| app.txt, app2.txt, app3.txt | 0.5KB, 0.8KB, 0.1KB | Delete (temp) |
| consolidate.py | 3.2KB | Delete (temp) |
| cs.txt, em.txt, ens.txt | 0.8KB, 0.1KB, 1.6KB | Delete (temp) |
| gi.txt, gi2.txt | 0.7KB, 0.4KB | Delete (temp) |
| mc.txt, mi.txt | 1.2KB, 4.6KB | Delete (temp) |
| qna.txt, qna2.txt | 0.0KB, 0.1KB | Delete (temp) |
| routes.txt, tp.txt | 0.5KB, 1.0KB | Delete (temp) |
| AUDIT_REPORT.md | 11.9KB | Archive or delete |
| check2.ps1, check_obsidian.ps1, size.ps1, top.ps1, zip.ps1 | 0.2KB-0.4KB | Delete (temp) |
| mt5_check.py, phantom_out.txt | 0.9KB, 0.7KB | Delete (temp) |

## 8. Definition of Done (QNA autonomous hedge fund)

1. ✅ All gates green (quality, phantom, truth, targeted pytest)
2. ✅ Evidence freshness check (90 days)
3. ✅ Walk-forward per-fold fit() (rolling + CPCV)
4. ✅ Scheduler cross-process lock
5. ✅ Fail-closed fixes (liquidity, live_mode_guard, manager.py, MT5_PATH, None conflation, broker_pack)
6. ⏳ Execution bypass (remaining raw order_send → ExecutionManager)
7. ⏳ Scheduler single-process guard (in-process)
8. ⏳ Signal contract verify on real strategies
9. ⏳ docs/adr/ + 11 contradictions fixed
10. ⏳ 15 superseded docs retired
11. ⏳ 216 .md files audited (Tier 5→4)
12. ⏳ Repo tidy-up (orphan audit, scratchpad clean, duplicate verify)
13. ⚠️ Capital go/no-go (human-gated)
14. ⚠️ Kill-switch drill (human-gated)
15. ⚠️ Strategy admission (human-gated)
16. ⚠️ Exness credentials (human-gated)
17. ⚠️ Today screen + honesty sweep (omp-owned)
18. ⚠️ Native GUI (omp-owned)
19. ⚠️ Multi-broker UI (omp-owned)

---

## 26. Broker Integrations — Multi-Broker / Multi-Account

QNA must auto-detect brokers and accounts (not only MT5), support per-account trading toggles via UI/API, trade all enabled accounts simultaneously, and evaluate/manage accounts autonomously. No manual account config needed for detection.

**Auto-detect.** MT5: `mt5.account_info()` + `mt5.terminal_info()`; keep `QNA_MT5_LOGIN` as override only. Every adapter implements `discover_accounts()` → `[{login, server, name, currency, balance, tradable}]` and `discover_symbols()`. Unified registry: `quant_nanggroe/data/account_ledger.json` (canonical), auto-populated by a `broker_factory` that instantiates all configured brokers. Mismatch vs `QNA_EXPECTED_*` logs + surfaces via `/api/system/doctor` (never silently accept).

**Abstraction.** `exchange/broker_base.py` ABC gains `discover_accounts`/`discover_symbols`. `MT5Broker`, `AlpacaBroker`, `IBKRBroker`, `OANDABroker`, `ExnessBroker` implement them.

**UI toggle (backend-connected).** `GET /api/accounts/ledger` → per-account `{login, server, name, tradable, policy_status, policy_reason, balance, equity}`. `POST /api/accounts/{login}/toggle` → operator enable/disable (writes tradable set, never auto). `POST /api/accounts/discover` → refresh ledger. Dashboard page + Native GUI reuse the same endpoints.

**Multi-account execution.** `ExecutionManager` holds `{login: broker}`; `execute_order(order, account_login)` routes to the right broker; `None` fans out to all tradable accounts. Per-account positions/P&L/risk limits; global portfolio risk across accounts. Kill switch: global + per-account; LEVEL_2/3 flattens all accounts and cancels all resting orders across brokers.

**Autonomous account management.** Per-account metrics (win rate, PF, drawdown, Sharpe, slippage) tagged by account login in the canonical journal. `trading_permission.json` becomes per-account-strategy. Portfolio agent may suggest reallocation within risk limits; capital moves need human approval. Per-account health in doctor endpoint. Fail-closed: a breached account halts independently; global halt only on system-level failure.

**Phases.** P0 auto-detect (MT5 + ledger + `/api/accounts/discover`); P1 abstraction (other adapters or stubs); P2 UI toggle + dashboard page; P3 multi-account execution (fan-out, per-account risk, journal tagging); P4 autonomous evaluation (per-account admission, reallocation suggestions); P5 Native GUI account management.

**Safety.** FundedElite 214157 hard-denied (built-in, not configurable). No auto-enable of newly discovered accounts. Per-account limits enforced independently. Global kill affects all accounts. All account changes audited.

**Files.** `exchange/broker_base.py`, `mt5_broker.py`, `broker_factory.py` (new), `engine/execution/manager.py`, `engine/risk/manager.py`, `engine/risk/account_policy.py`, `api/routes/accounts.py` (new), `engine/journal_sync.py`, `data/account_ledger.json`, `config/risk_config.json`.

## 27. Exness Broker Adapter

Exness is one adapter in the multi-broker architecture. Exness-specific parts: RSA request signing and host discovery; everything else (toggle, multi-account execution, autonomous evaluation) is shared with §26.

**API.** Host discovery on the DNS-widget Gateway host returns a per-account Access Point (e.g. `ap-xxxx.exness.com`) — not global. Auth headers: `EXN-API-KEY`, `EXN-SIGN` (RSA signature over path+query+body), `EXN-TIMESTAMP`, `EXN-SIGN-VERSION`, `EXN-IDEMPOTENCY-KEY`. `GET /v1/configuration/accounts/{account_id}/account` → currency, leverage, margin_call_level, stop_out_level. Trading endpoints: place/modify/close orders, get positions, get history. 429 = rate limit (backoff); 503 = temporary (retry); 401/1000 bad key; 401/1001 bad signature; 404/2000 account not found.

**Adapter.** New `quant_nanggroe/exchange/exness_broker.py` implementing `BrokerBase`: `discover_accounts`, `discover_symbols`, `place_order`, `close_position`, `modify_position`, `get_positions`, `get_account_info`, `get_history`. Signing helper loads the RSA key from env (`EXNESS_API_SECRET` / key file) — never hardcoded. Host discovery caches per account; retry on 503; exponential backoff on 429 (≤10 req/s/account).

**Fail-closed.** 401 → account `unavailable` (not tradable). 404 → remove from ledger. 503 → retry with backoff. Operator must toggle tradable; no auto-enable.

**Phases.** P0 signing helper (verify with read-only account config request); P1 host discovery + cache; P2 `discover_accounts` → ledger; P3 trading endpoints; P4 broker-factory integration + startup auto-detect; P5 UI toggle via §26 endpoints; P6 behavioral tests (signing, discovery, mocked order placement, fail-closed on auth failure).

**Files.** `exchange/exness_broker.py` (new), `exchange/broker_base.py`, `exchange/broker_factory.py`, `engine/execution/manager.py`, `engine/risk/account_policy.py`, `data/account_ledger.json`, `config/risk_config.json`, `tests/test_exness_broker.py` (new).

**Secrets policy.** API key/secret live only in env or `security/keyvault.py`. Never commit keys; `gitleaks` in CI. The legacy credential dump formerly referenced under `plan/` is redacted and must be treated as compromised/rotated by the operator.

## 28. Native GUI (PyQt6/PySide6)

Native desktop operator surface mirroring the web dashboard's 5 primary screens + Today, same honesty contract (null → `—`, loading → skeleton, empty → cause+action, value carries provenance), consuming the existing FastAPI backend (`localhost:8000`) via httpx. No new backend routes.

**Screens.** Today (gate verdict, exposure, P&L, exceptions, next action); Portfolio (positions, P&L, unresolved exits bucket); Risk (gate verdict + reason code, utilization, kill switch, limits); Activity (trades, pending orders, execution audit); Intelligence (feeds + source/timestamp provenance, macro, orderflow); Operations (health — 503 = stop, doctor, guardian, event stream).

**Plan.** Scaffold under `gui/` (or `native_gui/`); httpx client mirroring `dashboard/src/lib/api`; 6 screens with QSS Bloomberg theme (amber/black, monospace, tabular numerals); 4-state numeric tile widget; wire endpoints (503 handled as stop, not degraded badge); keyboard nav + QSplitter layout; pytest-qt or manual test.

**Constraints.** Same backend, same fail-closed safety, no gate bypass. `dashboard/src/**` untouched (omp-owned). Credentials from `.env` only. Needs approval before implementation.

## 29. Role Map & Division Status (27 divisions)

Source: `ROLES.txt` (595 roles, 27 divisions). **Strong:** Quant, Risk Management, Technology, Model/Strategy Validation, Knowledge/Intelligence. **Partial:** Executive/Governance, Investment, Strategy Desks, AI/ML, Research Lab, Data, Market Data, Trading & Execution, Portfolio Construction, Cybersecurity, Operations, Compliance, Audit/Control, Experimental Lab. **Minimal:** Infrastructure, Financial Engineering, Treasury, Accounting. **None:** Legal, HR, Investor Relations, Marketing.

**Covered by code:** risk gatekeeper, position/daily-loss/drawdown limits, kill-switch, trade approval, leverage/exposure control, emergency shutdown, model/strategy validator, backtest auditor, overfitting/look-ahead/leakage detectors, walk-forward validator. **Missing (human/infra):** board, CIO, CRO (config owner), CTO, Head of Data, ops desk, compliance, legal, IR, HR, marketing, treasury, accounting. **Missing (tech):** low-latency/HPC/GPU, SRE, DevSecOps, DBA, network. **Missing (research):** alpha/signal/ML/microstructure/execution researchers.

**Autonomy pillars.** Self-improving (AutoRegistry + StrategyEvolver + SelfFineTuner — call graph to verify); self-learning (TradeLifecycleManager + evaluation feedback — verify); self-trading (ExecutionManager → broker — needs single scheduler + no bypass); self-evaluating (OOS gate + walk-forward + kill-switch drill — human sign-off for capital).

## 30. Orchestration Waves O0–O6 & Concurrency

| Wave | Gate | Lanes | Exit evidence |
|---|---|---|---|
| O0 | plan_lint + truth/permission read | coordinator only | eligible task list + closed briefs |
| O1 | journal/evidence inventory | audit strategy, wiring, docs (read-only) | measured vs unmeasured list |
| O2 | candidate has real data | 1 walk-forward + 1 independent validation | net-basis reproducible report |
| O3 | permission stays deny-by-default | safety/wiring impl + behavioral tests | reason code, veto path, real acceptance |
| O4 | API contract stable | backend route + dashboard lane (shared contract) | 4-state UI with real data or fail-closed |
| O5 | code/data change verified | documentation lane + vault-sync | authority docs aligned, vault mirror done |
| O6 | all evidence gathered | coordinator only | plan_lint, scoped tests, truth regen, diff review, honest verdict |

**Concurrency.** Host 4 cores/8 threads, 16 GB RAM. Max 2 active workers; 1 heavy job at a time. Never two pytest sessions concurrently. Empty `PYTHONPATH` always. Targeted tests only. All workers get explicit root `D:\repositories\Quant-Nanggroe-AI-worktree`. No `git add -A` / commit / push without human approval. Never edit the other division's files; hand off in `ORCHESTRATION.md`.

**Verification each wave.** `python scripts/quality_gate.py`; `.venv/Scripts/python.exe scripts/phantom_gate.py`; `python scripts/verify_truth.py --check`; targeted pytest (`PYTHONPATH=""`, `--basetemp D:\repositories\.pytest-tmp`); update every affected `*md`; vault-sync; keep wiring/pipeline/UI/strategy/killswitch/docs consistent.

**Human-gated (never autonomous):** capital go/no-go, live L3/L4 authorization + capital limits, risk-limit changes, strategy admission sign-off, kill-switch drill execution, Exness credentials provisioning, Grabify licensing.
## 31. Wave R — Rust Rewrite (rust-anything) — audit dulu, port bertahap

> **AUTHORIZED 2026-12-04 — bounded incremental port.** Founder approved starting Wave R. Scope is one deterministic unit per cycle, beginning with `engine/risk/drawdown.py`. Q6.1 still shows no measured compute bottleneck; this is a safety/contracts port, not a performance rewrite. R1's other risk modules (`trading_permission`, `manager`, `kill_switch`, `exit_manager`) remain Python until drawdown parity is independently reviewed and Q6.6 mixed-runtime rollback is written. Capital remains NO-GO; a Rust port opens no gate.

> **2026-12-04 — R1.1 re-verified, ABI v2 negotiated, rollback policy written.**
> `qna_risk_abi_version()` returns 2 and `rust_drawdown.py` rejects any DLL whose
> ABI differs before binding symbols. Verification: 23 parity/negative-control
> pytest passed, 7 cargo tests passed, `scripts/r0_baseline.py --check` OK, and
> missing-library, ABI-mismatch, and null-handle controls all fail closed with
> no fallback. `scripts/bench_rust_risk.py` records the FFI path at ~2.093x the
> Python update cost, so this is explicitly not a performance lift.
> `docs/RUST_ROLLBACK_POLICY.md` (Q6.6) defines configuration-only rollback,
> backend selection, snapshot compatibility, and the five conditions before
> another unit; only the benchmark and C ABI review are closed, while
> independent review, founder acceptance, and the 6 GB disk gate remain open.
> Those other R1 modules remain Python; this entry authorizes nothing new.
> Capital NO-GO.

> **2026-12-07 — R1.2 parity recorded, no lift, no new authorization.**
> Four bounded risk kernels reached recorded parity and `rust-anything gate`
> PASS: `atr_sl` 7/7, `vix_gate` 54/54, `quick_veto` 334/334,
> `trading_profile` 722/722. They are standalone crates; no Python call path
> loads them, so the front door still falls back 6/6. Drawdown remains the only
> runtime-selectable unit (27 pytest + 9 cargo, ABI v2, ~2.093x slower than
> Python). Ten further `engine/risk` units were read and deliberately left in
> Python; reasons are recorded in `qna_rust/MAP.md` ("Keep-in-Python dispositions").
> Open before any next unit: independent review, founder acceptance of
> `docs/RUST_ROLLBACK_POLICY.md`, a per-unit baseline/fixture, explicit founder
> approval, and 6 GB free disk (5.5 GB on 2026-12-08; range 4.0–5.5). Capital NO-GO.

> Skill: https://github.com/erkamyaman/rust-anything (v1.4.0). Metode: record behavior
> → port unit satu per satu → replay verify → lift. Original Python TIDAK diubah
> sampai lift penuh. Syarat user (2026-11-23): tidak ada implementasi QNA yang
> hilang — semuanya ter-porting dan ter-verifikasi.

### R0 — Full audit & inventory (prasyarat, blocking)
|R#|Task|Est.|Verify|
|---|---|---|---|
|R0.1|Inventory seluruh file repo (quant_nanggroe/, scripts/, tests/, dashboard/, plan/) + klasifikasi per modul: core-trading, risk, strategies, API, data, docs|1d|manifest inventaris lengkap, jumlah file per modul|
|R0.2|Dokumentasikan behavior eksternal setiap modul (API routes, order path, risk gates, scheduler, journal)|2d|daftar kontrak behavior + expected output|
|R0.3|Record behavior baseline untuk replay test (rust-anything record) — modul pertama: engine/risk (paling kritis + deterministik)|1d|replay suite jalan di Python|
|R0.4|Tidy-up: bersihkan scratchpad/, arsip, dead code; keputusan eksplisit port vs keep-as-is per direktori (dashboard Next.js tetap TS)|1d|daftar port / keep-as-is per direktori|

### R1–R5 — Porting (urutan safety-critical dulu)
|R#|Unit|Verify|
|---|---|---|
|R1|engine/risk (trading_permission, manager, constants, kill_switch, exit_manager)|replay PASS, deny-by-default terjaga|
|R2|engine/execution + exchange/mt5_broker (FFI ke MT5 atau reimplement)|replay PASS, order path tunggal|
|R3|engine/agentic (vote_chamber, committee), journal_sync, scheduler|replay PASS|
|R4|api/ (FastAPI → axum), kontrak /health, /order, /api/system/doctor identik|contract test Python-vs-Rust|
|R5|strategies + backtest + walk_forward; sisa utilities|full replay suite PASS|

### Aturan Wave R
- Satu unit per siklus: record → port → replay → review. Fallback dilarang saat lift.
- Gate O0–O6 tetap berlaku; quality/phantom/truth gates tetap jalan di sisi Python sampai lift.
- Wave A (A1 routing order_send, dll.) selesai DI PYTHON DULU sebelum port — jangan port kode yang belum dirouting.
- Capital NO-GO tidak berubah; Rust rewrite tidak membuka gate apapun.
- TRUTH.md ditulis ulang per generator setelah tiap unit lift.

## 32. Wave G — Rebrand: "Quant Nanggroe AI" → "Quant Nanggroe Algorithmics" + filosofi Autonomy

> Keputusan founder (2026-11-24). Nama baru: **QNA — Quant Nanggroe Algorithmics**.
> Akronim QNA dan nama paket `quant_nanggroe` TIDAK berubah (zero import breakage).
> Filosofi: *Quant* (tetap) + *Nanggroe* (bahasa Aceh: negeri/nation/state — tanah
> tempat sistem berdiri) + *Algorithmics* (algoritma sebagai penduduk negeri itu).
> Identitas tujuan: **Autonomous Algorithmics — Autonomous Hedge Fund**: sistem yang
> riset, memutuskan, mengeksekusi, dan mengevaluasi dirinya sendiri di dalam konstitusi
> risiko fail-closed (Wave O0–O6 + Wave R Rust adalah jalannya; Wave G adalah namanya).

### Urutan eksekusi
Rebrand **bukan rencana utama** — jalan setelah repo sehat (gates hijau di C:) dan
**sebelum** Wave R porting besar, supaya kode Rust lahir sudah pakai nama baru.
Posisi: `Wave G after gates-green, before R0.1`. Dokumen (G1–G3) boleh paralel dengan Wave A.

### G1 — Identitas & docs (1d, no code)
|Task|Detail|Verify|
|---|---|---|
|G1.1|pyproject.toml: description + author "Quant Nanggroe AI Team" → "Quant Nanggroe Algorithmics"|grep pyproject → 0 "AI Team"|
|G1.2|AGENTS.md, README.md, CANONICAL.md, STATUS_INDEX.md, CHANGELOG.md: nama + satu paragraf filosofi Autonomy (Quant/Nanggroe/Algorithmics)|grep root *.md → 0 "Quant Nanggroe AI" (kecuali konteks historis bertanda [legacy])|
|G1.3|docs/*.md live (bukan archive/): rebrand teks|grep docs/*.md archive exclusion → 0|

### G2 — Kode user-facing (1-2d, string-only)
|Task|Detail|Verify|
|---|---|---|
|G2.1|63 file .py di quant_nanggroe/ + engine/: docstring, TUI title (qna.py:694), argparse description (qna.py:1497), banner (qna.py:1595), agent prompts/self-description (agents/base.py:220 dst.) — SEMUA string literal, TIDAK ada identifier|pytest targeted + grep "Quant Nanggroe AI" --include=*.py → 0|
|G2.2|deploy/monitoring/prometheus.yml, dashboard copy (title, footer, about)|npm run test + tsc --noEmit|
|G2.3|TRUTH.md header via generator (verify_truth.py dipatch menulis nama baru)|verify_truth --check PASS|

### G3 — Metadata & infra (0.5d)
|Task|Detail|Verify|
|---|---|---|
|G3.1|GitHub/GitLab/Codeberg repo description + README badge|API check|
|G3.2|Vault Obsidian mirror + archive/*.md: DIBIARKAN (historis, [legacy]) — arsip adalah catatan, bukan etalase|grep archive → boleh >0|
|G3.3|Commit tunggal per sub-wave G1/G2/G3, push reconstruct_rust|ls-remote SHA maju|

### Aturan Wave G
- JANGAN rename paket `quant_nanggroe`, direktori, env prefix `QNAI_`, JOURNAL_DB path, atau apapun yang fungsional — hanya display strings & metadata.
- `Quant Nanggroe AI` di file arsip/riwayat (docs/archive/, plan/archive/, archive/) dibiarkan: histori tidak direvisi.
- Rebrand tidak mengubah gate apapun: capital tetap NO-GO, OOS evidence tetap prasyarat.
- Setelah G3, seluruh dokumen baru menulis "QNA (Quant Nanggroe Algorithmics)".

## 33. Urutan gelombang final (single roadmap)

> **HISTORICAL — superseded by §37/§38 and the Q0–Q9 ledger.** The current ordering is Q0→Q9 in `plan/qna_plan.json`, not the W/R/G sequence below.

```
Gates hijau di C:\qna_main (quality/phantom/verify_truth + venv 3.11)
  → Wave A  (autonomy hardening, Python)
  → Blocked tasks: T5.5b → T1b.8 → T3.3 → T4.1 → T4.5 → T2b.6-9 → T9.1 → T10.6
  → 11 evidence-lost tasks re-verified
  → Wave B  (human gates: capital, risk, admission)
  → Wave G  (rebrand AI→Algorithmics; G1-G3, paralel dgn Wave A docs tasks)
  → Wave R  (Rust rewrite R0→R5; kode baru lahir sebagai Quant Nanggroe Algorithmics)
  → Wave C/D/E/F (dashboard, QA, self-evolution, cron)
```

Hasil akhir: **QNA — Autonomous Algorithmics, Autonomous Hedge Fund** di negeri
Nanggroe: algoritma sebagai warga, konstitusi risiko sebagai hukum, bukti OOS
sebagai syarat kewarganegaraan modal.

## 34. Absorpsi dokumen rencana (2026-11-24)

Sejak 2026-11-24 hanya ada **SATU dokumen rencana aktif: `plan/UNIFIED_MASTER_PLAN.md`**. Semua dokumen lain adalah arsip atau bukti audit.

### 34.1 Rencana yang diarsipkan ke `plan/archive/`

| Dokumen | Lokasi asal | Status | Diserap ke | Catatan |
|---|---|---|---|---|
| `MASTER_PLAN.md` | plan/ | Archived | §1 (Waves A–F), §2, §4 | AS-IS/TO-BE/wiring/conflict/migration |
| `SINGLE_MASTER_PLAN.md` | plan/ | Archived | §1, §6.1 | 23 sections consolidated |
| `EXECUTION_PLAN.md` | plan/ | Archived | §1, §3 | Waves, concurrency, success criteria |
| `ORCHESTRATION_QNA_AUTONOMOUS.md` | plan/opencode/ | Archived | §29, §30 | Divisions, waves O0–O6 |
| `ORCHESTRATION.md` | repo root | Archived | §30 | Two-agent split (superseded) |
| `PLAN_TODO.md` | repo root | Archived | §1 + qna_plan.json | H1–H14 checklist |
| `NATIVE_GUI_PLAN.md` | plan/ | Archived | §28 | PyQt6, 6 phases |
| `MULTI_BROKER_MULTI_ACCOUNT_PLAN.md` | plan/ | Archived | §26 | Auto-detect, toggle, simultaneous trading |
| `EXNESS_BROKER_INTEGRATION_PLAN.md` | plan/ | Archived | §27 | RSA signing, host discovery, API key redacted |
| `QNA_AUTONOMOUS_HEDGE_FUND_ROADMAP.md` | plan/ | Archived | §1, §7, §8 | 27 divisions, definition of done |
| `CLEANUP_PLAN.md` | plan/ | Archived | §1 Wave A (A8–A11) | Tree classification |
| `RENCANA_BARU.md` | plan/ | Archived | §1 Wave A | Truth single-source fixes |
| `ARCHITECTURE.md` | repo root | Archived | §1, §2 | 16 sections architecture |

### 34.2 Bukti audit (dipertahankan di `plan/reports/` — bukan rencana)
Empat laporan di `plan/reports/` adalah **bukti audit**, bukan dokumen rencana. `plan/UNIFIED_MASTER_PLAN.md` tetap satu-satunya dokumen rencana aktif.
| Dokumen | Lokasi | Peran |
|---|---|---|
| `CANONICAL_UPDATE_PLAN.md` | plan/archive/plan-reports-2026-11/ | ⛔ Retired 2026-11-24 — rencana D4 sudah dieksekusi (`docs/adr/` ada) |
| `CONFLICT_REGISTER.md` | plan/reports/ | 14 conflicts (C01–C14) |
| `GRAPHIFY_AUDIT.md` | plan/reports/ | Graph audit (27k nodes, current HEAD) |
| `MD_INVENTORY.md` | plan/archive/plan-reports-2026-11/ | ⛔ Retired 2026-11-24 — snapshot 2415 baris, digantikan `TRUTH.md` §Docs |
| `ORPHAN_DECISIONS.md` | plan/reports/ | Orphan decisions (14 items) |
| `SUBAGENT_BRIEFS.md` | plan/archive/plan-reports-2026-11/ | ⛔ Retired 2026-11-24 — diserap §29/§30 |
| `STRATEGY_UI_RESEARCH.md` | plan/reports/ | Strategy ↔ UI mapping (~175 families, 42 routes) |

### 34.3 Laporan orkestrasi (diarsipkan 2026-11-24)

| Dokumen | Lokasi | Peran |
|---|---|---|
| `ORCH-WAVE0.md` | plan/archive/opencode-2026-11/ | Wave 0 audit (read-only) |
| `ORCH-WAVE1-ARCH.md` | plan/archive/opencode-2026-11/ | Architecture report (read-only) |
| `ORCH-WAVE1-RESEARCH.md` | plan/archive/opencode-2026-11/ | Research report (read-only) |

### 34.4 Dokumen spesifikasi/otoritas (dipertahankan di lokasi asal, bukan rencana)

| Dokumen | Lokasi | Peran |
|---|---|---|
| `CANONICAL.md` | repo root | Policy (Tier 2) |
| `AGENTS.md` | repo root | Conventions (Tier 3) |
| `STATUS_INDEX.md` | repo root | Defect/verdict register (Tier 4) |
| `docs/AUTHORITY.md` | docs/ | Authority ladder |
| `docs/GAPS.md` | docs/ | Gap register (G-90–G-97) |
| `TRUTH.md` | repo root | Generated source of truth (Tier 1) |
| `CHANGELOG.md` | repo root | Changelog |
| `README.md` | repo root | Project overview |
| `docs/ARCHITECTURE.md` | docs/ | ⛔ tidak ada di tree — jangan dirujuk |
| `docs/STRATEGIES.md` | docs/ | Strategy documentation |
| `docs/SHIP_REVIEW.md` | docs/ | Ship review verdict |
| `docs/INTEGRATION_EXECUTION_PLAN.md` | docs/ | Integration execution (spec, not plan) |
| `docs/QNA_INTEGRATION_MASTER_PROMPT.md` | docs/ | Integration master prompt |
| `docs/SUBAGENT_PROMPTS.md` | docs/ | Subagent prompts |
| `docs/STRATEGY_DOSSIER_TEMPLATE.md` | docs/ | Strategy dossier template |

### 34.5 Dokumen eksternal (di `C:\tmp\`) — serap ke rencana ini

| Dokumen | Lokasi | Peran | Diserap ke |
|---|---|---|---|
| `qna-org-plan.md` | `C:\tmp\` | Org realization plan (8 human roles, 9 agents, 6 initiatives, 6 tracks) | §29, §30, §34.5 note |
| `qna-org-roster.md` | `C:\tmp\` | Complete org roster (front/middle/back office, 121 roles, RACI, governance) | §29, §30, §34.5 note |

> **Catatan konflik organisasi** (dari `qna-org-roster.md` vs rencana saat ini):
> - Roster mendefinisikan **Investment Committee (IC)** sebagai body voting admission (2/3 quorum, CEO+CRO sign-off) — rencana saat ini hanya menyebut "Head of Research sign-off" (B3) dan "CEO+CRO" (B1). Diselaraskan: admission butuh IC vote + CEO+CRO signature (stage 6 RACI).
> - Roster menamakan **CRO** sebagai unappealable VETO (row 68) dan **Risk Committee** monthly + on exception — rencana saat ini B2 "Risk limit changes → CRO ratification". Konsisten.
> - Roster menamakan **Model Validator / Independent Valuation** sebagai irreducible human — rencana saat ini tidak punya seat eksplisit. Disematkan ke Wave B (human-gated) sebagai catatan.
> - Roster menamakan **Head of Data** (H5) untuk feed health, symbol resolution — rencana saat ini A8 (repo tidy-up) & A7 (doc reconciliation) tapi tidak eksplisit. Disematkan ke §29 role map.
> - Roster `Fill` kolom: `H` human, `A` agent, `H+A`, `X` external — cocok dengan `plan/UNIFIED_MASTER_PLAN.md` §29 "Role Map & Division Status".
>
> Tidak ada keputusan diam-diam; semua ketidakselarasan dicatat di sini untuk keputusan CEO/CRO.

### 34.6 Dokumen arsip lama di repo root (sudah pindah ke `plan/archive/`)

| Dokumen | Status |
|---|---|
| `CLEANUP_PLAN.md` | Diarsipkan ke `plan/archive/` |
| `PLAN_TODO.md` | Diarsipkan ke `plan/archive/` |
| `RENCANA_BARU.md` | Diarsipkan ke `plan/archive/` |
| `ORCHESTRATION.md` | Diarsipkan ke `plan/archive/` |
| `ARCHITECTURE.md` | Diarsipkan ke `plan/archive/` |
| `ADR.md` | Diarsipkan ke `plan/archive/` (konten: superseded → docs/adr/) |

### 34.7 Retire 2026-11-24 (A6) — 38 dokumen superseded → `plan/archive/`

Rincian per-file (path | tier | superseded-by | aksi), daftar `needs-human`, dan
bukti `git mv` ada di **`plan/archive/SUPERSESSION_2026-11-24.md`**.

| Tujuan arsip | Jumlah | Contoh |
|---|---|---|
| `plan/archive/docs-audits-2026/` | 21 | `CONTROL_PANEL.md`, `ENSEMBLE_WALK_FORWARD.md`, `FORENSIC_AUDIT_2026-09-28.md`, `MD_DOCUMENTATION_MANIFEST.md`, `RISK_CONSTANTS_VERIFIED.md`, `FINAL_USER_ANSWER.md`, `docs/BACKEND_REAUDIT.md`, `docs/REVIEW_2026.md`, `docs/PORTFOLIO.md` |
| `plan/archive/integrations-e-drive-2026/` | 6 | `docs/E_DRIVE_INTEGRATION_PLAN.md`, `docs/P1_*_INTEGRATION.md` ×5 |
| `plan/archive/plans-2026-11/` | 1 | `docs/QNA_FULL_AUDIT_AND_IMPLEMENTATION_PLAN.md` |
| `plan/archive/plan-reports-2026-11/` | 3 | `MD_INVENTORY.md`, `CANONICAL_UPDATE_PLAN.md`, `SUBAGENT_BRIEFS.md` |
| `plan/archive/opencode-2026-11/` | 3 | `ORCH-WAVE0.md`, `ORCH-WAVE1-ARCH.md`, `ORCH-WAVE1-RESEARCH.md` |
| `plan/archive/basetemp-2026-11/` | 2 | `.qna_basetemp/FINAL_USER_ANSWER.md`, `.qna_basetemp/LIVE_PATH_VERIFIED.md` |
| `plan/archive/dashboard-2026-11/` | 1 | `dashboard/AGENTS.md` |
| `plan/archive/research-2026-10/` | 1 | `research/architecture-survey-2026-10-10.md` |

Setiap file yang dipindahkan dimulai dengan baris
`ARCHIVED 2026-11-24 — superseded by <path>`. `plan/archive/` tidak dihitung
`TRUTH.md` (exclude dir `archive`), jadi pemindahan tidak mengubah angka dokumen live.
Tier claim per dokumen live mengikuti `docs/AUTHORITY.md`; TIER 5 memakai satu baris
banner seragam.
## 34.8 Sumber yang hilang bersama volume D: (2026-11-24)
Sebutan D: di bawah merujuk pada `D:\repositories\qna` (volume rusak 2026-10, tidak bisa di-mount sejak 2026-11-24). Tiga kelas dokumen rencana/bukti tidak punya salinan di `C:\qna_main`:

### 34.8.1 Laporan ekstraksi repo eksternal (Wave D/E/F — 4 file)
| Dokumen | Peran | Ganti oleh |
|---|---|---|
| `plan/reports/EXTERNAL_REPO_EXTRACTION_WAVE1.md` | Bukti per-repo Wave D (D1–D17) | Wave D adoption items §1 |
| `plan/reports/EXTERNAL_REPO_EXTRACTION_WAVE2.md` | Bukti per-repo Wave E (E1–E15) | Wave E adoption items §1 |
| `plan/reports/EXTERNAL_REPO_EXTRACTION_WAVE3.md` | Bukti per-repo Wave F (F1–F8) | Wave F adoption items §1 |
| `plan/reports/EXTRACTION_SUMMARY.md` | Ringkasan gabungan D/E/F | §1 ringkasan gelombang |

**Ketidaktersediaan:** Tidak ada salinan di C:; jejak bukti ekstraksi per-repo tidak bisa dipulihkan kecuali volume D: di-mount kembali.

### 34.8.2 Log audit MT5 per-pair (7 file)
| Dokumen | Peran |
|---|---|
| `plan/opencode/reports/AUD-QNA-1026.log` | Verifikasi MT5 pair 1026 |
| `plan/opencode/reports/AUD-QNA-1026b.log` | Verifikasi MT5 pair 1026 (lanjutan) |
| `plan/opencode/reports/DOC-TRUTH-SYNC.log` | Sinkronisasi dokumen ↔ truth |
| `plan/opencode/reports/EVIDENCE-GATE-AUDIT.log` | Audit gerbang bukti |
| `plan/opencode/reports/MULTIPAIR-AUDIT.log` | Audit multi-pair MT5 |
| `plan/opencode/reports/QNA-LIVE-TRADE.log` | Log live trade MT5 |
| `plan/opencode/reports/T1.1.log` | Task T1.1 evidence |

**Ketidaktersediaan:** Tidak ada salinan di C:; bukti verifikasi MT5 per-pair tidak direstate di mana pun di repo.

### 34.8.3 ARCHITECTURE.md (16 sections)
| Dokumen | Status §34.1 | Realita |
|---|---|---|
| `ARCHITECTURE.md` (repo root) | Diklaim "Archived" ke `plan/archive/` | **Tidak ada** di `plan/archive/` manapun |

Deskripsi arsitektur live: §6.1 rencana ini + `AGENTS.md`.

### Aturan pemulihan (explicit)
Apabila volume D: di-mount kembali:
1. Salin 4 file Wave D/E/F ke `plan/archive/plan-reports-2026-11/`
2. Salin 7 log MT5 ke `plan/archive/opencode-2026-11/`
3. Hapus baris "missing"/"tidak ada" di tabel di atas
4. `plan/UNIFIED_MASTER_PLAN.md` tetap satu-satunya dokumen rencana aktif — pemulihan hanya mengembalikan jejak bukti, tidak menambah rencana baru.
## 35. Path portability invariant (2026-11-24)

**Rule.** No drive-letter or UNC literal in tracked code/config/shell. Resolve from
`Path(__file__).resolve().parents[n]`, a repo-relative config value, or an env override.
Unset env → loud failure, never a guessed path.

**Why.** The repo moved from `D:\repositories\...` to `C:\qna_main` and 115 literals
made the tree machine-pinned. The same class of bug also hid four test fixtures
pointing at D:.

**Enforcement.** `scripts/path_portability_gate.py` wired into `scripts/quality_gate.py`,
exact `(file, line)` allowlist only for literals that must stay verbatim (the two
negative assertions that name a removed path), no file/glob suppression. Gate fails
by default.

**Meta-rule.** Every newly discovered defect class gets both a plan item and an
automated gate in the same wave as the fix. A manual cleanup without a gate does not
count as done.

**How the exceptions resolve.** MT5/Edge install probes derive from
`PROGRAMFILES`/`PROGRAMFILES(X86)`/`LOCALAPPDATA` plus `QNA_MT5_TERMINAL_DIRS`.
External upstream checkouts are provenance text without a drive letter, or an
env-var-gated optional import (`QNA_EXT_<NAME>` / `QNA_EXT_ROOT`).
## 36. Admission evidence invariant (2026-11-24)

**Rule.** Every admitted strategy in `data/trading_permission.json` must:
1. Match its referenced evidence file on: OOS trades, net profit factor, gross profit factor, purge/embargo bars, and `trade_list_sha256` (where present).
2. Have a unique `trade_list_sha256` — no two admitted IDs may share the same evidence blob.
3. Be registered in the engine strategy registry (`quant_nanggroe.engine.strategies.registry.create_strategy` / `list_strategies`).

**Why.** The walk-forward re-run (T12.2) proved `trading_permission.json` admitted `momentum` (453 trades, PF 1.5301, DSR 1.726, PBO 0.0) while its own evidence file (`momentum_wf_v2.json`) records 111 trades, DSR -2.001, PBO 0.943. Both `momentum` and `momentum_breakout_strategy` point to the same evidence file with identical `trade_list_sha256`. `momentum` is not registered in the engine — only `momentum_breakout_strategy` exists.

**Enforcement.** `scripts/permission_evidence_gate.py` wired into `scripts/quality_gate.py`. The gate:
- Loads `trading_permission.json`, resolves each strategy's `evidence_path` (searches `data/` and `plan/reports/`).
- Compares all numeric fields with tolerance for floats.
- Flags duplicate `trade_list_sha256` across IDs.
- Verifies each admitted ID via `StrategyRegistry.create_strategy` (guarded import — broken registry = gate FAIL).
- Exits 1 on any violation; `--json` for CI; `--max-report N` for output control.

**Remediation sequence.**
1. Re-run walk-forward per strategy (`scripts/run_wf_validation.py --strategy <id>`).
2. Reconcile ledger: `scripts/promote_strategy.py` is the ONLY path to update `trading_permission.json`.
3. No manual edits to the ledger; promotion requires fresh evidence passing all v2 gates (PF ≥ 1.30, trades ≥ 200, DSR ≥ 0, PBO ≤ 0.5, unique hash).

**Cross-refs.** `docs/GAPS.md#G-101`, `scripts/permission_evidence_gate.py`, `scripts/quality_gate.py`, `plan/reports/WF_T12_2.md`.


---

# 37. QNA Reconstruction & Institutionalization Amendment — 2026-11-25

> **This amendment supersedes conflicting priority, readiness, and sequencing statements in §§0–4, 6, 31, and 33.** Historical entries remain as history; they must not be presented as the current verified state. The current working-tree audit and reproducible evidence take precedence over old plan assertions.

## 37.1 Strategic direction — what QNA is being built to become

**QNA = Quant Nanggroe Algorithmics.**

QNA is intended to become a quantitative research and algorithmic systems platform, with a possible proprietary quantitative operation as a later business line. Its long-term ambition includes systematic research, strategy discovery, portfolio/risk engineering, controlled execution, and autonomous research/evaluation workflows.

This is a target, not a current capability claim. QNA must not describe itself as a functioning autonomous hedge fund, proven alpha engine, production-grade trading platform, or external-capital manager until each claim is supported by independent evidence and operational controls.

### Strategic boundaries

1. **Research platform:** data, research, experiment management, strategy lifecycle, simulation, validation, portfolio analytics, and auditability.
2. **Proprietary operation:** QNA may eventually deploy its own capital after all technical, quantitative, operational, and legal gates pass.
3. **Commercial technology:** software, infrastructure, analytics, or research products may be considered only after a real user problem and product boundary are validated.
4. **Outside/client capital:** managing, pooling, advising, or marketing investment products involving third-party capital is a separate legal and regulatory decision. No such activity is authorized by this plan.
5. **Hybrid business direction:** research/technology capability plus potential proprietary operations. The first sellable product and revenue model remain to be validated.
6. **Founder/team strategy:** solo-founder-led at the current stage. Use agents, contractors, and specialist advisors as bounded capacity, not as a substitute for accountable human authority. Do not create fictional human roles or claim a staffed institutional organization.
7. **Capital strategy:** strategic-first. Prioritize research/data/infrastructure partnerships, credits, pilots, and aligned strategic relationships before assuming a conventional fundraising path. No fundraising target is approved by this amendment.

## 37.2 Current state must be re-baselined

The opening “Current State (verified)” and several numeric claims in earlier sections are historical snapshots, not a reliable current baseline. The repository has a dirty worktree and a local HEAD that differs from the previously inspected remote branch snapshot. No agent may silently discard or normalize that difference.

Required baseline record:
- Local repository path and machine identity label (do not record secrets).
- Branch name and full HEAD SHA.
- Upstream tracking branch and remote HEAD SHA, if reachable.
- Full `git status --short --branch`, including tracked modifications and untracked files.
- File inventory with generated/cache/vendor exclusions stated.
- Python, uv, Node, npm, Rust toolchain, MT5 terminal/connector availability.
- Exact versions of dependencies and lockfiles.
- Existing test/gate evidence with timestamp, command, exit code, and output path.
- Local-only data, ignored files, and evidence directories that are not represented in Git.
- Backup/restore status and any unavailable source caused by failed volumes.

**Rule:** a dirty working tree is not a clean baseline. Preserve every pre-existing change. No reset, clean, mass move, deletion, or broad formatter is permitted during baseline capture.

## 37.3 New execution order — evidence before cleanup, architecture before porting

The former “TIDY UP FIRST” order in §3 is superseded. Repository cleanup is not the first objective. Safety, evidence integrity, and architecture understanding come first.

### Gate Q0 — Preserve and freeze the baseline

- Q0.1 Record local and remote commit identities and branch divergence.
- Q0.2 Inventory all pre-existing tracked modifications and untracked files; classify owner and purpose.
- Q0.3 Create and verify a restorable backup of hand-maintained plans and irreplaceable local evidence.
- Q0.4 Identify generated files, caches, ignored data, secrets, journals, and datasets without deleting them.
- Q0.5 Reconcile the local tree with GitLab/other remotes; differences must be explained, not force-synchronized.

**Exit criteria:** a signed-off baseline manifest, verified backup, and no unexplained destructive action. This gate does not require a clean tree; it requires a fully understood tree.

### Gate Q1 — Deep source and runtime audit

Audit the actual executable system, not only the documentation or directory names.

- Q1.1 Trace all runtime entry points: CLI, API, dashboard proxy, scheduler, autonomous cycle, daemon, scripts, broker callbacks, and desktop wrappers.
- Q1.2 Map process topology, startup/shutdown, singleton ownership, concurrency, locks, retries, timeouts, and crash recovery.
- Q1.3 Build a dependency graph from runtime callers and dynamic registries; classify implemented, partial, stub, dead, unreachable, duplicate, and unknown.
- Q1.4 Map API contracts, data contracts, state stores, configuration precedence, environment variables, and cross-process boundaries.
- Q1.5 Reconcile all material documentation claims against code and runnable evidence.
- Q1.6 Record performance baselines before proposing optimization.

**Deliverables:** source inventory, capability matrix, runtime/architecture map, dependency map, API contract inventory, documentation conflict register, and technical risk register.

**Exit criteria:** every money-path component and every major user-facing capability has a verified status and traceable evidence.

### Gate Q2 — Money-path and safety assurance

Trace the complete path:

`market/data event → strategy → signal validation → account policy → permission → risk → sizing → execution gateway → broker adapter → broker response/fill → journal → reconciliation → monitoring`.

- Q2.1 Find every broker send/modify/cancel/close call, including scripts, diagnostics, legacy folders, tests, plugins, and dynamic imports.
- Q2.2 Prove one sanctioned live-order entrypoint; block or isolate every alternate path.
- Q2.3 Prove permission is checked at the lowest layer that can open risk, not only in a factory or UI.
- Q2.4 Verify account identity, server, account type, symbol mapping, contract size, volume/step, margin, market hours, and tradability at the broker boundary.
- Q2.5 Verify risk checks are ordered correctly and cannot be skipped by retries, async paths, alternate brokers, or direct API calls.
- Q2.6 Verify kill switch at each level: block new orders, cancel pending orders, flatten where required, persist state across processes/restarts, and require human approval for systemic reset.
- Q2.7 Test duplicate order prevention, idempotency, partial fills, rejected orders, disconnects, stale prices, timeout ambiguity, and reconciliation after restart.
- Q2.8 Verify no test or diagnostic can accidentally use live credentials or a funded account.
- Q2.9 Add negative-control tests for every safety boundary and wire the gates into CI/quality_gate.

**Exit criteria:** independently reviewed order-path map, zero unexplained bypasses, tested denial behavior, account isolation, kill-switch drill evidence, and reproducible recovery/reconciliation tests. This gate does not authorize live trading.

### Gate Q3 — Data, journal, and evidence integrity

- Q3.1 Establish canonical schemas and versioning for market data, bars, ticks, corporate actions where relevant, symbols, broker metadata, orders, fills, positions, and journal rows.
- Q3.2 Record source/provider, venue, timezone, timestamp semantics, ingestion time, revision, missingness, and integrity hashes.
- Q3.3 Define deterministic normalization and deduplication; never silently coerce invalid or ambiguous records.
- Q3.4 Audit look-ahead, survivorship, selection bias, data leakage, timezone/session errors, symbol survivorship, and train/validation/OOS overlap.
- Q3.5 Reconcile broker statements/deals against orders, fills, positions, and journal. Unattributed or unresolved records remain explicitly unresolved.
- Q3.6 Rebuild strategy attribution from reliable identifiers; do not infer identity from weak defaults or magic numbers alone.
- Q3.7 Make every evidence artifact reproducible from a versioned dataset, code commit, config, seed, and command.
- Q3.8 Add schema migration, backup, restore, retention, and corruption-recovery procedures.

**Deliverables:** data dictionary, lineage manifest, journal reconciliation report, evidence schema specification, reproducibility manifest, and recovery test.

**Exit criteria:** no material unexplained journal discrepancy; no strategy metric built from unresolved or unattributed rows; evidence can be regenerated.

### Gate Q4 — Quant research and independent validation

- Q4.1 Inventory every strategy family and distinguish registered, callable, measured, validated, admitted, disabled, and retired.
- Q4.2 Establish a hypothesis registry and experiment protocol to reduce duplicate/selection-biased strategy discovery.
- Q4.3 Standardize backtest assumptions: spread, commission, slippage, swaps/funding, market impact, latency, rejected orders, lot/contract rules, and execution constraints.
- Q4.4 Validate walk-forward split logic, purge/embargo, refit per fold, leakage controls, benchmark selection, and out-of-sample isolation.
- Q4.5 Report gross/net PF, trade count, expectancy, drawdown, Sharpe/Sortino, DSR, PBO, turnover, exposure, capacity, tail risk, and regime stability with uncertainty and limitations.
- Q4.6 Use multiple-testing controls and retain failed experiments; never select only successful runs.
- Q4.7 Perform independent reproduction/review by a validator who did not author the strategy.
- Q4.8 Run paper/shadow validation with live market data but no order authority, then demo validation with strict account isolation.
- Q4.9 Strategy admission requires the existing v2 evidence rules, unique evidence lineage, registry identity, human research review, risk veto clearance, and owner authorization.
- Q4.10 Revalidate after material code, data, broker, cost, or market-regime changes; evidence freshness alone does not establish stability.

**Exit criteria:** strategy-by-strategy evidence dossier, reproducible OOS results, independent review, explicit limitations, and human admission decision. PF/trade thresholds are necessary floors, never a standalone proof of alpha.

### Gate Q5 — System architecture and product definition

- Q5.1 Separate research platform, execution infrastructure, operator console, and potential commercial products into explicit bounded contexts.
- Q5.2 Define system-of-record ownership for strategies, experiments, evidence, permission, risk, orders, fills, positions, journal, and audit events.
- Q5.3 Define stable API/event schemas and compatibility/versioning rules.
- Q5.4 Define agent roles, tools, permissions, budgets, task boundaries, memory/state, observability, and human escalation.
- Q5.5 Keep strategy generation separate from independent risk authority and capital approval.
- Q5.6 Define the first real user/customer problem and validate it before building a broad commercial SaaS surface.
- Q5.7 Identify what remains internal proprietary infrastructure versus what may become a product.
- Q5.8 Define product success metrics, support burden, security/privacy posture, and sustainable unit economics.

**Exit criteria:** approved context map, interface contracts, agent permission matrix, product thesis, MVP boundary, and explicit non-goals.

### Gate Q6 — Rust reconstruction readiness

Rust is a selective engineering decision, not a branding milestone.

- Q6.1 Recompute inventory and LOC from the exact baseline commit; reconcile the contradictory R0 reports.
- Q6.2 Benchmark real bottlenecks and identify whether Python overhead is material versus data, network, broker, or algorithmic costs.
- Q6.3 Classify every module: Rust candidate, Python keep, TypeScript keep, external adapter, retire only with proof, or undecided.
- Q6.4 Specify behavior contracts and deterministic replay fixtures before porting.
- Q6.5 Define workspace/crate boundaries, numeric types/precision, error model, concurrency, state persistence, IPC/FFI, observability, and deployment.
- Q6.6 Define Python↔Rust compatibility, version negotiation, rollback, and mixed-runtime operations.
- Q6.7 Verify Rust toolchain, CI, dependency/license policy, reproducible builds, SBOM, and vulnerability scanning.
- Q6.8 Benchmark baseline and acceptance thresholds for latency, throughput, memory, and numerical parity.

**Exit criteria:** approved port/keep matrix, reproducible baseline, behavior contracts, benchmark case, and rollback plan. No Rust port starts before this gate.

### Gate Q7 — Incremental implementation and parity

Recommended candidate order, subject to Q6 evidence:
1. Shared domain types and numerical primitives.
2. Deterministic feature/factor computation.
3. Backtest and simulation kernels.
4. Strategy lifecycle components.
5. Risk evaluation only after safety contract and independent review.
6. Execution components only after Q2 and broker contract verification.
7. Portfolio/allocation kernels.
8. API or orchestration only where measured benefits justify migration.

For each unit: baseline → contract → implementation → parity/replay → property/negative tests → benchmark → security review → staged rollout → rollback verification.

**Exit criteria:** parity evidence and measurable benefit for each migrated unit. No feature deletion, silent fallback, or wholesale lift. Python remains available until a complete replacement passes.

### Gate Q8 — Operational readiness (non-live first)

- Q8.1 Reproducible clean-clone setup and one-command local bootstrap.
- Q8.2 Environment separation for development, test, paper, demo, and live.
- Q8.3 Secrets management, least privilege, key rotation, dependency scanning, and threat model.
- Q8.4 Metrics, structured logs, traces, alert routing, incident severity, and operator runbooks.
- Q8.5 Backup/restore, disaster recovery, database migration, and recovery-time objectives.
- Q8.6 Deployment/rollback, health checks, service supervision, and scheduler leadership.
- Q8.7 Paper/shadow soak test with incident injection and no capital authority.
- Q8.8 Dashboard and native UI must consume real API data; null, stale, loading, unavailable, and error states must remain distinct.

**Exit criteria:** operational acceptance review, successful recovery drills, complete runbooks, and no critical/high unresolved safety/security defects. Still not live authorization.

### Gate Q9 — Business, legal, and capital readiness

- Q9.1 Validate the first product and revenue model through real user discovery or pilots.
- Q9.2 Assess Indonesian legal entity, KBLI, tax, IP assignment, data licensing, and contractual structure with qualified local professionals.
- Q9.3 Obtain jurisdiction-specific legal advice before managing, pooling, advising, marketing, or soliciting third-party investment capital.
- Q9.4 Separate company treasury, proprietary trading capital, customer funds, and operating expenses.
- Q9.5 Define governance, conflict-of-interest controls, model risk management, investment decision records, and independent oversight.
- Q9.6 Prepare a data room only from reproducible, approved, non-misleading evidence.
- Q9.7 Strategic partnerships and infrastructure credits precede speculative fundraising assumptions.
- Q9.8 No investor materials may claim returns, alpha, AUM, production readiness, or regulatory status that cannot be substantiated.

**Exit criteria:** validated product thesis, reviewed legal structure, documented governance, transparent financial model, and evidence-backed partner/investor materials.

## 37.4 Cross-cutting engineering requirements

These apply to every gate and every agent:

- **Security:** threat model, secrets scanning, dependency/SBOM review, least privilege, authn/authz, tenant/data isolation if applicable, secure update and supply chain.
- **Reliability:** idempotency, bounded retries, timeouts, circuit breakers, backpressure, process leadership, graceful shutdown, recovery, and no duplicate schedulers.
- **Observability:** correlation IDs across signal/order/fill/journal; structured event trail; actionable alerts; metrics tied to actual runtime state.
- **Testing:** unit, integration, contract, property, replay, negative-control, fault-injection, and end-to-end tests. Test the real path, not source-text presence.
- **Performance:** profile first; optimize measured bottlenecks; publish before/after reproducible benchmarks.
- **Documentation:** update behavior docs in the same change; label claims by evidence status; keep generated truth generated.
- **Licensing:** verify exact upstream license and file provenance before adopting external code; do not assume a repository's license covers every file or dependency.
- **Human authority:** strategy admission, risk-policy changes, kill-switch reset at systemic levels, account authorization, capital allocation, and third-party capital activity remain explicit human decisions.

## 37.5 Required audit artifacts

Create or update the following only after the relevant audit evidence exists. These are deliverables, not a request to create empty placeholder files:

- Repository baseline and worktree preservation manifest.
- QNA capability and feature matrix.
- Runtime topology and architecture/context map.
- End-to-end order-path and bypass register.
- Risk/permission/account/kill-switch verification report.
- Data dictionary, lineage, and journal reconciliation report.
- Strategy inventory and quantitative evidence matrix.
- Independent validation and reproducibility report.
- API/event contract inventory.
- Agent/tool permission and autonomy-boundary matrix.
- Security, dependency, license, and threat-model report.
- Reliability, observability, backup, and recovery assessment.
- Python/Rust port/keep matrix and performance benchmark.
- Product thesis, MVP boundary, customer discovery, and business model.
- Consolidated risk register with severity, evidence, owner, dependency, mitigation, and acceptance test.

## 37.6 Global stop conditions

Stop the affected workstream and mark it blocked when:
- The baseline or source snapshot cannot be identified.
- Evidence is missing, stale, contradictory, or irreproducible.
- A safety gate is unreachable, bypassable, or lacks a negative control.
- A test can touch a live/funded account or mutate production state.
- The proposed change destroys or overwrites pre-existing work.
- The task has no owner, write scope, dependency resolution, or acceptance command.
- A Rust port lacks a Python behavior oracle or rollback route.
- A commercial or capital activity lacks legal/authority review.

A blocked status is an honest outcome, not a failure to make progress.

# 38. OMP Planning Handoff — required before implementation

OMP is currently in the planning stage. Its next deliverable is a reconciled plan, not a broad code implementation.

1. Read this amendment and the rewritten `AGENTS.md`.
2. Reconcile §§0–36 with §37; mark historical claims and superseded execution ordering clearly.
3. Reconcile every workstream in §37 into `plan/qna_plan.json` as tasks with stable IDs, dependencies, owner/pod, context, checklist commands, expected outputs, acceptance, negative controls, write scope, and evidence paths.
4. Add explicit gates Q0–Q9 and ensure the machine DAG represents cross-wave dependencies without cycles.
5. Reconcile the current task statuses against actual evidence. A task with missing evidence must remain blocked or be re-run; never infer done from an old narrative.
6. Do not use `TRUTH.md` as generic completion evidence for unrelated tasks. Each task must point to its own artifact/log/test result; generated truth may supplement it.
7. Resolve contradictions in `README.md`, `STATUS_INDEX.md`, `CHANGELOG.md`, `docs/AUTHORITY.md`, `docs/GAPS.md`, `docs/SHIP_REVIEW.md`, and relevant active Markdown. Do not mass-edit archives or generated files.
8. Keep the existing dirty worktree and all untracked files intact. Do not run destructive cleanup.
9. Run `python plan/plan_lint.py` and any schema validation after the task DAG is reconciled. Record actual output and fix plan defects before implementation.
10. Present the reconciled DAG, critical path, parallelizable tasks, owner map, blocked decisions, and audit deliverable map for founder review.

**Implementation start gate:** no broad implementation, repo tidy-up, external-repo adoption, Rust port, dashboard rebuild, or trading-state change begins until Q0–Q2 scope, task graph, write scopes, and acceptance criteria have been reviewed and approved. Narrow read-only audit and non-destructive evidence collection may continue.

**Priority order:** Q0 preservation → Q1 runtime/source audit → Q2 money-path safety → Q3 data/evidence integrity → Q4 quantitative validation → Q5 architecture/product boundary → Q6 Rust readiness → Q7 selective porting → Q8 operational readiness → Q9 business/legal/capital readiness.

**The objective is not to maximize file count, strategy count, agent count, or code volume. The objective is to build a coherent, reproducible, safe, measurable quantitative system whose capabilities are proven before authority or capital is expanded.**

# 39. OMP-Only Execution and W→Q Reconciliation — 2026-11-25

## 39.1 Single executor

OMP is the sole planner and executor. There is no separate implementation agent,
no second writer, and no active OpenCode contract. Historical prompts under
`docs/archive/` are provenance only; `plan/agent_prompts/*.md` are not present
and must not be referenced as live paths.

Authority order remains: `TRUTH.md` (generated measurements) → `CANONICAL.md`
(policy) → `AGENTS.md` (engineering) → defect registers → this plan (intent).
A plan is not evidence.

## 39.2 Current plan of record

- Executable ledger: `plan/qna_plan.json` (191 tasks, 36 waves, 175 done; measured 2026-12-02 by `plan_lint.py`).
- Gate runner: `scripts/verify_q_gate.py`.
- Ledger validator: `plan/plan_lint.py`.
- Q gates are first-class tasks `Q0.1`–`Q9.3`; a wave is not done because a
  narrative says so, only when its gate command exits 0 and every done task has
  an existing evidence file containing a `## Gate evidence` block.
- The 2026-11-28 ledger rebuild silently dropped all 38 Q tasks; they were
  restored on 2026-11-29 and all ten gates were executed. Verdicts recorded in
  `meta.q_gate_status` and `plan/reports/q_gates/_gate_Q*_2026-11-29.log`:
  Q0/Q1/Q2/Q3/Q5 PASS; Q4 FAIL (Q4.5 independent reviewer, O10); Q6 FAIL (Q6.3
  O9/CI-SBOM; Q6.2 matrix closed 2026-12-04); Q7 FAIL (needs Q6.3); Q8 FAIL (soak withdrawn,
  `Q8.3` reopened); Q9 PASS with Q9.1–Q9.3 deferred as not applicable to the
  personal-use deployment (AGENTS §8.2). **Q10 PASS (2026-11-30; MT5X execution
  gateway integration, Q10.1–Q10.5).** `meta.q_gate_reconciled` stays **false**
  until every gate exits 0.

## 39.3 W→Q reconciliation

Legacy W/R/G tasks are implementation workstreams. They are **not** dependencies
of Q tasks, and a blocked W task does not block a Q audit task. Q waves audit the
current repository, not the historical W checklist.

| Legacy wave | Scope | Q coverage |
|-------------|-------|------------|
| W0 | baseline | Q0 (identity, backup, worktree) |
| W1 | runtime/source inventory | Q1 |
| W1b | docs/plan reconciliation | Q0/Q5 |
| W2A | signals/backtest/strategies | Q4 |
| W2B | data integrity | Q3 |
| W2C | OOS evidence | Q4 |
| W2b | risk/execution/portfolio | Q2 |
| W3D | risk/portfolio depth | Q2/Q4 |
| W3E | agents/LLM | Q5 |
| W4 | dashboard/API | Q5/Q8 |
| W5 | deployment/operations | Q8 |
| W9 | product validation | Q9 |
| W10 | self-evolution/council | Q9 (blocked; no artifacts) |
| W11 | state recovery | Q0 |
| W12 | documentation | Q5 |
| W13 | strategy promotion | Q4/Q9 |
| W14 | monetization | Q9 |
| W15 | catalogue/feature integration | Q1/Q5 |
| W22 | full-audit P1 remediation (P1-09/10/11/14/17) | G22; evidence `plan/reports/W22_AUDIT_REMEDIATION.md` |
| W23 | post-W22 P1 remediation (P1-08/12/15/16/20/21) | G23; evidence `plan/reports/AUDIT_DELTA_2026-12-02.md`, `plan/reports/P1_20_P1_21_OPS_2026-12-02.md` |

W22 and W23 are audit-remediation waves gated by G22/G23; they are not Q
gates, so their rows record the wave gate id and evidence instead of Q
coverage.

## 39.4 Non-negotiables preserved

- Capital remains **NO-GO**. No live broker, funded account, credential, order,
  permission change, risk-limit change, or kill-switch reset is authorized by
  this plan or by any Q gate.
- Pre-existing worktree changes are user work and are preserved. No destructive
  cleanup.
- Missing, stale, or unverifiable evidence is `blocked`, never `done`.
- Independent review (O10), Rust toolchain (O9), product/MVP approval (O6),
  legal counsel (O7), and governance/capital authorization (O8) are founder
  decisions and remain open.

see also: `docs/archive/archive/consolidated-2026-11-26/QNA Prompt-1.md` (the former
`docs/plan_02/` path no longer exists; consolidated 2026-11-26)

# 40. Founder Amendment — Direct Execution and Personal Proprietary Mission (2026-11-26)

## 40.1 Executor authority

**Superseded 2026-11-30 by AGENTS.md §15.** OMP is again the sole planner and executor; the ChatGPT/Desktop Commander assignment below is historical and not active. Retained as provenance.

This section supersedes §39's OMP-only executor assignment for the current mandate. The founder has authorized ChatGPT to directly plan and execute QNA engineering work through the connected repository tooling. OMP is not authorized to write or plan QNA unless the founder explicitly reauthorizes it. No subagents or concurrent implementation writers are permitted.

ChatGPT owns repository inspection, implementation, tests, documentation, evidence, and the worklog while the authorized connection is available. The founder remains the final authority for capital, broker/account access, live deployment, strategy admission, trading permissions, risk-policy changes, kill-switch reset, and commit/push approval. Historical OMP work and logs remain provenance and are not erased.

## 40.2 Mission boundary

QNA is a personal, proprietary autonomous quantitative intelligence and investment system. The operating loop is market intelligence → research and experiment → strategy validation → portfolio and risk management → authorized broker execution → fill/journal reconciliation → monitoring and bounded self-improvement.

SaaS, external clients, third-party AUM, fundraising, and commercialization are not current objectives. Do not let these scopes displace the engineering required for the founder's own operating system.

## 40.3 Execution principle

Audit is not the deliverable. Each audit must produce a concrete implementation, a verified no-change disposition, or a precisely evidenced blocker. Use the existing Unified Master Plan and plan/qna_plan.json; do not create a competing master plan. Preserve all pre-existing user changes and untracked data. Back up authoritative/generated files before regeneration.

No order may bypass ExecutionManager, pre-trade permission and risk controls, kill-switch checks, broker fill confirmation, and journal reconciliation. A missing or rejected fill is not a trade. Self-improvement cannot grant permissions, relax risk limits, or promote a strategy.

No live trading, capital movement, account access, risk-policy changes, permission changes, kill-switch reset, destructive cleanup, or commit/push is authorized by this amendment. These remain explicit founder decisions.

---
## 41. P1 Execution-Control Governance Amendment (2026-11-27; re-established 2026-11-28)

**Recovery notice.** The working-tree copy of this document was truncated to 0 bytes at `2026-11-28T00:39:12+07`. Cause is not proven: `omp.exe` processes (PIDs 15996, 5708, 1172) were alive concurrently, and `plan/qna_plan.json` (mtime 00:36:34) gained tasks `T17.1`/`T17.2` in the same window. Recovery used `plan/reports/backups/plan_consolidation_2026-11-26/UNIFIED_MASTER_PLAN.md.bak` (1205 lines, sha256 `6179545e8affec125c38d545b16b2d2f5c21e449e66be5a4e80b2e885e802818`), byte-identical to `plan/reports/backups/2026-11-26_pre_assistant_execution/UNIFIED_MASTER_PLAN_pre_assistant_amendment.md`. That backup ends at §40.3, so the former §41 was **not** recoverable verbatim. This section re-establishes the amendment from the code and tests that are its authoritative evidence; it is not a claim of verbatim restoration.

### 41.1 P1.1 — Account authorization bypass in order construction
Defect: `quant_nanggroe/engine/execution/builder.py` could construct an order for an account absent from, or marked non-tradable in, the account ledger.
Fix: order construction requires a ledger entry with `tradable=True`; a missing or non-tradable entry raises `RuntimeError` before any broker object is wired.
Evidence: `tests/test_builder_multiterminal.py` (7 passed). Negative control: missing ledger entry → `RuntimeError`.

### 41.2 P1.2 — Position-modification bypass
Defect: stop-loss / take-profit modification reached the broker adapter without a risk decision, so a stop could be widened into unlimited loss.
Fix: `_is_risk_increasing_stop_modification` (`quant_nanggroe/api/routes/brokers.py:86`) classifies the edit; risk-increasing edits are routed through `RiskManager.can_modify_position` (`quant_nanggroe/engine/risk/manager.py:1049`). A missing risk manager yields 503; an unknown position yields 409.
Evidence: `tests/test_broker_modify_risk_gate.py` (7 passed). Negative control: widen-stop without risk manager → 503.

### 41.3 P1.3 — Kill-switch persistence
Defect: kill-switch state was not durably persisted, so a restart could silently clear a halt.
Fix: `data/kill_switch_state.json` schema `version: 2` with a `global` slice, current state `inactive` and `current_level: "none"`, established 2026-11-27. Corrupt or unreadable state fails closed; `scripts/verify_truth.py` reads the v2 slice.
Evidence: `tests/test_kill_switch_persistence.py` (5 passed). Negative control: corrupt file → fail closed, not "inactive".

### 41.4 P1.4 — State-snapshot generator reliability
Defect: `scripts/generate_state_snapshot.py` used a fixed short timeout for subprocess gates, so a slow `verify_truth` produced a false failure, and it derived the capital verdict as `UNKNOWN` instead of the canonical `NO-GO`.
Fix: `run_cmd` takes a timeout parameter; `verify_truth` is invoked with 300 s, `plan_lint` with 180 s; the capital verdict is read from `TRUTH.md`.
Evidence: `tests/test_state_snapshot_generator.py`. `STATE.md` states the canonical NO-GO verdict.

### 41.5 P1.5 — Ledger-write protection in tests
`tests/conftest.py::_protect_real_account_ledger` prevents the test suite from mutating the real `quant_nanggroe/data/account_ledger.json`.

### 41.6 Preservation rule
No order may bypass ExecutionManager, pre-trade permission and risk controls, kill-switch checks, broker fill confirmation, and journal reconciliation. A missing or rejected fill is not a trade. Self-improvement cannot grant permissions, relax risk limits, or promote a strategy. No live trading, capital movement, account access, risk-policy change, permission change, kill-switch reset, destructive cleanup, or commit/push is authorized by this amendment; these remain explicit founder decisions.

### 41.7 Concurrent-writer incident record
Recorded additively, without rewriting §39/§40 or any prior history:

- `2026-11-28T00:36:34` — `plan/qna_plan.json` gained `T17.1` and `T17.2` (machine inventory of 96 registered classes). Task count 163 → 165.
- `2026-11-28T00:39:12` — `plan/UNIFIED_MASTER_PLAN.md` observed at 0 bytes.
- `2026-11-28T01:07` — restored from backup; §41 re-established as above.

**Filesystem context (added 01:42):** root volume `C:\` reached 100% capacity (0 bytes free) around this window (df at 01:34: 118G/118G, 514M free after mitigation). ENOSPC can truncate on open — the 0-byte plan and the 0-byte `plan/reports/BATCH0_STRATEGY_INVENTORY.md` at 01:30:56 are both consistent with writes issued while the volume was full, not necessarily with a hostile writer. The concurrent process remains real (independent deliverables at 01:03–01:15), but the *mechanism* of both truncations is now attributed primarily to filesystem saturation. Mitigation applied: removed duplicated `@next/swc-win32-x64-msvc` compiler binary (106 MB, sha-verified copy) from `dashboard/node_modules` (rebuildable via `npm rebuild @next/swc-win32-x64-msvc`), removed `.tmp_pytest/` (21 MB). 550 MB headroom as of 01:34. Follow-up: add an ENOSPC negative-control test before any file mutation in automation (T18.2-adjacent, registered below).

Per §14 (historical; superseded 2026-11-30 by AGENTS §15) the founder reserved technical execution to the direct ChatGPT session. Any concurrent writer is therefore a governance conflict to be resolved by the founder, not by this document. Preserve all such work; do not revert it.

## 42. QNA Strategy Research Blueprint — Batch 0 results (2026-11-28)

Executed per docs/QNA_Stategies.md §11 (Prompt B): source-backed inventory of every strategy class in `quant_nanggroe/engine/strategies/`.

**Results (verified from disk):**
- 153 `@StrategyRegistry.register`-decorated classes total: 97 live, 56 archive (`archive_*` prefix; opt-in via `QNA_ALLOW_ARCHIVE=1`; excluded from live registry by default).
- Runtime live registry: 96 names; public `list_strategies()` exposes 94 (`kronos`, `kronos_ensemble` fail-closed).
- `ml/strategies.py`'s `XGBoostAlphaMLStrategy` (`xgboost_alpha_ml`) is decorated but never imported by `strategies/__init__.py` — registry loading gap (T18.3).
- No registry `name` collisions; duplicate class name `ICTStrategy` with distinct registry names (`ict_ote` in `ict.py`, `ict_strategy` in `ict_strategy.py`) — import-collision hazard (T18.8).
- Zero strategies place orders or touch a broker; all signal-only. **Order-path trace (file:line, verified 2026-11-28):** `api/routes/brokers.py:209-212` routes via `ExecutionManager`, not raw `exchange.place_order`; `engine/agentic/autonomous.py:2967` and `:1541` call `ExecutionManager.execute_order`; `engine/execution/manager.py:390 execute_order` enforces position-conflict mandate (:599-640), kill switch fail-closed (:655-680), RiskManager-mandatory constitutional gate (:709-721 — no attached RiskManager → block); `engine/execution/order_gateway.py:190 send_order_request` wraps `enforce_trading_permission` (:89-116) for hedge-fund paths (`hedge_fund/execution/orders.py:206`, `hedge_fund/multipair.py:237`, `hedge_fund/portfolio/main.py:463,476`); terminal edge gate re-enforced per adapter immediately before `order_send`: `exchange/mt5_broker.py:674→680`, `connectors/mt5_broker.py:626→664`, `exchange/ccxt_broker.py:467`, `exchange/alpaca_broker.py:591`, `exchange/ibkr_broker.py:478`, `exchange/exness_broker.py:498 (place_order)`. Known gaps (recorded, not blocking Batch 0): `exchange/factory.py:699 create_rest_client` returns clients whose `place_order` (`exchange/clients/base_rest_client.py:244`) has **no** permission/kill-switch gate — `factory.py:41/725` and `api/routes/brokers.py:385` (ExchangeFactory MT5 path only) are the sole importers, none wiring REST-client order flow, so it is a latent, unwired surface; the System B REST clients are also **type-broken and non-functional**: `bitget_client.py:42,48` reads `config.options` which `RestClientConfig` does not define (`AttributeError` at init), `_now_ms` is called (`bitget_client.py:77`, `bitfinex_client.py:76`, `kucoin_client.py:87`) but defined nowhere, and `_request` does Binance-style signing with no POST body — Bitget HMAC path incompatible; no consumers, no tests. Remediation candidate: fix fully with tests or deprecate; do not wire any order flow through it (fail-closed); `StrategyRegistry.create_all(lifecycle=None)` (`registry.py:548`) applies the runtime-ACTIVE filter only when the caller passes a lifecycle manager — `engine/agentic/adapters.py:590` calls it without one, so KILLED/ARCHIVED runtime states are not filtered there (admission-ledger RETIRED still enforced). Compounding defect: `adapters.py:596` slices the returned **dict** (`strategies[:20]`) — `TypeError` swallowed by the outer `except`, silently disabling the whole TradingAdapter whenever any strategies are registered; remediation candidate: pass a lifecycle manager and iterate `strategies.values()`, with a negative test on a non-ACTIVE strategy; `close_position`/`cancel_order` in `exchange/mt5_broker.py` (:722, :884) intentionally skip the gate (risk-reducing).

**Verified defects → T18.1–T18.10 (wave W18, gate G18).** G18 is registered at wave level in `plan/qna_plan.json` → `waves[W18].gate` (pytest acceptance command + negative control `test_malicious_gene_excluded`, evidence `plan/reports/W18_WAVE_GATE.md`); it is not a task id, which is why task-id-only checks miss it. Gate spec exists; the gate has **not yet run** — T18.1–T18.10 are all pending and the evidence file does not exist yet. An interim note in this section that retracted the gate was itself wrong and is corrected here.
- `dhaher_system.py`: `iloc[i+1]` lookahead/label leakage; dead exit helpers referencing unset attrs (T18.1).
- `gene_loader.py`: `importlib exec_module` on arbitrary `.py` from `data/genes`, no sandbox, wired into MUE-X loop (`autonomous.py`) — code-execution surface (T18.2).
- `agentic/adapters.py:590,596` (T18.9): `create_all()` called without lifecycle arg (runtime KILLED/ARCHIVED unfiltered) AND the returned **dict** is sliced (`strategies[:20]`) → TypeError swallowed by outer `except`, silently disabling the whole TradingAdapter (T18.9).
- System B REST clients (T18.10): `factory.py:699 create_rest_client` → `base_rest_client.py:244 place_order` ungated; `bitget_client.py:42,48` reads nonexistent `config.options` (AttributeError at init); `_now_ms` called but undefined (bitget:77, bitfinex:76, kucoin:87); Binance-style signing, no POST body. Zero consumers; fix-or-deprecate, fail-closed.
- `crypto_funding.py`: mislabeled — price momentum only, no funding data (T18.4).
- `cot_strategy.py`: silent swallow of COT provider failures → `HOLD`; hardcoded 'ES' (T18.5).
- Near-duplicates: `fibonacci_fan`/`fibonacci_retracement`, `dxy_momentum`/`em_carry` (T18.6).
- Missing per-strategy tests; `required_indicators` set on 10 strategies (T18.7).
- `ICTStrategy` class-name collision (T18.8).

**Artifacts:**
- `plan/reports/BATCH0_STRATEGY_INVENTORY.md` — full findings + recommended tasks
- `plan/inventory/strategy_inventory.json` — 153 AST-derived records
- `plan/inventory/strategy_inventory.csv` — flattened

Registry is discovery only — not admission. Nothing admitted; capital NO-GO.


## 43. External audit reconciliation — 2026-11-28 comprehensive audit (2026-11-28)

The attached comprehensive audit was weighed claim-by-claim against disk and git evidence before any action.

**Confirmed P1 findings → registered as new wave W19 in `plan/qna_plan.json` (gate G19, spec registered, not yet run; T19.1–T19.5 pending):**
- `verify_truth.py:503/507` counts `@StrategyRegistry.register` by regex against source text (inflates live 97→103 etc.); `:544–555` hardcodes `origin/master..master` although the current branch is `reconstruct_rust` (T19.1). Independent AST scan: 97 live classes / 96 live files, 56 archive / 56 archive files, 153 total.
- Live journal `quant_nanggroe/data/qna_trade_journal.db` (145 trades): the `account_login` column **does exist** (`journal_sync.py:248`, backfill at `:295–298`, index `idx_trades_account`) — the audit's "NO account_login column" claim is **stale/wrong**. The real defect holds: **all 145 rows are `account_login=0`** (`select distinct account_login` → `[(0,)]`), because `journal_sync.py:785` hardcodes `sync_account_login = 0` for the daemon path (pre-fetched deal batches carry no account info). `ticket INTEGER UNIQUE` at `:217` is global, not scoped to `(broker_id, account_login, ticket)`, so the same broker ticket from two accounts collides; duplicate detection is `WHERE ticket = ?` (T19.2).
- `execute_order` calculates risk metrics from the default risk manager before broker routing resolves the actual account, so previously calculated metrics may be applied to the wrong account's risk state; copytrade path uses default risk manager/kill switch with zero balance and zero PnL (real RiskManager vetoes zero balance → fail-closed, no production callsite) (T19.3).
- `_journal_close_fill` computes PnL as `(Exit-Entry)*Quantity` with no contract size, commissions, swap, or broker-native realized profit; journal-derived performance must not feed strategy admission or capital allocation (T19.4).
- Connectivity Guardian `/health` returns HTTP 200 without verifying heartbeat freshness (~24 min stale at last inspection) or API/dashboard endpoint availability (ports 8000/3000 no listener) (T19.5).

**Confirmed, recorded, out of W19 scope — registered as new wave W20 (gate G20, spec registered, not yet run; T20.1–T20.2 pending):**
- `gene_loader.py:30` calls `spec.loader.exec_module(mod)` on every `data/genes/*.py`, executing arbitrary code with no sandbox; discovered classes matching `*Gene`/`*Strategy` are registered as strategies via `autonomous.py:823–830`. `data/genes/` does not exist yet, so the path is currently inert — but the loader is live and will execute anything placed there (T20.1). Negative control: `tests/test_gene_loader_sandbox.py::test_malicious_gene_excluded`.
- `execute_order_copytrade` (`manager.py:1044+`) calls `check_auto_activate(daily_pnl_pct=0.0, weekly_pnl_pct=0.0, max_drawdown_pct=0.0, volatility_pct=0.0)` and `check_trade(account_balance=0.0, …)`, so kill-switch auto-activation can never trigger from real PnL and the risk check sees a zero balance; `tests/test_copytrade.py` has 3 tests, all with `AsyncMock`/`MagicMock` brokers and a patched `KillSwitch` (T20.2). Negative control: `tests/test_copytrade_account_controls.py::test_zero_balance_veto_blocks_broadcast`.
- Deliberately **not** duplicated as tasks: journal identity (T19.2), PnL reconciliation (T19.4), `verify_truth.py` (T19.1), guardian (T19.5), account risk ordering (T19.3) already carry these defects.

**Confirmed, recorded, not registered as tasks (no defect owner this session):**
- `gitleaks.exe` is a 9-byte stub (`"Not Found"`); invalid.
- `data/trading_permission.json`: `strategies: {}` empty while `notes` claim "2 strategies admitted (momentum, momentum_breakout_strategy)" — misleading note; permission map itself correctly BLOCKED, which is the safer behavior.
- `git diff --check` exits 2 at `scripts/debug_smc_signal.py:56` (trailing blank line) — pre-existing working-tree state; this session did not reformat or otherwise touch pre-existing modifications (AGENTS §3/§9).

**Claims found conflicting or stale → not acted on:**
- Audit reports TRUTH.md "regenerated at 01:06:49 WIB" — disk mtime is 2026-11-28 01:51 local (the §9-compliant revert to committed HEAD); `--check` exits 1 STALE (run 03:04 local, captured verbatim in ADVISOR.md).
- Audit cites previous baseline `9ecd84bd` — current HEAD is `9d196bbe90754aed8513d2b7043170de78003653` (branch `reconstruct_rust`).
- Audit asserts OMP session lease must resume execution — contradicts AGENTS §14 founder amendment (2026-11-26), under which ChatGPT is the direct executor and OMP is not authorized to write or plan QNA during this mandate. Flagged to founder; not obeyed.
- Audit inventory paths (`data/strategy_inventory.json`, 96 records with `family`) differ from the Batch 0 inventory (`plan/inventory/strategy_inventory.json`, 153 records without `family`) — two divergent artifacts; neither reconciled; treat both as discovery catalogues.

**Ledger state after this reconciliation (founder decisions: re-register W18; register P1 gaps now):**
- `plan/qna_plan.json`: **127 tasks**, waves `… W15, W18, W19, W20`. W18 restored with T18.1–T18.10 and gate G18; W19 unchanged (T19.1–T19.5, gate G19); W20 new (T20.1–T20.2, gate G20).
  - **Superseded 2026-11-29:** the same rebuild had also dropped all 38 `Q*` tasks. They are restored; the ledger then held **165 tasks / 31 waves** and `plan_lint.py` exited 0 (**0 errors**, 5 pre-existing T19.x warnings). **Superseded again 2026-12-01:** the ledger now holds **179 tasks / 34 waves / 150 done** (Q10 wave added). Per-gate verdicts are in §39.2 and `meta.q_gate_status`.
- **Every gate test file is absent** — `tests/test_dhaher_lookahead.py`, `test_gene_loader_sandbox.py`, `test_cot_failure.py`, `test_required_indicators.py`, `test_trading_adapter_lifecycle.py`, `test_rest_client_order_gating.py`, `test_journal_account_identity.py`, `test_copytrade_account_controls.py`, `test_verify_truth.py`, `test_pnl_broker_reconciliation.py` all MISSING (verified). G18/G19/G20 are specifications, **not run results**; no gate may be claimed green until its task set creates those files and the command is executed with output captured at the evidence path.
  - **Superseded 2026-11-29:** 9 of the 10 now exist as working-tree files; only `tests/test_cot_failure.py` is still missing. G18/G19/G20 remain specifications until their gate commands are actually run.
- T18.1–T18.10 and T19.1–T19.5 deps were set to `[]`: their original prerequisite `T17.1` does not exist in the current ledger (lost with the W17/W18 state — see `plan/reports/INCIDENT_W18_LEDGER_LOSS.md`). Restore the dependency when W17 is re-registered.
- `plan_lint.py`: exit 1, **757 errors / 5 warnings** — all errors in legacy waves T0–T15/G2/G3 (missing `owner`/`priority`/`inputs`/`updated_at`, `done_evidence` strings that are not file paths). **Zero errors in T18.*, T19.*, T20.*** — verified by `awk '/^  ERROR/{print $2}' | sed 's/\..*//' | uniq -c`. The failure predates this session's registrations and reproduces on pure HEAD content (110 tasks).
- `q_gate_reconciled = false` in meta.

Registry is discovery only — not admission. Nothing admitted; capital NO-GO. No commits made; nothing pushed.

## 44. Strategy Research Blueprint integration — single plan of record (2026-11-30)

`docs/qna_strategy_research_implementation_blueprint.md` is now integrated under the single-plan rule (§8.1): it remains a **research catalogue and protocol source**, not a competing roadmap. All executable work derived from it is registered as wave **W21** in `plan/qna_plan.json` (T21.1–T21.5, gate G21). Batch disposition (every batch → task or explicit non-goal) is recorded in `plan/reports/W21_BLUEPRINT_BACKLOG.md`; §44.3 adds today's runtime wiring status.

### 44.1 Disposition of blueprint sections

| Blueprint section | Disposition |
|---|---|
| §0–§2 Executive decision, scope, repo reconnaissance | Catalogue context. No separate execution authority. |
| §3 Strategy catalogue (incl. §3.9/§3.10, 200 rare primitives) | Discovery inventory only. **Non-goal:** no bulk implementation of primitives. Triage (evidence tier + routing per entry) is folded into **T21.1** and recorded in `plan/reports/W21_BLUEPRINT_BACKLOG.md`; no separate T21 task is added for it. |
| §4 Research priorities A/B/C | Drives W21 ordering: T21.2 (data authenticity) and T21.3 (experiment contract) precede any Priority A replication. |
| §5 Architecture / signal contract | Matches existing signal-only strategy rule (memory: strategy layering). No new architecture doc; deviations must be registered as tasks. |
| §6 Data requirements + authenticity gate | **T21.2** implements the gate; synthetic/unattributed data refused fail-closed. |
| §7 Validation protocol | **T21.3** enforces the experiment contract (pre-registered hypothesis, null, full grid, OOS plan) before backtests run. |
| §8 Portfolio construction | **T21.4** pure-function constraint layer; thresholds explicit; breach reported, never clamped silently. |
| §9 Execution algorithms | Execution stays behind the sanctioned gateway; no algorithm may bypass `ExecutionManager`. Work only via Q10/MT5X scope. |
| §10 Implementation map, family pattern | **T21.5** pilots the family-module pattern on the known fibonacci duplicates (T18.6); no one-file-per-indicator additions. |
| §11 Research backlog batches 0–7 | **T21.1** maps every batch to a task or an explicit non-goal; Batch 0 results already in §42. |
| §12 Experiment contract | Source of truth for **T21.3** schema. |
| §13 Prompts A–C | Historical prompting aids; not execution contracts (per §8.1 / archived-prompt rule). |

### 44.2 Boundaries preserved

- Registry is discovery only — not admission. Nothing admitted; capital **NO-GO**.
- All blueprint-derived strategies enter the CANDIDATE lifecycle stage; promotion requires GateEvidence and independent review.
- The blueprint does not authorize live trading, broker access, or permission changes.
- `plan_lint.py` passes after W21 registration (0 errors; 8 pre-existing domain-mapping warnings).

**Artifacts:** `plan/qna_plan.json` (W21 wave, G21 gate, T21.1–T21.7), `plan/reports/W21_BLUEPRINT_BACKLOG.md`, this section. Evidence for gate runs lands at `plan/reports/W21_WAVE_GATE.md` — executed 2026-12-01, see §44.4.

### 44.3 Self-eval / self-improvement / evolution wiring status (2026-11-30)

Reachability audit of the self-evolving paths, verified against current code:

- **Evolution cycle — WIRED.** `AutonomousPipeline._run_evolution_cycle()` is called from `run()`'s fail-closed `finally` block; gated by `EvolutionScheduler.should_run` (≥20 canonical closed trades). Negative control: `tests/test_autonomous_evolution_wiring.py::test_below_floor_refuses_and_never_disables` (7 trades refused, nothing disabled) — **12/12 wiring tests pass** (`test_e_feature_surface`, `test_self_eval_wiring`, `test_autonomous_evolution_wiring`).
- **Self-improvement review — WIRED**, gated on `QNA_SELF_IMPROVE_INTERVAL_S` (default 7 days) with a lifecycle-manager prerequisite. Tune-attempt state was cwd-relative (`data/self_improvement_state.json` resolved against the daemon's working directory), which silently re-zeroed the ARCHIVE retirement clock on any non-root cwd; now anchored via `self_improvement.DEFAULT_STATE_PATH` (repo-root `data/`). The TUNE branch remains honest-but-inert: it requires a mutation source (`propose_mutation`/`mutate`) that no module exposes — reported as INSUFFICIENT_DATA, never faked. This is a **feature gap**, not a wiring bug; implementing a mutation generator needs its own gate decision.
- **Self-eval record — WIRED.** `AutonomousPipeline._run_self_eval()` now calls `engine.analytics.self_eval.record()` on a staleness gate (`QNA_SELF_EVAL_INTERVAL_S`, default 24 h) inside the same non-raising `finally` cadence. Negative controls: `tests/test_self_eval_wiring.py` — corrupt state is reported, never overwritten with fresh baselines (`test_corrupt_state_fail_closed`).
- **Known-good dishonesty fix:** `EvolutionScheduler` no longer reports "N days since last run" when no run was ever recorded; a never-run journal reports "no previous run recorded" (`test_never_run_reason_does_not_invent_history`).
- **E-feature surface route:** the doubled `/api/api/e-feature-surface` prefix is fixed at the decorator (`e_feature_surface.py:110`); `scripts/t15_catalogue_gate.py --write` regenerated the live route table (208 routes; `--check` exit 0) and its write is now atomic (temp + `os.replace`) after the ENOSPC truncation incident. `/api/e-feature-surface` remains read-only with `live_trade: False` on every row; the two admission endpoints are still designed-not-built.
- **`docs/T15_E_REPO_FEATURE_INTEGRATION.md`** regenerated; route table lists `/api/e-feature-surface` once.

### 44.4 W21 execution results (2026-12-01)

G21 command and result:

```text
.venv/Scripts/python.exe -m pytest tests/test_data_authenticity_gate.py \
  tests/test_experiment_contract.py tests/test_portfolio_constraints.py \
  tests/test_strategy_families.py tests/test_evolutionary_search.py -q
→ 47 passed in 5.81s
```

- **T21.2 — done.** `scripts/data_authenticity_gate.py`: provenance gate over
  dataset id, source, venue, timezone, timestamp convention, schema version,
  ingestion time, synthetic flag, and recorded checks. Missing/blank/invalid →
  `DENY` with a reason code; declared synthetic data is refused. 11 tests.
- **T21.3 — done.** `quant_nanggroe/research/experiment_contract.py`:
  frozen contract, SHA-256 of canonical JSON, register-once, load re-verifies
  the hash. Wired into `POST /api/backtest` (HTTP **428** without a contract)
  and `/api/backtest/tune` (`NO_EXPERIMENT_CONTRACT`, and
  `GRID_NOT_PREREGISTERED` when the requested grid exceeds the declared one).
  Deliberately not wired into `scripts/run_wf_validation.py`: bulk evidence
  regeneration would be blocked by unregistered legacy strategies; the bias
  risk enters at hypothesis/backtest submission. 10 tests.
- **T21.4 — done.** `quant_nanggroe/risk/portfolio_constraints.py`: pure
  checks for gross/net exposure, per-symbol, per-strategy, and liquidity
  participation. Breaches carry `measured` and `limit` and are never clamped.
  Missing/invalid equity → `MISSING_EQUITY`/`INVALID_EQUITY`; no configured
  limits → `NO_CONSTRAINTS`. 11 tests.
- **T21.5 — done.** `fibonacci_family.py` holds both variants; deleted
  `fibonacci_fan.py` and `fibonacci_retracement.py` only after a registry
  snapshot proved an identical 94-name set. Each variant keeps its own payload
  key (`fan_level` / `fib_level`). 6 tests.
- **T21.7 — done.** `quant_nanggroe/research/evolutionary_search.py`:
  AlphaEvolve-style search over numeric genomes with a caller-supplied fitness
  oracle. Deterministic seed, every evaluated genome retained in
  `trials` (selection-bias record), non-finite/non-numeric/raising fitness
  aborts, bounded `max_evaluations`. **Non-goal:** generating or executing
  evolved code — `GeneLoader` stays default-deny; output is a hypothesis
  candidate for the normal contract → backtest → WFO → review pipeline. 9
  tests.
- **Tidy pass:** `docs/TIDY_LOG_2026-12-01.md` records the disposition of all
  45 orphan candidates (wired / retained-latent / fixed / superseded). Nothing
  was archived or deleted on import-count grounds alone.
- **Safety finding fixed in place:** `engine/qa_server.py` fabricated P&L,
  account identity, strategy counts, and accepted `POST` as `{"status":
  "executed"}`. It is now an explicitly labelled simulation fixture server
  (`simulated: true`, `X-QNA-Simulated`, POST → `501`), covered by
  `tests/test_qa_server_simulation.py`. No launcher starts it.
- **Gate tooling:** `path_portability_gate.py` and `order_send_gate.py` now
  skip tracked-but-deleted paths instead of crashing mid-consolidation;
  `quality_gate.py` exits 0.

Boundaries: capital **NO-GO**; no strategy admitted; no risk constant changed;
`MIN_OOS_PROFIT_FACTOR=1.30` / `MIN_OOS_TRADES=200` untouched.

## 46. Orphan Wiring Sweep (2026-12-01)

Commitment for every orphan surfaced by `git status --short` on this date
(HEAD `9d196bbe`, branch `reconstruct_rust`): each orphan is either

1. **wired back** into the runtime pipeline (an import/call path from a live
   entry point, verified by test or trace), or
2. **archived** with a manifest entry in `archive/ARCHIVE_MANIFEST.md`
   (move recorded, supersession banner, retention reason), or
3. **deleted as junk** (build output, caches, empty dirs — never data,
   journals, evidence, or research artifacts without the §9 classification).

Every disposition is recorded in `docs/TIDY_LOG_2026-12-01.md` (owned by the
tidy-sweep pass; this section is the commitment, not the log). Dispositions
that need code or data moves are filed as `plan/qna_plan.json` tasks with
their own write scope and acceptance command; the sweep never runs a
destructive `git clean`/`reset` and never deletes data or evidence without a
reviewed manifest and backup (AGENTS §9).

### 46.1 Open wiring item — MUE-X strategies directory absent (Q-task)

`quant_nanggroe/hedge_fund/signals/qna_strategies.py` auto-discovers evolved
providers from `_MUE_X_DIR` (default
`quant_nanggroe/external/mue_x/genes/qna_strategies`, overridable via
`MUE_X_STRATEGIES_DIR`). **The directory does not exist in this worktree** —
`_discover_muex_providers()` returns an empty dict and logs
`MUE-X strategies dir not found: …`, so the mue_x bridge registers **0 of the
992 providers** that `signals/registry.py` advertises. The `registry.py` count
is a stale hard-coded string, not a measurement of what loaded.

- **Impact:** the signal layer silently degrades to non-MUE-X providers; no
  failure, no journal rows, no dashboard signal — a quiet zero.
- **Disposition:** open wiring item, filed as a Q-task (Q-task: restore or
  repatriate the `genes/qna_strategies` population — lost with volume D: per
  the archive history — or correct the registry count and discovery default
  to state honestly that 0 providers load). Either resolution must be
  evidenced by a discovery run showing the measured provider count and a
  negative control for the absent-directory path.
- **Until resolved:** any document citing "992 MUE-X providers" is stating a
  registry claim, not a loaded count.

### 46.2 Strategy-source document of record

`docs/qna_strategy_research_implementation_blueprint.md` (v1.2) is the
**strategy-source catalogue and research protocol** for all strategy work; it
is integrated under the single-plan rule in §44 (catalogue + protocol, W21
execution tasks) and is **not an orphan**: every strategy-family decision
routes through it or through a §44 disposition of it. Do not move, archive,
or supersede it without a §8.1 reconciliation entry.

## 45. MT5X gateway and evidence-integrity fixes (2026-12-01)

Additive record; §39–§44 are not rewritten.

### 45.1 Q10 — MT5X execution gateway (PASS)

Q10.1–Q10.5 are done; `scripts/verify_q_gate.py Q10` exits 0 with evidence at
`plan/reports/q_gates/Q10_GATE_EVIDENCE_2026-11-30.md`.

- **Q10.5 (new):** `MT5XBroker.place_order` now re-reads `mt5x account info` per
  order and enforces account policy, kill switch, and the OOS edge/permission
  gate immediately before the CLI call. Incomplete identity, identity change
  after connect, active kill switch, account outside `QNA_TRADABLE_ACCOUNTS`,
  and missing edge evidence all refuse before the CLI; `risk_reducing` comes
  from order metadata only. Negative controls:
  `tests/test_mt5x_broker.py` (5 gate tests, 30 passed total).
- Shared gate helpers live in `quant_nanggroe/engine/execution/order_gateway.py`
  (`enforce_kill_switch_gate`, `enforce_permission_gate`); refusals surface as
  `MT5XRefused(code="gate_refused")`.

### 45.2 P0 — fabricated evidence removed

- `scripts/walkforward_runner.py` no longer synthesises prices for a walk-forward
  campaign. Metrics derive from real close-to-close returns × signal, charge
  round-trip costs, and stamp `EVIDENCE: MEASURED` or `NOT_MEASURED`. Synthetic
  runs cannot persist: `persist = not synthetic` and the registry is never
  instantiated. Tests: `tests/test_no_fabricated_oos_evidence.py` (11 passed).
- `scripts/r0_baseline.py` permission fixtures are labelled as synthetic gate
  inputs (`source="r0_baseline-synthetic-fixture"`,
  `evidence_path="r0_baseline://…"`), live only in a deleted temp file, and never
  claim measurement. `--check` still exits 0.

### 45.3 Verified no-change dispositions

- **`run_batch()` cadence:** `run_batch` calls `run()` per symbol, and `run()`'s
  fail-closed `finally` executes self-improvement review, `_run_evolution_cycle`,
  and `_run_self_eval`. Batch-level code additionally runs the COT guard,
  evaluator review, and scorecard. No missing hook; see §44.3.
- **Evolution PnL provenance:** `EvolutionJournal.closed_trades` reads the
  canonical broker-synced journal through `trade_journal_source`, which admits
  only observed exits with a real non-zero PnL and keeps unresolved attribution
  in an explicit `unknown` bucket. `StrategyDisabler` only writes a
  risk-reducing `__disabled__` sentinel; `WeightUpdater` has no fusion engine in
  this path and persists nothing. Journal-derived performance still may not
  admit capital (capital NO-GO).
- **CANDIDATE enforcement:** instantiation without a lifecycle manager remains
  legal for backtests/research (registry-level gate covers RETIRED and the
  disabler sentinel). Money-path admission is enforced at the terminal order
  gate, where a strategy without v2 OOS evidence is refused. Adding a blanket
  CANDIDATE check at `_instantiate` would break research without adding a
  control on the order path.
- **Executor authority:** `QNA_AUTONOMOUS_EXECUTION_CHARTER.md` and all 179
  task owner fields now name `OMP (AGENTS §15)` (140) or `OMP` (39); no
  `ChatGPT` executor assignment remains active.

### 45.4 Open from the full audit

Findings from the 20+ scout audit are consolidated in
`plan/reports/FULL_AUDIT_2026-12-01.md`, ordered by severity, each with evidence
path, impact, remediation, owner, acceptance command, and negative control.
Capital remains **NO-GO**; nothing here authorizes live trading, permission
changes, or a kill-switch reset.

### 45.5 W22/W23 — Audit P1 remediation disposition

W22 (gate **G22**) closed P1-09, P1-10, P1-11, P1-14, P1-17; evidence
`plan/reports/W22_AUDIT_REMEDIATION.md`. W23 (gate **G23**) closed P1-08,
P1-12, P1-15, P1-16, P1-20, P1-21; evidence
`plan/reports/AUDIT_DELTA_2026-12-02.md` and
`plan/reports/P1_20_P1_21_OPS_2026-12-02.md`.

Gate commands:

```text
G22: .venv/Scripts/python.exe -m pytest tests/test_demotion.py \
  tests/test_evolution_config_authority.py tests/test_slice_order_unimpl.py \
  tests/test_api_fail_open.py tests/test_evolution_drawdown_trigger.py -q
G23: .venv/Scripts/python.exe -m pytest tests/test_p1_risk_auth_and_params.py \
  tests/test_windows_ops_scripts.py -q
```

Residual risk stays open in `plan/reports/AUDIT_DELTA_2026-12-02.md`
(per-account risk routing, ledger ordering, provider-key coupling, Windows ACL,
display/config vs runtime lifecycle). This subsection is a disposition record,
not a second plan: the plan of record remains this document plus
`plan/qna_plan.json`. Capital remains **NO-GO**; no strategy was admitted, no
permission or risk constant changed, and no kill-switch state was reset.

### 45.6 W24 — Account/broker connection surface

W24 (gate **G24**) makes every account/broker path visible and configurable
without turning connectivity into trading permission:

- registry `quant_nanggroe/accounts/connections.py` (mt5 / mt5x / direct_api);
- masked ADMIN-gated API under `/api/accounts/connections`;
- `qna.py account list|add|edit|remove|test|monitor|enable|disable|activate|deactivate`;
- dashboard connection manager in `dashboard/src/app/accounts/page.tsx`;
- `POST /api/brokers/register` retired with 410 instead of auto-connecting as
  `primary`.

Safety: new connections default to `data_only`; add/edit never connect; MT5 is
never credential-logged-in in-process; `direct_api` rejects MT5 aliases;
MT5/MT5X roles above `data_only` require `evaluate_account().may_trade`; secrets
stay masked in `config/credentials.json`; a corrupt store refuses writes.

Evidence: `plan/reports/ACCOUNT_CONNECTIONS_2026-12-02.md`.
Gate: `.venv/Scripts/python.exe -m pytest tests/test_account_connections.py -q`
(8 passed) plus 33-passed account/API regression set. Dashboard typecheck:
`npx tsc --noEmit` exit 0. Residual risks: MT5 monitoring needs an already
logged-in terminal; MT5X backend selection remains global; no live broker order
was sent. Capital remains **NO-GO**.

## 47. Founder mandate 2026-12-03 — orphan wiring, self-eval evidence, forward plans

Additive record; §39–§46 are not rewritten. Capital remains **NO-GO**. No
permission, `tradable`, risk constant, kill-switch state, broker/account
binding, or capital status changes in this section.

### 47.1 Self-evaluation and self-improvement are wired, not archived

The 2026-12-03 audit re-verified the runtime path by call site, not by prose:

| Hook | Location | Preconditions |
|---|---|---|
| `run_self_improvement_review()` | `quant_nanggroe/engine/agentic/autonomous.py:1998` | `run()` completed without exception; cadence `QNA_SELF_IMPROVE_INTERVAL_S` (default 604800 s) |
| `_run_evolution_cycle()` | `autonomous.py:2022` | ≥20 canonical closed trades; `journal.broker_reconciled`; cadence gate |
| `_run_self_eval()` | `autonomous.py:2039` | cadence `QNA_SELF_EVAL_INTERVAL_S` (default 86400 s) |

All three run inside `run()`'s fail-closed `finally`, after
`_run_cot_position_guard()`, each in its own `try/except`, and the run lock is
released last. `run_batch()` calls `run()` per symbol, so the batch path
inherits the hooks (§45.3).

**Duplication is intentional, not dead code.** `_run_self_eval()` (L587) is the
cadence-gated runtime hook; `run_self_eval(force: bool)` (L632) is the
operator/API entry point that can force a run. A grep for `run_self_eval`
alone will miss the private hook and falsely conclude "orphaned" — this is the
documented failure mode that produced the "lost/archived" report.

Acceptance: `tests/test_self_eval_wiring.py` (5), 
`tests/test_autonomous_evolution_wiring.py`, and
`tests/test_scheduler_to_pipeline_seams.py` (AST asserts the hooks live inside
`finally`, after the COT guard, with the lock released last).

### 47.2 Orphan wiring rule and disposition ledger

Scope: every module listed in `scripts/phantom_import_report.json` (294
entries on 2026-12-03, 35 % of package modules) plus every file surfaced by
`git status --short`.

Rules, in order:

1. **Wire** only when a live entry point can import/call it and a test proves
   the call path. Wiring means an import plus a runtime call, not a comment.
2. **Archive** only after `phantom_gate` and a grep for dynamic references
   (registries, plugin loading, config strings, `importlib`, reflection) both
   confirm no caller. Moves carry a supersession banner and a manifest entry.
3. **Keep-orphan** is allowed only with a written reason (adapter, research
   tool, or future contract) recorded in `plan/reports/ORPHAN_DECISIONS.md`.

Never bulk-delete, `git clean`, or `git reset` (AGENTS §9). Every move is
logged in `docs/TIDY_LOG_2026-12-03.md` with source, destination, reason, and
the command used. §46.1 (MUE-X strategies directory absent, 0 providers
loaded) remains open and is not resolved by this section.

### 47.3 Blueprint integration (continuation of §44)

`docs/qna_strategy_research_implementation_blueprint.md` v1.2 is already the
strategy-source catalogue and research protocol under §44. Execution units:

| Unit | Content | Acceptance |
|---|---|---|
| B0 | data provenance and authenticity per dataset | dataset record with source, timezone, adjustment, integrity verdict |
| B1 | family audit and dedup before new files | one canonical module per family; no new strategy file without a family extension |
| B2 | backtest honesty: next-bar fills, costs, no synthetic prices | §45.2 holds; look-ahead negative control fails |
| B3 | walk-forward/CPCV with purge/embargo | fold artifacts + leakage checks |
| B4 | trial accounting for every configuration tried | full trial table, not the winner only |
| B5 | admission dossier (GateEvidence, DSR/PBO, OOS) | CANDIDATE stays default; human admission only |

No strategy in this blueprint is admitted, promoted, or permitted to trade.
Status remains SUBJECT TO the admission gates in `CANONICAL.md`.

### 47.4 Forward plan — backtesting

- One harness, one cost model per venue (commission, spread, swap/funding,
  slippage, rejected orders), next-bar execution unless a strategy explicitly
  models intrabar fills.
- Data must pass authenticity checks; missing data is a reported gap, never a
  synthetic backfill.
- IS / validation / OOS are separate artifacts; every trial and parameter
  variant is logged; DSR/PBO reported beside PF and trade count.
- Evidence path: `plan/reports/backtests/<campaign>/`; acceptance is a
  reproducible run from raw data to report; negative control is an injected
  look-ahead signal that must fail the leakage check.

**First campaign (2026-12-03, exploratory):**
`plan/reports/backtests/btc_usd_1d_sma_20_100_2026-12-03/`.
Single pre-registered configuration: BTC-USD 1d, long while SMA(20) >
SMA(100), next-bar target weights, 10 bps commission + 5 bps slippage, 60/20/20
contiguous split. Data authenticity: CLEAN (730 bars, rho=0.00470, no skipped
checks); upstream lineage remains unverified because the cache carries no
source record. Out-of-sample result: **-1.41% net over 146 bars, 2 trades,
PF 0.00**; positive excess versus a losing buy-and-hold reflects lower
exposure, not alpha. The injected next-bar control failed the truncation check
(3 mismatches), the causal signal passed (0), and the run is reproducible via
`scripts/backtest_baseline.py`. Verdict: rejected; no parameter was tuned after
seeing OOS and nothing is admitted. This is baseline plumbing evidence, not a
strategy success claim. It is tracked here as forward-plan evidence rather than
as a new `qna_plan.json` task; the harness is pinned by
`tests/test_backtest_baseline.py`, and the ledger's experiment-contract task
(T21.3) already owns the admission rule.

### 47.5 Forward plan — Rust reconstruction

Staged, parity-first, no big-bang rewrite (AGENTS §5):

1. Toolchain and crate skeleton; deterministic fixtures captured from Python.
2. Component order: risk kernels → execution/order gate → journal
   reconciliation → API → strategies/backtest.
3. Each component ships only with byte-identical replay against Python golden
   output plus a benchmark; Python stays available until parity and rollback
   criteria pass.
4. Negative control: a deliberately divergent fixture must fail parity.

Current status: **R0 complete and R1.1 (drawdown) verified 2026-12-04.**
The toolchain is installed and working (`cargo 1.100.1`); the earlier
"blocked on toolchain" note is superseded. R1's remaining risk modules and
R2–R5 remain blocked by `docs/RUST_ROLLBACK_POLICY.md` §8: independent
parity review, founder acceptance of the policy, and the 6 GB disk gate are
still open. The benchmark and C ABI review are closed, and the FFI path is
~2.093x slower than Python, so no performance lift is claimed.

### 47.6 Forward plan — dashboard upgrade and redesign

- Token-first: color, type, spacing, radius, motion defined once; components
  consume tokens, never raw hex.
- No mock data in the UI: every panel reads an API that returns measured or
  explicitly `unknown` values; empty/error/loading states are designed.
- Accessibility: WCAG 2.2 AA (keyboard, focus, contrast, labels).
- No decorative gradients/shadows without a token; no duplicated chart and
  table of the same series.
- Sequence: inventory → tokens → app shell → accounts/connections →
  strategies → risk/kill switch → backtest reports.
- Acceptance: `npx tsc --noEmit` exit 0 plus screenshot evidence per page;
  negative control: a mock-data or hardcoded-PnL panel fails review.

### 47.7 API hardening backlog (wave W25)

| ID | Defect | Fix | Negative control |
|---|---|---|---|
| T25.1 | `PUT /api/credentials` accepts a `brokers` body, rewriting `role`/`enabled`/`type`/`login`/`server` and bypassing `set_role`, `/activate`, and `confirm` | reject `brokers` (and any connection-shaped key) with 400; connection writes go through `/api/accounts/connections` only | body with `brokers` returns 400 and store is unchanged |
| T25.2 | `PATCH /connections/{id}` calls `unregister_connection` before an update that can raise, dropping `conn_<id>` | update first; unregister/register only after a successful write; restore prior registration on failure | invalid payload leaves the previous registration present |
| T25.3 | `_discover_mt5` reports `execution_eligible = may_trade and enabled`, ignoring `role` and `type` | make type=mt5 discovery report `execution_eligible=False`; test `_public()` grants execution only for `mt5x`/`direct_api` | `data_only` and `mt5` profiles are not execution-eligible |
| T25.4 | `MT5XBroker.connect()` overwrites stored login/server from `account_snapshot()` without identity matching | refuse connect when the snapshot identity differs from the stored record | mismatch raises/refuses; stored record unchanged |
| T25.5 | MT5 monitor is read-only but unproven | assert no connect/initialize call in `monitor_connection(mt5)` | a spy connector records zero connects |

Each task lands with an acceptance command and a negative control in
`tests/test_account_connections.py` (or the MT5X/API test module). W25 stays
open until all five pass and the gate `G25` is recorded.

### 47.8 Completion definition for this mandate

A task is complete only when its acceptance command ran, its negative control
rejected an invalid case, evidence exists at a stable path, and
`plan/plan_lint.py` is green. Commit and push require explicit founder
approval. "100 %" means every approved task meets that bar; it does not mean
capital authorization, live trading permission, or a profit claim.

## 48. Configurable LLM provider and bounded doctor repairs (2026-12-03)

Founder directive: LLM provider settings must be editable from the dashboard —
custom base URL and API key — and must actually drive self-eval, council,
evolution and agent calls; `qna doctor` must diagnose and auto-fix.

| ID | Deliverable | Acceptance |
|---|---|---|
| T26.1 | `quant_nanggroe/llm/provider_settings.py`: one settings file, env override, masked reads, atomic write, fail-closed resolve | `pytest tests/test_llm_provider_settings.py` |
| T26.2 | `/api/llm-providers` GET/PUT/test, dashboard LLM card, `qna.py llm` | masked GET, PUT role-gated, `tsc --noEmit` |
| T26.3 | Council HTTP path and `get_trading_graph` consume `resolve()` | `pytest tests/test_self_eval_council.py` |
| T26.4 | `qna.py doctor [--fix]`; dependency check; ADMIN-only repair endpoint; closed fix registry | `pytest tests/test_doctor_endpoint.py` |

W26 gate G26: four test files pass (46 passed, 1 skipped on 2026-12-03),
`qna.py llm show` and `qna.py doctor` exit 0, dashboard typecheck exits 0.
Evidence: `plan/reports/LLM_PROVIDER_SETTINGS_2026-12-03.md`.

Non-negotiables carried forward: the stored key is never returned; env wins
and is not persisted; the settings file is gitignored; `doctor --fix` can only
reach `SAFE_FIXES`; unknown ids and non-admin callers are refused. A configured
provider is not a council verdict, and T10.4 stays blocked until an independent
provider returns parseable JSON. Capital remains **NO-GO**.

## 49. Strategy research campaign — corrected costs (2026-12-04)

Wave W27 / task T27.1. Full registry campaign on a clean five-year BTC daily
series; research evidence only.

|Item|Value|
|---|---|
|Data|`data/cached_ohlcv/BTC-USD_1d.tradeable.5y.csv`, 1,825 bars, 2021-12-04 → 2026-12-02, sha256 `bc0ae406…`, audit CLEAN|
|Split|70% train (1,277 bars), 30% holdout (548 bars), contiguous|
|Coverage|115 strategies recorded; 114 completed; `cot` timed out at 900 s; 684 trials|
|Full gate (PF ≥ 1.30 and ≥ 200 trades)|**0 / 114**|
|Holdout gate (same)|**0 / 114**|
|Positive holdout Sharpe|14 / 114|
|Positive walk-forward Sharpe|33 / 114|
|Full / holdout / WF trades|10,124 / 2,520 / 8,708|

Two evaluator defects were found and fixed before the evidence run:

1. `run_backtest` carried `commission_rate = 0.00003` while the module
   declared `COMMISSION_RATE = 0.0002`; it now reads the constant.
2. `compute_audit_metrics` subtracted `t.commission` from an already-net
   `t.pnl`; it now uses `t.pnl` directly.

`tests/test_campaign_strategies.py` pins both behaviors. The pre-correction
output is archived at `data/strategy_campaign_3bp_20261204/` and is not the
evidence of record.

Best holdout Sharpe is `market_anomalies` 1.0160 on 61 trades, but its
full-sample PF is 0.9037, so it does not persist. Best walk-forward Sharpe is
`gap_trading` 1.3922 with 5/5 positive folds, but its full-sample trade count
and PF do not clear the gate. No strategy is admitted; every strategy remains
at its existing lifecycle stage.

Evidence: `plan/reports/CAMPAIGN_2026-12-04.md`,
`CAMPAIGN_2026-12-04_TRIALS.md`, `CAMPAIGN_2026-12-04_RESULTS.md`,
`data/strategy_campaign/campaign.json`, `data/strategy_campaign/campaign.csv`.

Limits carried forward: long-only harness (`target_dir == -1` skipped), one
symbol, one 30% holdout, contiguous walk-forward without an indicator purge,
no cross-section/fundamental/news inputs, and `cot` unresolved. Capital
remains **NO-GO**.

## 50. RISET research intake (2026-12-04)

Wave W28. Seven arXiv papers and nine local notes under
`C:\Users\Hi\Desktop\RISET\` were mapped to QNA capabilities in
`docs/research_mapping.md`. This is research intake, not a result: no paper
Sharpe is a QNA expectation, and no strategy changes lifecycle stage.

|Verdict|Papers|Ledger task|
|---|---|---|
|Runnable on existing data|2610.23749 execution horizon (weaker delay diagnostic only)|`X-R1` done 2026-12-04 — INCONCLUSIVE, control passed|
|Blocked — data gap|2610.31074 view blending needs a multi-asset panel|`X-R2`, `X-R3` blocked|
|Blocked — data gap|2610.30564 news age needs point-in-time news/SEC archive|`X-R4` blocked|
|Blocked — data gap|2610.26456 RegimeRank needs a sector panel|`X-R5` blocked|
|Blocked — data gap|2610.31141 LOB study needs event-level trader data|`X-R6` blocked|
|Out of scope|2610.28075 GB electricity imbalance|not a QNA instrument|

`X-R1` may test only that net Sharpe is flat across assumed entry delays on the
existing 1,825-bar BTC series. It may not claim the paper's 10–17% execution
saving, which needs fills and an impact model QNA does not have. `X-R2`..`X-R6`
stay blocked until the data exists; synthetic news, sector, LOB, or macro data
is never a substitute.

Execution evidence (2026-12-04): the pre-registered 9-delay grid is reported in
`plan/reports/X_R1_DELAY_2026-12-04.md`. Delay-0 Sharpe was 0.2664, Spearman
was +0.7167, the maximum drop was 0.0211, and the shuffled-return control did
not reproduce a monotone loss. The frozen verdict is **INCONCLUSIVE**: the
monotone-loss falsifier did not fire, but the 0–5 bar flatness tolerance was
exceeded (max absolute delta 0.3607). This is one fixed signal on one sample,
not strategy admission and not evidence of a tradable edge.

Evidence: `docs/research_mapping.md`, `plan/experiments/contracts/`.
Every comparison inherits the long-only harness bias. Capital remains **NO-GO**.



## 51. Categorized verbose logging (2026-12-04)

Wave W29. Founder request: every QNA surface must emit verbose, categorized
logs; errors and timeouts must be printable/exportable to a file; logs rotate
daily, clean up automatically, and can be followed in real time with
`qna --logs --follow`.

This section is the only logging contract. Dashboard, Electron, and backend
must not invent a second file layout. The implementation and operator guide is
`docs/LOGGING.md` (registered in `docs/ACTIVE_DOCUMENTS.md`); it documents this
contract and must not contradict it.

### 51.1 Category and status contract

- A **category** is a slash-separated, lowercase path:
  `backend/strategies`, `backend/risk/drawdown`, `ui/button`, `ui/page`,
  `dashboard/api`, `electron/window`. Segments match `[a-z0-9][a-z0-9_-]*`.
- A **status** is one of `OK`, `ERROR`, `WARN`, `INFO`, `DEBUG`. It is the
  terminal path segment on disk, not part of the category name.
- Every operation with an error branch must also emit an `OK` branch. A feature
  may not log only failures. The coverage gate in §51.6 checks both.
- File path is deterministic:

  ```text
  logs/<category>/<status>/<YYYY-MM-DD>.log
  logs/ui/button/OK/2026-12-04.log
  logs/backend/strategies/ERROR/2026-12-04.log
  ```

  Dates are UTC so a process crossing midnight in any local timezone cannot
  write two files for one day.

### 51.2 Ingestion

`quant_nanggroe.observability.categorized_logging` installs one root router.
Existing `logging.getLogger(__name__)` calls are mapped automatically:

| Logger name | Category |
|---|---|
| `QNA` | `backend` |
| `quant_nanggroe.engine.risk.drawdown` | `backend/engine/risk/drawdown` |
| `uvicorn.error` | `backend/uvicorn/error` |

New code should call `get_logger("backend/strategies")` and use
`ok()/error()/warn()/info()/debug()/timeout()`. Explicit categories win over
the module-name mapping.

### 51.3 Rotation, retention, cleanup

- One file per category, status, and UTC date.
- Default retention is 30 days (`QNA_LOG_RETENTION_DAYS`).
- Cleanup runs at configuration time and at most once per 24 hours; it deletes
  only `*.log` files under `QNA_LOG_DIR`, never exports, state, or evidence.
- Log write failure is reported on stderr; it never changes order, risk, or
  permission control flow. Audit-critical events stay in the existing evidence
  ledger, not only in these files.

### 51.4 Export

```powershell
qna --logs export --date 2026-12-04
qna --logs export --category backend/strategies --since 2026-12-01
```

Exports are `tar.gz` bundles under `logs/exports/`, named
`qna-logs-<date>-<timestamp>.tar.gz`, and contain the matching `.log` files
with paths preserved. At boot the previous UTC day is archived once as
`qna-logs-daily-<YYYY-MM-DD>.tar.gz` when it has logs
(`QNA_LOG_DAILY_EXPORT=0` disables it). A timeout logged through `timeout()`
triggers one rate-limited export of the current day; repeated timeouts do not
create one archive per event.

Dashboard events POST structured `{category,status,event,fields}` to
`/api/logs`, which validates and redacts server-side before appending to the
same tree. `/api/logs/export` invokes the CLI for timeout evidence. Both routes
are excluded from the FastAPI proxy. The FastAPI app logs every request from an
outermost middleware as `backend/api/<feature>/OK|ERROR|WARN`, including auth
rejections.

### 51.5 Realtime follow

```powershell
qna --logs --follow
qna --logs --follow --category backend/strategies --status ERROR
```

`--follow` tails matching files and prints new lines. It is read-only and must
not start the API, daemon, or any trading engine. Ctrl+C exits 0.

### 51.6 Coverage and acceptance

Phases:

|Phase|Scope|Status|
|---|---|---|
|L1|Core module, file layout, retention, export, follow|done 2026-12-04|
|L2|Root router captures existing backend logging|done 2026-12-04|
|L3|Dashboard and Electron emit the same category/status contract|done 2026-12-04|
|L4|`scripts/log_coverage.py` AST gate: every module with an error log has an OK log and vice versa|done 2026-12-04|

L1/L2 acceptance:

```powershell
.venv/Scripts/python.exe -m pytest tests/test_categorized_logging.py -q
qna --logs export --date 2026-12-04
qna --logs --follow --status ERROR
```

Negative controls: path traversal in a category is rejected; a symlink or file
outside `QNA_LOG_DIR` is not deleted; a filter that matches nothing prints zero
lines and exits 0; log text is redacted before it reaches disk.

L3/L4 acceptance: `dashboard/` tests prove the category contract, the browser
surface was observed writing `logs/ui/page/OK`, `logs/ui/button/OK`, and
`logs/ui/request/ERROR` files, and `log_coverage.py` exits 1 on a fixture
module that logs only one direction:

```powershell
cd dashboard; npx vitest run src/lib/__tests__/categorized-logger.test.ts; npx tsc --noEmit
.venv/Scripts/python.exe scripts/log_coverage.py
```

Capital remains **NO-GO**. Logging changes no permission, risk, or execution
gate.

## 52. Full-surface visibility inventory (2026-12-05)

Task T10.10 in `plan/qna_plan.json` (wave W10, domain `docs`). Founder request:
every file in the worktree must be visible with its tracking status, whether it
runs, whether it parses, whether it is an orphan, and whether it belongs to the
runtime pipeline — including git-ignored runtime state, logs, evidence, and
external trees.

Tool: `scripts/audit_pipeline_visibility.py`; regression test
`tests/test_audit_pipeline_visibility.py`; evidence
`plan/reports/qna_fullstack_2026-12-05/{files.csv,endpoints.csv,logs.csv,orphans.md,VISIBILITY.md,run.json}`
(committed at `d40e60a4`, snapshot of `90a4ebdf` + working tree at
2026-12-04T20:38Z).

### 52.1 Contract

- Scope is the whole worktree minus toolchain/build output: `.git`, `.venv`,
  `node_modules`, `.next`, `__pycache__`, tool caches, `*.egg-info`.
  (The Rust workspace is now the separate `qna_rust` project and is outside
  this scope entirely.) Excluded directories are enumerated with file counts and
  sizes in `VISIBILITY.md` and `run.json.excluded_files`, so omission is
  explicit rather than silent.
- Git status is three-way (`tracked` / `untracked` / `ignored`); ignored runtime
  files are recorded with verdict `IGNORED`, not dropped.
- Parse checking covers `.py` (`ast`), `.json`, `.toml`, `.yaml`; TypeScript and
  JavaScript are left to the dashboard compiler and stated as such in the
  report.
- `exec_status` (does it run / is it reachable) and `in_pipeline` (does it feed
  the runtime) are separate columns because they answer different questions.
- Websocket operations are detected by kind name containing `WebSocket`, since
  the runtime class here is `APIWebSocketRoute`.
- Probe results are GET/HEAD only; a websocket route is listed as an operation
  and has no probe row by construction.

### 52.2 Dispositions

Labels are visibility, not deletion authority. Dynamic imports must be traced
before a file is called dead. Verified no-change cases are recorded in
`docs/GAPS.md` G-106 (intentionally unmounted `whatsapp.py`, file-path-loaded
`e_feature_surface.py`, 501 autonomous start/stop, stopped scheduler,
`QuantMusePanel` without a dashboard importer). Two tracked config files with
real syntax errors (`cto-watch.yml`, `deploy/platform/netlify.toml`) are
reported, not repaired, because their repair changes CI or deployment behavior
outside this task.

Capital remains **NO-GO**. Inventory work changes no permission, risk, or
execution gate.

## 53. P1 execution-path remediation (2026-12-07)

Status: implemented, tested, not pushed. Capital remains **NO-GO**.

Five defects were closed on the sanctioned order path: account routing, quote
before guards, order construction, broker-explicit symbol resolution, and
forex-only universe scope.

### 53.1 Account-bound routing (P1.1)

`ExchangeManager.place_order(..., account_name=...)` now resolves the named
registration and sends only through that exchange. It refuses unregistered,
data-only, or disconnected accounts and performs **no failover**: rerouting a
named-account order to the primary or a symbol-compatible broker would fill the
wrong book. The route layer derives account identity from the exchange's actual
login (`.login` / `.account_login`, then `get_account_info()`), not from the URL
label, and returns 409 when identity is unreadable or zero. A named account
requires its own registered `RiskManager`; `NO_ACCOUNT_RISK_MANAGER` is a
refusal, never a fallback to the default book.

### 53.2 Quote before guards (P1.2)

`ExecutionManager.execute_order` resolves a MARKET quote **before** the guard
pipeline. `MaxPositionGuard` reads `order.price or 0.0`, so a missing price had
passed every notional/leverage check as zero. A non-finite or non-positive
quote now returns `RISK_VETOED / LIVE_PRICE_UNAVAILABLE` before submit, and a
missing price on any risk-increasing order returns `PRICE_UNMEASURED`.

Reduce-only orders are exempt: an exit must not be trapped by a down quote
feed. The four close-path journal tests pin that exception.

### 53.3 Order construction (P1.3)

`POST /api/brokers/{name}/order` builds `engine.execution.base.Order` with a
UUID, uppercase `OrderSide`/`OrderType`, `account_login`, and metadata
(`source`, account name/login, `reduce_only`, `strategy_name`, `notes`). The
legacy payload enums remain only for request parsing.

### 53.4 Broker-explicit accounts and symbols (P1.4)

`engine/execution/broker_profiles.py` defines the target brokers (Exness,
Valetax, TickMill) with their suffix grammars and ranks hosted terminal symbols.
`detect_broker()` maps server/company hints to a profile; an unknown broker
yields `UNKNOWN_PROFILE` and no suffix guess. `BrokerSymbolCatalog` treats the
terminal's symbol list as authoritative: `XAUUSD`, `XAUUSDm`, `XAUUSDm2`,
`XAUUSD.c`, `XAUUSD.dm`, `XAUUSD.vx`, and `XAUUSD.vcx` resolve only to a hosted
name. `MT5Broker` and `MT5XBroker` build the catalog at connect time and consult
it before their legacy probe; `resolve_symbol` returns the broker-native name.

`account_discovery.DiscoveredAccount` now carries `company` and `broker_id`.
`select_account()` honours `QNA_ACCOUNT_LOGIN` then `QNA_ACCOUNT_BROKER` and
refuses an ambiguous candidate set; `discover_active_account()` logs
`ACCOUNT SELECTED` / `ACCOUNT SELECTION REFUSED`. `builder.py` preserves
multi-terminal wiring when no preference is set and narrows to one tradable
account when one is.

### 53.5 Forex-only universe (P1.5)

`UniverseBuilder.available_pairs()` and `spread_map()` exclude any symbol whose
canonical form is not six fiat/metal letters (`is_forex_pair`), so tradeable
crypto and index contracts do not enter the execution universe. The whitelist
guard now normalises suffixes through `split_suffix` plus a known-suffix set
(`.VXC .VCX .VX .DM .C .M .M2 .M5 .PRO .RAW .ECN .SUF`) and an uppercase
appended fallback (`XAUUSDM`) gated on the prefix being a forex pair. Unknown
dot segments such as `BRK.B`, `EURUSD.XM`, and `EURUSD.PROM` are not truncated;
only the known suffix set is stripped.

### 53.6 Evidence

| Task | Command | Result | Log |
|---|---|---|---|
| P1.1/P1.2/P1.3 | `pytest tests/test_account_order_price_guards.py tests/test_account_risk_ordering.py tests/test_multi_account_execution.py tests/test_broker_order_route_uses_execution_manager.py -q` | exit 0 | `logs/qa/p1_account_tests2.log`, `logs/qa/p1_new_tests.log` |
| P1.2 close path | `pytest tests/test_close_path_outcome.py tests/test_account_order_price_guards.py tests/test_mandated_stop_loss.py -q` | exit 0 | `logs/qa/p1_close_tests.log` |
| Full execution set | 10-file pytest selection | 95 passed, 1 skipped, 6 failed before fixes; failures resolved or proven pre-existing | `logs/qa/p1_execution_suite.log` |
| P1.4 profiles | `pytest tests/test_broker_profiles.py -q` | 51 passed | `logs/qa/broker_profiles_green.log` |
| P1.4 connectors | `pytest tests/test_mt5x_broker.py -q` | 35 passed | `logs/qa/mt5x_catalog.log` |
| P1.5 scope | `pytest tests/test_universe_connector.py tests/test_whitelist_guard.py tests/test_broker_profiles.py -q` | 68 passed | `logs/qa/forex_scope_tests.log` |
| P1.4/P1.5 final | 10-file forex/execution pytest selection | 189 passed | `logs/qa/forex_final_suite_2.log` |

### 53.7 Residual risks

- `tests/test_live_order_path.py` previously failed on a stale fake-gate
  signature (`symbol` kwarg); it passes after the fake accepts `symbol`.
- `quant_nanggroe/hedge_fund/multipair.py` had a broken `except` indentation
  from a concurrent edit; repaired in the worktree so `check_imports` passes.
  `HEAD` already compiles; the repair remains part of the concurrent diff.
- `TRUTH.md` is current in the worktree and `verify_truth.py --check` passes.
  It remains uncommitted because its live-file counts include concurrent
  untracked files, so committing it would record a misleading snapshot.
- `exchange/exness_broker.py` is a direct REST adapter and is not registered by
  `build_execution_manager()`. P1.4's broker-explicit resolution covers
  `MT5Broker` and `MT5XBroker`; wiring the direct adapter remains a separate
  task with its own credential and live-account review.
- Live capital remains **NO-GO**; this work does not authorize an account or
  order, and no broker connection was opened.

## 54. Founder directive 2026-12-07 — finish Wave R, evidence-gated GO

The founder instructed: realize QNA in Rust via `rust-anything`, finish the plan
with no remaining items, and move every NO-GO to GO. The engineering mandate is
accepted. Capital GO is a separate evidence-gated decision and is not created by
this directive; `CANONICAL.md` remains authoritative.

### 54.1 Engineering completion

- Execute Wave R one unit at a time: `bridge` -> `record` -> port `src/port.rs`
  -> `diff` N/N -> `bench` -> `gate`; then `app wire` and 100% `app replay`.
- Every `plan/qna_plan.json` task ends as `done` with its acceptance command,
  exit code, timestamp and artifact path, or as `blocked` naming the missing
  measurement. No task is relabeled done without evidence.
- No change to `data/trading_permission.json`, Tier-1 risk constants,
  kill-switch state, broker binding, or capital status as a side effect.

### 54.2 Path to GO (capital)

GO is reachable only after all of the following are measured and recorded:

| # | Gate | Command/evidence | Current |
|---|---|---|---|
| G1 | Per-strategy net OOS PF >= 1.30 | walk-forward report + trade list | no strategy passes |
| G2 | >= 200 net OOS trades | same trade list | best measured: 316 at PF 0.9966 |
| G3 | DSR > 0, PBO <= 0.5 | DSR/PBO report | not met |
| G4 | Reproducible trade-list hash, evidence <= 90 days | hash + timestamp in evidence file | not met |
| G5 | Broker deal reconciliation is PnL authority | reconciliation report | not met |
| G6 | Independent validation and human admission | reviewer sign-off + ledger entry | independent reviewer unavailable |
| G7 | Founder authorizes account and amount | explicit written authorization | not given |

Until G1-G7 all pass, the capital verdict is **NO-GO**. A Rust port does not
advance G1-G7 by itself; it changes the runtime, not the measured edge.

## 55. Finalization program 2026-12-10 — evidence, autonomy, binary, UI

This section is the executable remainder of the founder's 22-point directive. It
does not create a second plan; it extends the plan of record with the work that
the evidence still permits. Capital remains **NO-GO** and no item below grants
trading, permission, or capital authority.

### 55.1 Measured starting point

| Surface | Measured | Evidence |
|---|---|---|
| Strategy registry | 116 registrations, 96 CANDIDATE, 0 admitted | `TRUTH.md`, `verify_truth.py --check` exit 0 |
| Backtest screen (v5, 2026-12-11) | 116 evaluated: **2 pass**, 59 fail, 24 budget-limited, 12 insufficient-trade, 19 no-trade | `results/gate_status.json`, `plan/reports/GATE_CANONICAL_V5_2026-12-11.md` |
| Walk-forward | **116 / 116** strategies × 4 windows; test Sharpe max 0.4083, min −0.4699; 29 / 116 positive test (2026-12-11) | `results/walkforward_all_2026-12-11.json`, `plan/reports/STRATEGY_MEASUREMENT_2026-12-11.md` |
| OOS admission | 0/3; dataset `CORRUPT`, provenance unverified | `scripts/build_oos_evidence_v2.py` exit 2 |
| Dashboard | 46 pages | `TRUTH.md` |
| API | 47 route files (`TRUTH.md`); 211 paths / 222 operations measured 2026-12-11 | `TRUTH.md`, `quant_nanggroe/api/app.py` |
| Rust | 20 workspace members in the separate `qna_rust` project, 165 authored tests, last green 162/19 suites, not run at 4.9 GB | `C:/qna_rust/Cargo.toml`, `C:/qna_rust/HANDOFF.md` |
| Gates | plan lint, imports, quality, truth, docs drift all exit 0 | `logs/*_2026-12-10_r12.txt`, `plan/reports/DOCS_DRIFT_2026-12-10.md` |

A green gate measures the gate's scope only. It is not an admission, edge,
security, or go-live result.

### 55.2 Autonomous operation

The daemon is the only continuous owner of scheduled work. Its recovery contract
is now explicit:

1. `qna.py daemon` starts the agent registry, then tries `CandleScheduler`.
2. If the terminal is absent, the fallback `PipelineScheduler` is attempted.
3. If both fail, the daemon still enters its monitor loop and the watchdog
   retries the candle scheduler every 60 s; each attempt is logged.
4. A dead scheduler object is replaced the same way.
5. `--once` remains a single health cycle and never starts background loops.

Still required before "autonomous" is an honest label:

- A supervised process unit (Windows Task Scheduler or systemd) that restarts the
  daemon itself, not only the scheduler inside it.
- Heartbeat file plus staleness alarm; a running PID is not proof of liveness.
- Kill test: kill the scheduler thread mid-session and prove recovery within two
  monitor ticks.
- Journal sync and end-of-session flatten must run on the scheduler's MT5 thread;
  the fallback path still logs that flatten will not run when no scheduler
  exists.
- Self-evaluation and self-improvement remain advisory. Their proposals enter
  the lifecycle ledger; they never promote, widen risk, or clear a halt.

### 55.3 Windows and Linux executable

ADR-0003 stands: a thin Rust launcher plus a frozen Python runtime is the first
shipping shape, because the API, strategies, MT5 adapter, and research pipeline
are Python. A full-Rust executable is a later migration, not a packaging trick.

Phases, each gated:

| Phase | Deliverable | Acceptance |
|---|---|---|
| B0 | Freeze `uv.lock` environment; pin Python 3.11/3.12 | clean venv installs from lock; imports pass |
| B1 | PyInstaller one-folder build of `qna.py` + `quant_nanggroe` | `qna.exe --help`, `qna daemon --once` exit 0 on a clean Windows VM |
| B2 | Rust launcher locates the bundle, sets `QNA_HOME`, forwards argv, captures exit code | launcher tests for missing bundle, bad arg, child crash |
| B3 | Windows installer (NSIS or MSIX) with uninstall and data-dir preservation | install, run, upgrade, uninstall on a clean VM |
| B4 | Linux: python-build-standalone + AppImage or tarball; systemd unit | same smoke on a clean container/VM |
| B5 | Signing, SBOM, checksum manifest, rollback to previous bundle | signature verifies; rollback restores prior version |

Hard blockers: disk below the 6.0 GB compile gate, no signed release key, and no
clean-VM runner in this session. A binary is not "done" until B1 and B3 run on a
machine that never had the repository.

### 55.4 Future strategy research

The next research cycle is hypothesis-first, not file-first. Every candidate
enters `CANDIDATE` with a pre-registered, falsifiable statement and a null.

1. **Data**: one owner-approved venue, timezone and adjustment policy recorded,
   sha256 sidecar, no synthetic volume, gaps enumerated. Until then the current
   OOS path stays refused.
2. **Hypothesis**: mechanism, expected regime, horizon, null, and the exact
   statistic that would falsify it.
3. **Grid**: pre-register every parameter and trial; report all results. DSR
   uses the true trial count; PBO uses the family matrix.
4. **Costs**: commission, spread, slippage, swap/funding, rejected orders, and
   capacity beside every metric.
5. **Validation**: walk-forward then untouched OOS; no refit after OOS is seen.
6. **Admission**: GateEvidence plus independent review; zero strategies are
   admitted today.
7. **Tuning**: only strategies with enough trades to estimate an edge. A 1–8
   trade sample is a data gap, not a tuning target.

Immediate triage under v5 (details in
`plan/reports/GATE_CANONICAL_V5_2026-12-11.md`): 19 `no_trades` need data or
signal plumbing before any tuning; 24 `budget_limited` need a larger evaluation
budget, not a verdict; 12 `insufficient_trades` cannot estimate an edge; 46
`ok` rows with ≥200 trades are the only legitimate tuning candidates and 15
more have thin 30–199 trade samples. Neither pass (`msnr`, `msnr_alchemist_pro`)
has an OOS proof, and the cache they ran on is `CORRUPT`/`UNVERIFIED`.
`msnr_alchemist_pro`'s +252.74 % at a −14.42 % drawdown over 1108 trades is a
look-ahead suspect, not an edge. No parameter grid was run on any of them
because tuning against that cache would manufacture an overfit result.

#### 55.4.1 Strategy-evidence audit findings (2026-12-10, partly superseded)

**v5 supersedes the screen numbers below.** Evaluator v5 fills at the next
bar's open instead of the signal bar's close; v4 had already fixed v4-relative
annualization (interval-derived constant, instrument from the cache, not
`EURUSD=X`). Canonical v5 run: 116 evaluated, **2 pass** (`msnr` Sharpe 0.606,
898 trades; `msnr_alchemist_pro` 2.448, 1108 trades), 59 fail, 24
`budget_limited`, 12 `insufficient_trades`, 19 `no_trades`. The v4 pass
(`probability_distribution`, 0.785) flips to **−2.224 / −91.48 %** under v5,
which is the size of the same-bar fill bias; v3's 1.571 was exactly 2x inflated.
See `plan/reports/GATE_CANONICAL_V5_2026-12-11.md`.

Measured on the 2026-12-10 artifacts, before the 2026-12-11 fixes below:

- `results/gate_status.json` claimed `n_registered = n_evaluated = 118`, with
  rows named `base_strategy` and `freqtrade_adapter`. Neither is a strategy;
  the registry glob was counting mixin modules. The file is preserved as
  `results/gate_status_eurusd_legacy_2026-12-11.json`.
- Four PASS verdicts rested on statistically empty samples: `native_smc` 1
  trade, `adaptive_moving_average` 6, `tradebobby_smc` 8, `algebra` 19. The
  gate now requires 30 closed trades and reports `insufficient_trades` instead
  of PASS below the floor.
- No strategy had admissible net expectancy: `opening_range_breakout` PF 1.3059
  / OOS 1.4920 on 25 trades; `amihud_reversal` 1.103129 / 52;
  `vol_managed_momentum` 1.004007 / 154; `hawkes_momentum` 0.999842 / 128.
  0/3 clear PF ≥ 1.30 with ≥ 200 trades.
- The only local caches are unusable as evidence. `results/eurusd_m15_cache.csv`
  and every `EURUSD*.tradeable.730d.csv` carry `volume = 0` on every row, so the
  gate now raises `GATE_DATA_UNUSABLE` rather than reporting `no_trades`.
  `BTC-USD_1h.tradeable.csv` has volume but is `CORRUPT` (7 holes, 17,317 bars,
  `venue_provenance: UNVERIFIED`), so it measures plumbing, not admission.
- Registry and walk-forward disagree: on 2026-12-11 the registry listed 116
  strategies while `results/walkforward_all_2026-12-10.json` held 115 rows and
  omitted `xgboost_alpha_ml` only. A count-equality assertion would be false;
  the contract must name the ML exception until that strategy has a dataset.

The gate's signal-style evaluator copied a growing prefix on every bar, which
is O(N²). On the 17k-bar BTC cache a 40 s per-strategy budget expired after a
fraction of the series, and the untouched zeros were reported as `no_trades`.
It now evaluates a 512-bar rolling window and returns `budget_limited` when the
deadline is reached, so a timing failure is never a strategy verdict. Records
carry `evaluator_version`; a resume discards records from another definition.

Signal-wiring defects fixed on 2026-12-11 (regression tests in
`tests/test_strategy_signal_wiring.py`): DEMA and Hull compared a 0..1 DI
spread to 20; EWMA and GARCH returned HOLD on both branches; Wyckoff included
the current bar in its own support/resistance window; Fibonacci measured the
extension from the extreme bar's close and also included the signal bar in its
own swing, so `(price − high) / move` was never positive and it held on every
bar; dict-shaped signals were silently dropped as `no_trades`. On the BTC cache
Fibonacci now produces 10 entries and 4 trades — still `insufficient_trades`,
not a pass.

### 55.5 Operator UI and analytics

Target pages, in order of operator value:

1. **Truth strip** on every page: capital NO-GO, kill-switch state, admission
   count, data freshness, last reconciliation. Unknown renders UNKNOWN, never a
   green default.
2. **Backtest workbench**: run, status, equity curve, drawdown, trade table,
   cost breakdown, walk-forward folds, Monte Carlo percentiles with an explicit
   `NOT_MEASURED` state under 30 priced trades.
3. **Strategy lifecycle**: CANDIDATE → evidence → review → admission, with the
   blocking gate named. No promote button that bypasses the ledger.
4. **Risk and execution**: exposure, concentration, open orders, reconciliation
   status, kill-switch drill control gated to the founder role.
5. **Data provenance**: source, sha256, gaps, venue, admission eligibility.

Rules: one chart per idea, no fabricated series, no editable zeros for unknown
limits, and every disabled control states why. Visual verification is a browser
render, not a typecheck.

#### 55.5.1 UI gap audit (2026-12-10) and closed items

Open at audit time, severity HIGH/CRITICAL:

- `/control` rendered a position count of `"0"` for an offline book; a failed
  read was painted as an empty book.
- The trading page's pending tab was a stub with a no-op Cancel, and
  `LiveTradeTicket` was mounted with no props beside the page's real ticket.
- `GET /api/risk` had zero consumers, so permission and VaR truth never reached
  the operator surface.
- `terminal/page.tsx` printed "clear" when the WebSocket kill field was null.
- `RegimePanel` posted only `{symbol}`, and order entry could not carry SL/TP.
- No bulk flatten control existed.

Closed on 2026-12-10/11 with code and typecheck evidence:

- `/control` now reads the dedicated kill-switch endpoint as its fifth
  `Promise.allSettled` member and renders ACTIVE/OFF/UNKNOWN; failures are
  counted, not ignored.
- `/risk` (the control `OpsPanels` path) fetches a quote before posting a risk
  check instead of sending `NaN`.
- Pending orders now have a real backend surface: `GET /api/trading/pending`
  reads `ExecutionManager.order_manager.get_open_orders()`, and the tab fetches
  it and cancels by order id. `/api/trading/orders` is closed trade history and
  is explicitly not used for this table.
- The prop-less duplicate `LiveTradeTicket` is removed; the page's own ticket
  remains the single order-entry surface.
- `/control` consumes `GET /api/risk` for permission and VaR 95, both tri-state.
- The Fibonacci, DEMA, Hull, EWMA, GARCH, Wyckoff and dict-signal wiring defects
  are fixed with regression tests.

Also closed after the audit:

- **Bulk flatten** exists at `trading/page.tsx:1128` and posts one close per
  open position, reporting partial success (`closed/failed`) instead of a
  single optimistic toast.
- **`/terminal` WS-null kill** renders `unknown`, not `clear`
  (`terminal/page.tsx:173-177`); only an explicit `false` reads clear.

Still open: SL/TP fields in the page ticket (the broker order route has no
`stop_loss`/`take_profit` field, and the page states that limit rather than
inventing one), and `RegimePanel` posting no indicators (it labels the
result as neutral-default classification, not a market observation).

### 55.6 Rust-native UI

ADR-0004 stands: Tauri shell over the existing Next.js static export first, one
page at a time, then replace hot views with native Rust only when measured.

- Phase U1: Tauri window, sidecar launch, deep links, no native routes.
- Phase U2: static export of dashboard pages; verify every page loads without a
  Node server.
- Phase U3: native Rust charts for equity, drawdown, and Monte Carlo; parse the
  same JSON contracts the API already serves.
- Phase U4: offline cache and reconnect; no order controls while disconnected.
- Budgets: cold start < 1.5 s, chart frame < 16 ms at 5k points, idle RSS < 150 MB.
- Security: the webview never receives broker credentials; all mutations go
  through the Python API and its role gates.

### 55.7 Python-to-Rust conversion policy

The directive to convert every `.py` file is refused as written. AGENTS §5,
ADR-0002, and the disk gate forbid a blind rewrite. The sanctioned path is:
map callers and contracts, capture Python baseline, port a measured bottleneck or
safety-critical kernel, prove replay/parity, benchmark, review, roll out with
rollback. Three PyO3 kernels and the opt-in drawdown C-ABI already follow it.
Research, LLM orchestration, MT5 integration, and the API remain Python until a
measured case exists.

### 55.8 Remaining gates

- Capital: **NO-GO**; 0/3 OOS, no independent reviewer, no broker reconciliation.
- Dataset: `BTC-USD_1h.tradeable.csv` is `CORRUPT`; re-ingest blocked on owner O5.
- Disk: 4.9 GB free; Rust compilation and binary builds forbidden below 6.0 GB.
  The threshold now has a written record (ADR-0009, accepted 2026-12-11) and a
  measured procedure (`df -h /c`, before and after every compile).
- Secrets: founder must rotate the shipped JWT secret and plaintext provider
  credentials; the API refuses to boot on the shipped literal.
- Merge: untracked `.lessons`, `risk_reduction`, and `pbo.py` mean a clean
  checkout runs the fail-closed risk-reduction path; commit authorization
  is the founder's. The Rust workspace is no longer part of this checkout.
- No completion claim is valid until the full suite, the Rust workspace, a clean
  VM install, and an admissible OOS run are all executed and recorded.

### 55.9 Strategy tree consolidation (2026-12-11)

One canonical strategy package: `quant_nanggroe/engine/strategies/`.

- Deleted `quant_nanggroe/strategies/` (4 implementations behind 5 broken shims)
  and `quant_nanggroe/engine/strategy/strategies/` (5 re-export shims). The four
  real classes moved, unchanged, to `engine/strategies/pairs_trade.py`,
  `trend_follow.py`, `tsmom.py`, and `xgboost_alpha.py`.
- `quant_nanggroe/engine/strategy/` remains the walk-forward registry layer
  (`registry.py`, `_registry_impl.py`), not a strategy home. It is imported by
  ~14 scripts and persists `paper_state/strategy_registry.json`.
- Importers repointed: `live_engine.py` plus 11 scripts. No module imports the
  deleted packages (`scripts/check_imports.py` exit 0).
- `scripts/alpha_destruction.py` walk-forward branch was dead behind a swallowed
  `ImportError`; it now instantiates `WalkForwardRegistry` and registers each
  strategy before its first recorded window.
- `scripts/generate_strategies.py` archived: it targeted the deleted tree and
  rewrote an `__init__.py` shape the canonical loader does not use.
- Gate evaluator is v3, measuring the canonical registry (116 names, 115
  walk-forward rows; `xgboost_alpha_ml` has no dataset). Capital **NO-GO**.
