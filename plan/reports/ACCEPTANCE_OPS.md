# ACCEPTANCE_OPS.md — Re-acceptance Evidence for Blocked Ops Tasks

Generated: 2026-11-24
Repo: C:/qna_main (branch reconstruct_rust)

---

## Summary Table

| Task | Title | Verdict | Key Finding |
|------|-------|---------|-------------|
| T9.2 | Dashboard readiness | **FAIL** | No `/api/readiness` route; no dashboard readiness panel; node_modules absent |
| T10.1 | Weekly maintenance cadence | **FAIL** | No maintenance.md runbook; no cadence script; no evidence artifact |
| T10.3 | Weekly docs drift audit | **FAIL** | No `docs_drift_audit.py` script; no drift audit artifact |
| T10.4 | Weekly self-eval review + council 6 | **FAIL** | Self-eval runs but "insufficient_data"; no council-6 artifacts |
| T10.5 | Monthly full 50-agent council | **FAIL** | No 50-agent council script; no WAVE council reports |
| T10.7 | Weekly readiness delta | **FAIL** | No `--diff` mode; no delta script; no delta artifact |
| T11.1 | Gate Truth Check - Replanning | **NOT-REPRODUCIBLE** | plan_lint PASS but STATE.md/latest.md on lost D: drive |

---

## Per-Task Evidence

### T9.2 — Dashboard Readiness

**Acceptance criteria** (from plan):
- `cd dashboard && npx vitest run readiness` → hijau
- Dashboard readiness panel present (`grep -rn 'readiness' dashboard/src`)
- Real numbers end-to-end: API handler + UI consumer

**Evidence**:

1. **API side — NO readiness endpoint exists**
```bash
$ grep -rn "readiness" /c/qna_main/quant_nanggroe/api/ --include="*.py"
(no output, exit code 1)
```

2. **Dashboard UI side — NO readiness panel**
```bash
$ grep -rn "readiness" /c/qna_main/dashboard/src/ --include="*.ts" --include="*.tsx"
(no output, exit code 1)
```

3. **Dashboard node_modules absent — cannot run vitest**
```bash
$ ls -la /c/qna_main/dashboard/node_modules 2>/dev/null || echo "No node_modules"
No node_modules
```

4. **API readiness_score.py works (verified via TestClient-style call)**
```bash
$ cd /c/qna_main && python scripts/readiness_score.py
CAPITAL READINESS -- evidence only, no network

CRITERION                                   PTS/MAX  GATE  EVIDENCE
--------------------------------------------------------------------------------------------------------------
oos_profit_factor>=1.30 (net basis)           20/20  PASS  ...
oos_trades>=200 (net basis)                   15/15  PASS  ...
admitted strategy clears OOS bar              20/20  PASS  ...
no open capital-blocking gap                  20/20  PASS  ...
TRUTH.md capital verdict                       0/10  FAIL  ...
kill-switch module present                      5/5  -     ...
kill-switch test coverage                       5/5  -     ...
circuit-breaker module present                  5/5  -     ...
circuit-breaker test coverage                   5/5  -     ...
OOS sample depth                             2.53/5  -     ...
OOS profit-factor margin                        5/5  -     ...
plan evidence hygiene                           5/5  -     ...
--------------------------------------------------------------------------------------------------------------
SCORE: 107.53/120
MISSING EVIDENCE: none
CAPITAL: NO-GO
```

5. **Artifact `data/readiness.json` exists and is current**
```bash
$ cat /c/qna_main/data/readiness.json | head -5
{
  "score": 107.53,
  "max_score": 120.0,
  "verdict": "CAPITAL: NO-GO",
  "hard_gates_ok": false,
  ...
}
```

**Verdict: FAIL** — The readiness **scorer** works and produces real numbers, but there is **no API route** (`/api/readiness`) serving it, **no dashboard panel** consuming it, and **no vitest test** for it. The UI side is unbuilt (node_modules absent). The acceptance requires "end to end" wiring which does not exist.

---

### T10.1 — Weekly Maintenance Cadence

