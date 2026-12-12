# Archive Manifest — inventory of `archive/`

**Generated 2026-11-25 from live tree.** Based on `archive/REPO_CLEANUP_MANIFEST.md` and `git ls-files archive`. No contradictions with the cleanup manifest.

---

## Top-level archive entries

| Path | Type | What it holds | Why archived | Git-tracked? | Retention rule (delete when) |
|------|------|---------------|--------------|--------------|------------------------------|
| `archive/ARCHIVE_MANIFEST.md` | file | This inventory (top-level entries, retention rules, coverage check) | Canonical index for `archive/`; regenerated 2026-11-25 from live tree, re-verified 2026-11-30 | **Yes** | Never — permanent audit artifact |
| `archive/ORPHANS_2026-10-23.md` | file | Orphan triage table from `scripts/find_orphans.py` run | Historical record of 2026-10-23 orphan candidates (46 modules across 8 subsystems) | **Yes** | Never — permanent audit artifact |
| `archive/REPO_CLEANUP_MANIFEST.md` | file | Root classification + orphan triage (2026-11-24) | Canonical cleanup decision log; referenced by `.gitignore` whitelist | **Yes** | Never — permanent audit artifact |
| `archive/cot_parser_2026-09-04.py` | file | Legacy COT parser script | Superseded by current data pipeline; no consumers | **Yes** | When verified no historical reference remains |
| `archive/gtja191_original.py` | file | Original GTJA191 script | Historical reference; not used in current codebase | **Yes** | When verified no historical reference remains |
| `archive/old-scripts/` | dir | 22 legacy operational scripts (backtest, optimizer, production runners, MTF, multipair, etc.) | Replaced by current `scripts/`, `quant_nanggroe/engine/`, `quant_nanggroe/hedge_fund/`; legacy implementations | **Yes (all 22 files)** | When no script in `scripts/` or `quant_nanggroe/` imports or references any file here |
| `archive/orphaned_v6.2/` | dir | 7 files from v6.2 era (profile activity, DESIGN, FILE_LISTING, WAR_PLAN, daemon, diag probes) | Pre-reorganization orphaned code; no imports in live tree | **Yes (all 7 files)** | When no doc or code references v6.2 artifacts |
| `archive/root-2026-11-24/` | dir | Root snapshot from 2026-11-24 (README, pytest logs, scratchpad, usd-news) | Full root-tree snapshot taken before cleanup; includes runtime state | **Yes (README.md + all nested)** | When verified no rollback/comparison need exists |
| `archive/root_junk_2026-09-04/` | dir | 4 files: append_p2.py, gate4_probe.py, temp_file (empty), walk_forward_fixed.py | Root-level junk collected 2026-09-04; no live consumers | **Yes (all 4 files)** | When verified no historical reference remains |
| `archive/scripts_rot_2026-09-05/` | dir | 8 scripts from Sept 2026 rotation (dhaher backtest/optimize, paper daemon, tests, validation, wf_microstructure) | Superseded by current test/validation harness; legacy phase scripts | **Yes (all 8 files)** | When no current script imports or references these |
| `archive/scripts_rot_2026-09-14/` | dir | 9 scripts from Sept 14 2026 rotation (audit_all, backtest_all, diag_phase5, grid_risk, island_scan, phase5_kelly/param, tune_dhaher/risk) | Phase 5 parameter tuning scripts; replaced by current optimization pipeline | **Yes (all 9 files)** | When no current optimization script references these |
| `archive/audit-2026-11-24/` | dir | 1 file: FINAL_VERIFICATION.md | Audit verification output from 2026-11-24 cleanup | **Yes (dir + file)** | When audit cycle superseded by newer verification |
| `archive/root_tidy_2026-12-11/` | dir | Root strays (`.freebuff`, empty `audit_trail.json`, stale `unused` tune-state, stray vitest cache) + `MANIFEST.md` | PR-1 root tidy; nothing deleted | No (untracked at archive time) | When the tidy is accepted; the manifest is the permanent record |
| `archive/docker_entrypoint_2026-12-11/` | dir | Superseded `deploy/docker/scripts/entrypoint.sh` + `NOTE.md` | Two divergent entrypoints; the shipped image ran no migrations. Consolidated on `scripts/entrypoint.sh` | **Yes** | When no Dockerfile, compose file, script, or test references the old path |

---

## Summary counts

- **Total top-level entries:** 13 documented (5 files + 8 directories); `ls archive` shows 23 because untracked working directories are not documented here
- **Total git-tracked files:** 80 (from `git ls-files archive | wc -l`, measured 2026-12-11; `NOTE.md` files added beside archived code are untracked until committed)
- **Git-tracked directories with all contents tracked:** `old-scripts/`, `orphaned_v6.2/`, `root-2026-11-24/`, `root_junk_2026-09-04/`, `scripts_rot_2026-09-05/`, `scripts_rot_2026-09-14/`, `audit-2026-11-24/`
- **Whitelisted in `.gitignore` (lines 150-155):** `REPO_CLEANUP_MANIFEST.md`, `ORPHANS_2026-10-23.md`, `root-2026-11-24/README.md`, `audit-2026-11-24/**`

---

## Retention policy (general)

**Nothing in `archive/` is deleted automatically.** Each entry has a specific retention rule above. The general principle:

> An archive entry may be deleted when **no live code, script, test, or document imports, references, or depends on it**, AND **no audit or rollback scenario requires it as evidence**.

The two manifest files (`REPO_CLEANUP_MANIFEST.md`, `ORPHANS_2026-10-23.md`) are **permanent** — they are the audit trail for the cleanup decisions themselves.

---

## How this was measured

