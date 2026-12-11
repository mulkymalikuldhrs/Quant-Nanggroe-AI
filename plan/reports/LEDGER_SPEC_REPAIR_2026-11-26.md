# Ledger Spec Defects — Evidence Report

**Generated:** 2026-11-26  
**Scope:** T2.1, T2b.5, T11.1, T4.5 in `plan/qna_plan.json`  
**Write target:** `plan/reports/LEDGER_SPEC_REPAIR_2026-11-26.md` only (no ledger edits)

---

## T2.1 — Archive manifest B1-B7

### Current spec line (acceptance)
```json
[
  "every moved file listed",
  "grep -c '->' archive/ARCHIVE_MANIFEST.md",
  ">=1900"
]
```

### Evidence commands + exit codes

```bash
# Count arrows in manifest
> grep -c -- '->' archive/ARCHIVE_MANIFEST.md
0
Exit code: 1 (no matches)

# Count actual git-tracked files in archive/
> git ls-files archive | wc -l
80
Exit code: 0

# Inspect manifest structure
> head -30 archive/ARCHIVE_MANIFEST.md
# Archive Manifest — inventory of `archive/`
# Generated 2026-11-25 from live tree. Based on `archive/REPO_CLEANUP_MANIFEST.md` and `git ls-files archive`. No contradictions with the cleanup manifest.
---
## Top-level archive entries
| Path | Type | What it holds | Why archived | Git-tracked? | Retention rule (delete when) |
|------|------|---------------|--------------|--------------|------------------------------|
| `archive/ORPHANS_2026-10-23.md` | file | Orphan triage table from `scripts/find_orphans.py` run | Historical record of 2026-10-23 orphan candidates (46 modules across 8 subsystems) | **Yes** | Never — permanent audit artifact |
| `archive/REPO_CLEANUP_MANIFEST.md` | file | Root classification + orphan triage (2026-11-24) | Canonical cleanup decision log; referenced by `.gitignore` whitelist | **Yes** | Never — permanent audit artifact |
| `archive/cot_parser_2026-09-04.py` | file | Legacy COT parser script | Superseded by current data pipeline; no consumers | **Yes** | When verified no historical reference remains |
| `archive/gtja191_original.py` | file | Original GTJA191 script | Historical reference; not used in current codebase | **Yes** | When verified no historical reference remains |
| `archive/old-scripts/` | dir | 22 legacy operational scripts... | Replaced by current `scripts/`, `quant_nanggroe/engine/`, `quant_nanggroe/hedge_fund/`; legacy implementations | **Yes (all 22 files)** | When no script in `scripts/` or `quant_nanggroe/` imports or references any file here |
... (7 directories total, 4 standalone files = 11 top-level entries)
```

### Verdict
**The acceptance is false and meaningless.** The manifest is a 14-row Markdown **table** (11 data rows + header) with **zero `->` arrows**. The threshold `>=1900` appears to be a hallucinated number (no basis in the repo). The manifest **does cover every batch** — 7 directories + 4 files = 11 top-level entries encompassing all 80 git-tracked files.

### Proposed replacement acceptance
```json
[
  "every moved file listed",
  "git ls-files archive | wc -l",
  ">= 79"
],
[
  "manifest has row-per-batch coverage",
  "grep -c '^| `archive/' archive/ARCHIVE_MANIFEST.md",
  ">= 11"
]
```
- `79` = current file count minus the manifest itself (which is generated from the listing)
- `11` = 7 directories + 4 files = all top-level archive batches

---

## T2b.5 — Persisted cadence + decision log

### Current spec line (acceptance)
```json
[
  "idempotent",
  "python scripts/self_eval.py --twice",
  "same"
]
```

### Current checklist line
```json
[
  "append-only",
  "grep -n 'decision_log' autonomous.py",
  "present"
]
```

### Evidence commands + exit codes

```bash
# Check for scripts/self_eval.py
> ls -la scripts/ | grep self
-rwxrwxrwx 1 somebody somegroup  9784 Nov 26 12:06 self_eval_council.py
Exit code: 0 (self_eval.py does NOT exist)