**Acceptance criteria**:
- `test -f docs/runbooks/maintenance.md` → yes
- 7 weekly cadence items in the runbook (`grep -c 'weekly' docs/runbooks/maintenance.md` → 7)

**Evidence**:

```bash
$ ls -la /c/qna_main/docs/runbooks/ 2>/dev/null
(no output, exit code 2)

$ ls -la /c/qna_main/docs/ | grep -i maintenance
(no output)

$ grep -rn "weekly.*maintenance\|maintenance.*weekly" /c/qna_main/scripts/ --include="*.py"
(no output)
```

**Verdict: FAIL** — No runbook exists, no cadence script exists, no `docs/WEEKLY_MAINTENANCE.md` artifact exists.

---

### T10.3 — Weekly Docs Drift Audit

**Acceptance criteria**:
- `python scripts/docs_drift_audit.py` → exit 0
- Writes `audit/docs-drift.md`

**Evidence**:

```bash
$ find /c/qna_main -name "*.py" -exec grep -l "docs_drift\|drift_audit" {} \;
(no output)

$ ls -la /c/qna_main/scripts/ | grep -i drift
(no output)

$ ls -la /c/qna_main/audit/ 2>/dev/null
(no output, exit code 2)

$ ls -la /c/qna_main/docs/ | grep -i drift
(no output)
```

Only reference found is in archived inventory:
```bash
$ grep -rn "DOCS_DRIFT_AUDIT" /c/qna_main/
/c/qna_main/plan/archive/plan-reports-2026-11/MD_INVENTORY.md:1278:| 1266 | `docs/DOCS_DRIFT_AUDIT.md` | 5 | 215 | no | Docs drift audit |
```

**Verdict: FAIL** — The script `scripts/docs_drift_audit.py` does not exist. No audit artifact exists. The acceptance command cannot be run.

---

### T10.4 — Weekly Self-Eval Review + Council 6

**Acceptance criteria**:
- `audit/self-eval-weekly.md` exists
- `audit/council-weekly.md` exists
- Decision log appended

**Evidence**:

1. **Self-eval engine + API route EXIST and are wired**
```bash
$ cat /c/qna_main/quant_nanggroe/engine/analytics/self_eval.py | head -60
# Contains: evaluate(), record(), api_payload(), DEFAULT_STATE_PATH = .../data/self_eval_state.json

$ cat /c/qna_main/quant_nanggroe/api/routes/self_eval.py
# GET /self-eval endpoint, returns measured record or "insufficient_data"
```

2. **Self-eval runs but reports "insufficient_data" (needs MT5/live data)**
```bash
$ cd /c/qna_main && python -c "
from quant_nanggroe.engine.journal_sync import read_trades
from quant_nanggroe.engine.analytics.self_eval import evaluate
import json
trades = read_trades()
result = evaluate(trades)
print(json.dumps(result, indent=2, default=str)[:500])"
# Output:
{
  "schema_version": 1,
  "state": "insufficient_data",
  "reason": "1 of 1 strategies below 10 samples: ['momentum_breakout_strategy']",
  "strategies": {
    "momentum_breakout_strategy": {
      "state": "insufficient_data",
      "n_trades": 5,
      ...
    }
  }
}
```
The journal has only 9 trades total (5 in window), below the `min_samples=10` threshold.

3. **Council scripts exist but are NOT the "council 6"**
```bash
$ cat /c/qna_main/scripts/council_baseline_scan.py
# Buy&hold baseline vs crypto drift — produces data/baseline_expectancy.json

$ cat /c/qna_main/scripts/council_expectancy_scan.py
# Expectancy scan — produces data/council_expectancy.json
```
These are "alpha-vs-beta" follow-ups, not the 6-agent weekly council.

4. **Required artifacts ABSENT**
```bash
$ ls -la /c/qna_main/audit/ 2>/dev/null || echo "No audit dir"
No audit dir

$ ls -la /c/qna_main/docs/ | grep -i council
(no output)
```