```bash
# List all tracked files in archive/
git ls-files archive

# List archive/ tree structure
ls -la archive/
ls -la archive/old-scripts/
ls -la archive/orphaned_v6.2/
ls -la archive/root-2026-11-24/
ls -la archive/audit-2026-11-24/
ls -la archive/root_junk_2026-09-04/
ls -la archive/scripts_rot_2026-09-05/
ls -la archive/scripts_rot_2026-09-14/

# Read cleanup manifest for classification
cat archive/REPO_CLEANUP_MANIFEST.md

# Verify gitignore whitelist lines
sed -n '150,155p' .gitignore
# Output:
# /archive/*
# !/archive/REPO_CLEANUP_MANIFEST.md
# !/archive/ORPHANS_2026-10-23.md
# !/archive/root-2026-11-24/README.md
# !/archive/audit-2026-11-24/
# !/archive/audit-2026-11-24/**

- **Git-tracked:** `git check-ignore -v archive/ARCHIVE_MANIFEST.md`
# Output: .gitignore:150:/archive/*	archive/ARCHIVE_MANIFEST.md
```

---

## Addendum — 2026-12-01 tidy disposition (appended; generated rows above not rewritten)

The 2026-12-01 working-tree tidy dispositioned 59 tracked files that show as
deleted (`D`) in `git status`. Dispositions, with per-file md5 verification of
HEAD blob content against mirrors:

- **52 files** (`plan/archive/**`, consolidated on 2026-11-26): byte-identical
  mirrors exist under `docs/archive/archive/**` (committed in checkpoint
  `a3251e0b`; working-tree copies accompany the pending tidy commit).
  Left deleted — mirrors are canonical. The `archive/` tree itself is
  unaffected except for `orphaned_v6.2/WAR_PLAN.md` (below).
- **6 files**: banner-only archived copies (body identical after normalizing;
  small `R094`/`R098` consolidation edits in `a3251e0b`):
  `orphaned_v6.2/WAR_PLAN.md`,
  `dashboard/UI_ROADMAP.md`,
  `docs/INTEGRATION_EXECUTION_PLAN.md`,
  `docs/KILL-SWITCH-ACCOUNT-SCOPING-PLAN.md`,
  `docs/QNA_INTEGRATION_MASTER_PROMPT.md`,
  `docs/SUBAGENT_PROMPTS.md`. Left deleted; recovery of the last two is
  documented in `plan/reports/DOC_RECONCILIATION_2026-11-30.md`.
- **1 file**: `assets/qna-icon.svg` — content 100% duplicated by
  `assets/qna-icon(old).svg` (byte-identical; rename recorded in `a3251e0b`);
  no code reference. Left deleted — duplicate.

Per-file decision log: `docs/TIDY_LOG_2026-12-01.md`. Note: the
`docs/archive/archive/` tree (61 files) lives under `docs/`, not `archive/`,
so it is outside this manifest's `archive/` table scope; it is indexed via
`docs/archive/INDEX.md` and the tidy log above.
```

---

## Addendum — 2026-12-11 root tidy disposition

Eleven top-level entries were moved under `archive/` across the 2026-12-11
tidy (four earlier in the day, seven in the final pass). All were untracked or
generated evidence; none is imported by live code.

| Path | Type | What it holds | Why archived |
|------|------|---------------|--------------|
| `archive/temp_audit_2026-12-11/temp_audit/` | dir | Scratch audit probes compiled during finalization | Cited only by historical reports (`plan/reports/FLOWS_ORPHANS_RULES_AUDIT.md`, `rust/MAP.md`); preserved so those citations still resolve by path suffix |
| `archive/reports_2026-12-11/strategy_inventory_batch0.md` | file | Batch-0 strategy inventory (18.7 K) | One-off report; current inventory is `scripts/strategy_inventory.py` output |
| `archive/data_2026-12-11/strategy_campaign_3bp_20261204/` | dir | Dated 3 bps campaign artifacts (1.4 M) | Dated measurement, not a live input |
| `archive/data_2026-12-11/strategy_stats_prefix_fix_20261202/` | dir | Dated prefix-fix statistics (216 K) | Dated measurement |
| `archive/data_2026-12-11/walk_forward_registry_prefix_fix_20261202.json` | file | Dated walk-forward registry snapshot (94 rows) | Superseded by the 2026-11 registry snapshot; not read at runtime |
| `archive/data_2026-12-11/synthetic_ohlcv/` | dir | Synthetic OHLCV fixtures (178 K) | Synthetic data must never be mistaken for observed market history |
| `archive/results_2026-12-11/run_wf_validation_20261202.log` | file | Walk-forward validation log (257 K) | Dated run log; uncited |
| `archive/fedwatch_2026-12-11/` | dir | FedWatch helper removed from root | Superseded; no live importer |
| `archive/scratchpad_evidence_2026-12-11/` | dir | Scratch evidence collected during finalization | Historical evidence only |
| `archive/scripts_2026-12-11/` | dir | Retired generator (`generate_strategies.py`) and one-off scripts | Superseded by `scripts/strategy_inventory.py` and the live registry |
| `archive/dead_modules_2026-12-11/visualization/charts.py` | file | Duplicate chart helper (1.9 K) | Zero importers; live chart path is `engine/visualization/chart_factory.py` |
| `archive/dead_modules_2026-12-11/causal/thesis_guard.py` | file | Second thesis guard (6.3 K) | Zero importers; the live guard is `engine/causal/thesis_drift_guard.py` |
| `archive/templates_2026-12-11/` | dir | `config/mt5_accounts.yaml.example` | Duplicate of the tracked template location; no consumer |

Retention: delete only when no document cites the path and no rollback needs
the measurement. The synthetic fixture tree is retained specifically so it
cannot be re-imported as real data by accident.