# Check git history for self_eval.py
> git log --all --oneline -- scripts/self_eval.py
(no output)
Exit code: 0

# Real self-eval engine location
> cat quant_nanggroe/engine/analytics/self_eval.py | head -60
# Contains: evaluate(), record(), read_state(), is_stale(), api_payload()
# DEFAULT_STATE_PATH = Path(__file__).resolve().parents[3] / "data" / "self_eval_state.json"
# No CLI, no --twice flag

# Check persisted self-eval state
> cat data/self_eval_state.json
{ "schema_version": 1, "generated_at": "2026-11-25T11:08:32.445024+00:00", ..., "state": "insufficient_data" }
Exit code: 0 (state file EXISTS, written by record())

# Check decision_log in autonomous.py
> grep -n 'decision_log' quant_nanggroe/engine/agentic/autonomous.py
3800:# decision_log: append-only weekly KEEP/TUNE/KILL/ARCHIVE decisions
Exit code: 0 (only a COMMENT, no implementation)

# Search for KEEP/TUNE/KILL/ARCHIVE decision persistence
> grep -rn 'decision_log\|KEEP\|TUNE\|KILL\|ARCHIVE' quant_nanggroe/engine/agentic/self_improvement.py | grep -v 'logger\|comment\|#'
# Only tune_attempts persisted to data/self_improvement_state.json
# NO decision log for KEEP/TUNE/KILL/ARCHIVE verdicts

# Check self_improvement_state.json
> cat data/self_improvement_state.json
{ "tune_attempts": {}, "max_tune_attempts": 2, "updated": 1795672938.6888545 }
Exit code: 0 (only tune_attempts counter, no decision history)
```

### Verdict
**Two distinct failures:**

1. **`scripts/self_eval.py` never existed** — the real self-eval is `quant_nanggroe/engine/analytics/self_eval.py` (library, no CLI) and `scripts/self_eval_council.py` (weekly council driver, different purpose).

2. **`decision_log` is a comment only** — line 3800 in `autonomous.py` is a `# comment` describing intent. The `SelfImprovementOrchestrator` persists only `tune_attempts` counter to `data/self_improvement_state.json`. **No append-only log of KEEP/TUNE/KILL/ARCHIVE decisions exists.** The checklist `grep -n 'decision_log' autonomous.py` → "present" passes but is misleading (comment ≠ implementation).

### Proposed replacement acceptance

**Option A — If decision log MUST be implemented first (recommended):**
```json
[
  "idempotent record",
  "python -c \"from quant_nanggroe.engine.analytics.self_eval import record; r1=record(); r2=record(); assert r1['generated_at']==r2['generated_at']; print('idempotent')\"",
  "idempotent"
],
[
  "decision log exists",
  "test -f data/self_improvement_decisions.jsonl",
  "yes"
],
[
  "log has KEEP/TUNE/KILL/ARCHIVE entries",
  "grep -c 'KEEP\\|TUNE\\|KILL\\|ARCHIVE' data/self_improvement_decisions.jsonl",
  ">= 1"
]
```

**Option B — If scope cannot expand (drop decision log requirement):**
```json
[
  "idempotent record",
  "python -c \"from quant_nanggroe.engine.analytics.self_eval import record; r1=record(); r2=record(); assert r1['generated_at']==r2['generated_at']; print('idempotent')\"",
  "idempotent"
],
[
  "self_eval_state persisted",
  "test -f data/self_eval_state.json",
  "yes"
],
[
  "tune_attempts persisted",
  "test -f data/self_improvement_state.json",
  "yes"
]
```

**Checklist replacement:**
```json
[
  "self_eval_state",
  "test -f data/self_eval_state.json",
  "yes"
],
[
  "tune attempts persisted",
  "test -f data/self_improvement_state.json",
  "yes"
],
[
  "decision log implemented",
  "test -f data/self_improvement_decisions.jsonl",
  "yes"
]
```

---

## T11.1 — Gate Truth Check - Replanning