**Verdict: FAIL** — Self-eval infrastructure exists and is wired (API route + engine), but it produces "insufficient_data" because the journal lacks live/MT5 trades. The council-6 artifacts (`audit/self-eval-weekly.md`, `audit/council-weekly.md`, `docs/COUNCIL_6.md`) do not exist.

---

### T10.5 — Monthly Full 50-Agent Council

**Acceptance criteria**:
- `audit/WAVE{1,2,3}_COUNCIL_REPORT.md` exist
- All verdicts present (consensus gate)

**Evidence**:

```bash
$ find /c/qna_main -name "WAVE*_COUNCIL_REPORT.md" 2>/dev/null
(no output)

$ grep -rn "50.agent\|50_agent\|fifty.agent" /c/qna_main/scripts/ --include="*.py"
(no output)

$ ls -la /c/qna_main/scripts/ | grep -i council
-rwxrwxrwx 1 somebody somegroup  2660 Nov 24 00:48 council_baseline_scan.py
-rwxrwxrwx 1 somebody somegroup  3650 Nov 24 00:48 council_expectancy_scan.py
```

**Verdict: FAIL** — No 50-agent council script exists. The two council scripts are alpha-vs-beta baselines, not a monthly 50-agent consensus process. No WAVE council reports exist.

---

### T10.7 — Weekly Readiness Delta

**Acceptance criteria**:
- `python scripts/readiness_score.py --diff` → reported
- Writes `audit/readiness-weekly.md`

**Evidence**:

```bash
$ cd /c/qna_main && python scripts/readiness_score.py --diff
usage: readiness_score.py [-h] [--root ROOT] [--json] [--out OUT]
readiness_score.py: error: unrecognized arguments: --diff

$ grep -rn "readiness.*delta\|delta.*readiness" /c/qna_main/scripts/ --include="*.py"
(no output)

$ ls -la /c/qna_main/audit/ 2>/dev/null || echo "No audit dir"
No audit dir

$ ls -la /c/qna_main/docs/ | grep -i readiness
(no output)
```

**Verdict: FAIL** — The `readiness_score.py` script has **no `--diff` option**. No delta script exists. No `audit/readiness-weekly.md` or `docs/READINESS_DELTA.md` artifact exists.

---

### T11.1 — Gate Truth Check - Replanning

**Acceptance criteria**:
- `python plan/plan_lint.py` → exit code 0, PASS
- `STATE.md` + `latest.md` snapshots exist (terbaru)

**Evidence**:

1. **plan_lint.py RUNS and PASSES**
```bash
$ cd /c/qna_main && python plan/plan_lint.py
PLAN LINT — 110 tasks, 56 done, 18 waves, 12 domains
ERRORS: 0  WARNINGS: 122
...
RESULT: PASS
```

2. **STATE.md and latest.md are NOT in this repo (on lost D: drive)**
```bash
$ ls -la /c/qna_main/STATE.md /c/qna_main/latest.md 2>&1
ls: cannot access '/c/qna_main/STATE.md': No such file or directory
ls: cannot access '/c/qna_main/latest.md': No such file or directory

$ grep -rn "STATE.md\|latest.md" /c/qna_main/scripts/ --include="*.py" | head -5
/c/qna_main/scripts/cot_weekly_review.py:394:    state_path = Path(AUTOBOT_DIR) / "STATE.md" if AUTOBOT_DIR else None
# Requires QNA_AUTOBOT_DIR env var pointing to D:/Obsidian/_autonomous-core
```

The plan's `done_evidence` for T11.1 explicitly lists:
```json
"done_evidence": [
  "D:/Obsidian/_autonomous-core/STATE.md",
  "D:/Obsidian/_autonomous-core/latest.md"
]
```
These paths are on the **corrupted D: volume** and cannot be verified from this clone.

3. **verify_truth.py --check FAILS (stale)**
```bash
$ cd /c/qna_main && python scripts/verify_truth.py --check
TRUTH.md STALE — repo state changed. Run: python scripts/verify_truth.py
```

**Verdict: NOT-REPRODUCIBLE** — The gate command (`plan_lint`) executes and passes, but the **required evidence artifacts (STATE.md, latest.md) reside on the lost D: drive** and are not present in this repository. The task cannot be re-accepted without regenerating those files in their expected location (which requires the D: vault access).

---

## Ledger Instructions

Exact `done_evidence` strings each task would need to pass re-acceptance:

### T9.2
```json
"done_evidence": [
  "curl -s http://localhost:8000/api/readiness | jq '.score, .verdict'  # API endpoint returns real numbers",
  "cd dashboard && npx vitest run readiness --reporter=verbose 2>&1 | tail -20  # UI test passes",
  "grep -rn 'readiness' dashboard/src/app/  # Panel component exists"
]
```

### T10.1
```json
"done_evidence": [
  "test -f docs/runbooks/maintenance.md && echo EXISTS",
  "grep -c 'weekly' docs/runbooks/maintenance.md  # → 7",
  "cat docs/runbooks/maintenance.md  # Shows 7 weekly cadence items with commands"
]
```

### T10.3
```json
"done_evidence": [
  "python scripts/docs_drift_audit.py  # exit 0",
  "test -f audit/docs-drift.md && cat audit/docs-drift.md  # Report exists",
  "grep -c 'contradiction\\|stale\\|drift' audit/docs-drift.md  # Shows findings"
]
```

### T10.4
```json
"done_evidence": [
  "test -f audit/self-eval-weekly.md && cat audit/self-eval-weekly.md",
  "test -f audit/council-weekly.md && cat audit/council-weekly.md",
  "grep -c 'DECISION\\|decision' audit/council-weekly.md  # Decision log appended"
]
```

### T10.5
```json
"done_evidence": [
  "test -f audit/WAVE1_COUNCIL_REPORT.md && cat audit/WAVE1_COUNCIL_REPORT.md",
  "test -f audit/WAVE2_COUNCIL_REPORT.md && cat audit/WAVE2_COUNCIL_REPORT.md",
  "test -f audit/WAVE3_COUNCIL_REPORT.md && cat audit/WAVE3_COUNCIL_REPORT.md",
  "grep -c 'VERDICT\\|verdict' audit/WAVE*_COUNCIL_REPORT.md  # All verdicts present"
]
```

### T10.7
```json
"done_evidence": [
  "python scripts/readiness_score.py --diff  # Reports delta",
  "test -f audit/readiness-weekly.md && cat audit/readiness-weekly.md",
  "grep -E 'score|delta|change' audit/readiness-weekly.md  # Shows delta vs previous"
]
```

### T11.1
```json
"done_evidence": [
  "python plan/plan_lint.py  # exit 0, PASS",
  "test -f STATE.md && head -30 STATE.md  # Snapshot exists",
  "test -f latest.md && head -30 latest.md  # Snapshot exists",
  "grep -c 'PASS\\|FAIL' STATE.md  # Gate results recorded"
]
```

---

## Final Determination

| Task | Can be fixed in-repo? | Blocker |
|------|----------------------|---------|
| T9.2 | YES — add `/api/readiness` route + dashboard panel | Requires API + UI work |
| T10.1 | YES — create runbook + cadence script | Pure documentation/scripting |
| T10.3 | YES — implement `docs_drift_audit.py` | New script needed |
| T10.4 | PARTIAL — self-eval works; council-6 needs implementation | Needs live/MT5 data for meaningful self-eval; council script missing |
| T10.5 | NO — 50-agent council is major feature | Requires 50-agent skill + orchestration |
| T10.7 | YES — add `--diff` to readiness_score.py + delta script | Small script enhancement |
| T11.1 | NOT-REPRODUCIBLE — depends on D: vault access | External dependency; cannot verify from this clone |

**No task currently meets its acceptance criteria.** The three that are locally fixable (T9.2, T10.1, T10.3, T10.7) require new code/artifacts. T10.4 needs live data. T10.5 is a major feature. T11.1 is blocked on external vault access.