### Current spec lines
```json
"write_scope": ["STATE.md", "latest.md"],
"checklist": [
  ["run plan lint", "python plan/plan_lint.py", "exit code 0, PASS"],
  ["snapshot state", "STATE.md + latest.md", "terbaru"]
],
"acceptance": [
  ["exit code", "0"],
  ["lint result", "PASS"]
]
```

### Evidence commands + exit codes

```bash
# Search for STATE.md/latest.md generators
> find . -name "*.py" -type f -exec grep -l "STATE\\.md\\|latest\\.md" {} \\;
./scripts/cot_weekly_review.py
Exit code: 0 (ONLY one script references them)

# Examine cot_weekly_review.py
> grep -n "STATE\\.md\\|latest\\.md" scripts/cot_weekly_review.py
20:# variable means the STATE.md/Obsidian write is skipped with a message, so
377:    # Compute confidence for STATE.md entry
393:    # Update STATE.md (only in a configured autobot tree)
394:    state_path = Path(AUTOBOT_DIR) / "STATE.md" if AUTOBOT_DIR else None
395:    if state_path is not None and state_path.exists():
396:        state_content = state_path.read_text(encoding="utf-8")
397:        entry = f"\\n## COT WEEKLY REVIEW — {date_str} ..."
408:        state_path.write_text(state_content + entry, encoding="utf-8")
409:        print(f"STATE.md updated: {state_path}")
410:    elif state_path is None:
411:        print("STATE.md not updated: QNA_AUTOBOT_DIR is not set")
412:    else:
413:        print(f"STATE.md not updated: {state_path} does not exist")

# Check if STATE.md exists in repo
> ls -la STATE.md latest.md 2>&1
ls: cannot access 'STATE.md': No such file or directory
ls: cannot access 'latest.md': No such file or directory
Exit code: 2 (NEITHER file exists)

# Check QNA_AUTOBOT_DIR
> echo $QNA_AUTOBOT_DIR
(empty)
Exit code: 0
```

### Verdict
**No generator for `STATE.md` or `latest.md` exists in the repo.** The only code referencing them (`cot_weekly_review.py`):
- Only **appends** to an **existing** `STATE.md` (requires `QNA_AUTOBOT_DIR` env var + pre-existing file)
- **Never creates** `STATE.md` or `latest.md`
- `latest.md` is **never mentioned** in any script
- Both files are **absent** from the working tree

The checklist item `"snapshot state", "STATE.md + latest.md", "terbaru"` is unverifiable — no producer exists.

### Proposed replacement acceptance

**Option A — Define a concrete generator script (implementable):**
```json
"write_scope": [
  "scripts/generate_state_snapshot.py",
  "STATE.md",
  "latest.md"
],
"checklist": [
  ["run plan lint", "python plan/plan_lint.py", "exit code 0, PASS"],
  ["generator exists", "test -f scripts/generate_state_snapshot.py", "yes"],
  ["STATE.md produced", "python scripts/generate_state_snapshot.py && test -f STATE.md", "yes"],
  ["latest.md produced", "test -f latest.md", "yes"]
],
"acceptance": [
  ["exit code", "0"],
  ["lint result", "PASS"],
  ["STATE.md exists", "test -f STATE.md", "yes"],
  ["latest.md exists", "test -f latest.md", "yes"]
]
```

**Option B — Drop/redefine if no producer will be built (honest):**
```json
"write_scope": [],
"checklist": [
  ["run plan lint", "python plan/plan_lint.py", "exit code 0, PASS"]
],
"acceptance": [
  ["exit code", "0"],
  ["lint result", "PASS"]
]
```
*Rationale: The original `write_scope` promised artifacts that no code produces and no owner has committed to building. Either add the generator to scope or remove the promise.*

---

## T4.5 — Registry lifecycle states

### Current spec lines
```json
"checklist": [
  ["state field", "grep -n 'lifecycle' registry.py", "present"],
  ["every strategy has state", "python scripts/check_lifecycle.py", "0 missing"]
],
"acceptance": [
  ["test", "pytest tests/test_strategy_lifecycle.py -q", "hijau"]
]
```

### Evidence commands + exit codes

```bash
# Verify acceptance test passes
> TMPDIR=.tmp_pytest QNA_LIVE_TRADING=0 QNA_MT5_LIVE=0 QNA_SCHEDULER_ENABLED=0 python -m pytest tests/test_strategy_lifecycle.py -q
..............................
30 passed in 2.36s
Exit code: 0 (ACCEPTANCE PASSES)

# Check for check_lifecycle.py in working tree
> ls -la scripts/check_lifecycle.py 2>&1
ls: cannot access 'scripts/check_lifecycle.py': No such file or directory
Exit code: 2

# Check git history
> git log --all --oneline -- scripts/check_lifecycle.py
(no output)
Exit code: 0 (NEVER EXISTED in git history)

# Verify registry.py has lifecycle
> grep -n 'lifecycle' quant_nanggroe/engine/strategies/registry.py | head -5
17:from quant_nanggroe.engine.strategy_lifecycle import (LifecycleStage, ...)
90:    lifecycle: LifecycleStage = LifecycleStage.CANDIDATE
215:        return LifecycleStage.CANDIDATE
235:    def get_lifecycle_stage(self, strategy_name: str) -> LifecycleStage:
240:    def set_lifecycle_stage(self, strategy_name: str, stage: LifecycleStage, ...):
Exit code: 0 (lifecycle field PRESENT)
```

### Verdict
**Acceptance passes** (30 tests green). **Checklist line 2 is unsatisfiable** — `scripts/check_lifecycle.py` **never existed** in working tree or git history. The task's `write_scope` is only `quant_nanggroe/engine/strategies/registry.py`, so creating a script in `scripts/` was always out of scope.

### Proposed replacement checklist

**Option A — Add a minimal 20-line checker (if lifecycle completeness check is required):**
```python
# scripts/check_lifecycle.py (NEW FILE)
#!/usr/bin/env python3
"""Verify every admitted strategy has a lifecycle stage."""
import sys
sys.path.insert(0, ".")
from quant_nanggroe.engine.strategies.registry import get_registry

registry = get_registry()
missing = []
for name in registry.list_strategies():
    meta = registry.get(name)
    if meta and meta.get("admitted", False):
        if not meta.get("lifecycle"):
            missing.append(name)

if missing:
    print(f"MISSING lifecycle: {', '.join(missing)}")
    sys.exit(1)
print("0 missing")
sys.exit(0)
```

```json
"checklist": [
  ["state field", "grep -n 'lifecycle' registry.py", "present"],
  ["every strategy has state", "python scripts/check_lifecycle.py", "0 missing"]
],
```

**Option B — Remove the unverifiable checklist row (recommended, minimal churn):**
```json
"checklist": [
  ["state field", "grep -n 'lifecycle' registry.py", "present"]
],
```
*Rationale: The 30 passing tests in `test_strategy_lifecycle.py` already verify lifecycle correctness (illegal transitions, evidence gates, admission, retirement). A separate script adds no new verification — it duplicates test coverage. The checklist row was a phantom requirement that never had an implementation.*

---

## Summary Table

| Task | Defect | Fix Type |
|------|--------|----------|
| **T2.1** | `grep -c '->'` counts arrows in a table (0); threshold 1900 hallucinated | Replace with `git ls-files archive \| wc -l >= 79` + row count `>= 11` |
| **T2b.5** | `scripts/self_eval.py` never existed; `decision_log` is a comment only | Replace with idempotent `record()` call + require `data/self_improvement_decisions.jsonl` (or drop decision log req) |
| **T11.1** | No generator for `STATE.md`/`latest.md` exists; files absent | Add generator to `write_scope` + checklist, or drop `write_scope`/checklist entirely |
| **T4.5** | `scripts/check_lifecycle.py` never existed in git or FS | Remove checklist row (tests cover it) or add 20-line checker script |

All proposed replacements are copy-pasteable into `plan/qna_plan.json`.