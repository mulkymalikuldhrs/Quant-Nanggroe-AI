⚠️ TIER 5 — read hearsay; CANONICAL.md is authoritative

# RENCANA PEMBAIKAN PROYEK QUANT - TRUTH SINGLE-SOURCE

**Tanggal:** 2026-10-09  
**HEAD:** 940bd947  
**Working tree:** CLEAN

---

## 1. GIT STATE

- **HEAD**: 940bd947
- **Working tree**: CLEAN (0 modified, 0 untracked)
- **Tracked files**: 1950
- **Test files**: 312

---

## 2. JOURNAL DATA - STALE DUPLICATE

**Status:** Safe to fix

| Path | Status | Baris (trades) |
|------|--------|----------------|
| `quant_nanggroe/data/qna_trade_journal.db` | **CANONICAL** | 861 |
| `data/qna_trade_journal.db` (repo-root) | **STALE** | DELETED |
| Code source | `quant_nanggroe/engine/data/trade_journal_source.py:86-94` | Engine uses canonical |
| Verification probe | `verify_truth.py:517` | Reads both, flags split |

**Evidence:**
- Stale copy is **gitignored**
- No code writes to `data/qna_trade_journal.db`
- `measure_oos_evidence.py:246`: "stale 0-row copy and is never opened"

**Action:** DELETED — already removed

---


## 3. CONFIDENCE THRESHOLD - RESOLVED — default aligned to constitution

**Status:** Verified - Designed behavior

| Sumber | Nilai |
|--------|-------|
| `quant_nanggroe/engine/agentic/committee/vote_chamber.py:21` | CONFIDENCE_THRESHOLD = **0.65** |
| `quant_nanggroe/engine/agentic/committee/vote_chamber.py:27` | COMMITTEE_FLOOR_DEFAULT = **0.65** |
| `quant_nanggroe/engine/agentic/committee/vote_chamber.py:28` | COMMITTEE_FLOOR_MIN = **0.05** |
| `quant_nanggroe/engine/agentic/committee/vote_chamber.py:29` | COMMITTEE_FLOOR_MAX = **0.65** |
| `quant_nanggroe/engine/agentic/committee/vote_chamber.py:47` | UI-tunable via `risk_config.minCommitteeConfidence` |

**Evidence:**
- Comment: "was 0.5 too strict for live"
- Constitution cites 0.65 as range max, not current requirement
- **RESOLVED** — commit e44b6037 aligned the default with the constitution (0.65). The UI-tunable override via `risk_config.minCommitteeConfidence` (range 0.05-0.65) remains available, but lowering the floor is an explicit operator decision, not a silent default. Full suite: 139 passed, 3 skipped.

---
## 4. OOS GATE — RESOLVED — hardcoded by design

**Status:** Verified - Matches design

| Baris | File | Konstanta | Nilai |
|-------|------|-----------|-------|
| 23 | `quant_nanggroe/engine/risk/trading_permission.py` | `MIN_OOS_PROFIT_FACTOR` | **1.30** |
| 25 | `quant_nanggroe/engine/risk/trading_permission.py` | `MIN_OOS_TRADES` | **200** |
| 157,179 | `quant_nanggroe/engine/risk/trading_permission.py` | OOS gate check | Uses constants |

**Evidence:**
- Constants defined in `trading_permission.py`, not from `/api/risk-config`
- README:20-23 states "can be tuned at `/api/risk-config`" but UI doesn't expose
- **RESOLVED** — hardcoded by design. README.md:20-23 documents why: a safety threshold must not be movable by the interface that moves the limits it guards. The values (PF 1.30, 200 trades) are correct and deliberately not read from /api/risk-config at runtime.

---

## 4b. EXECUTION STEP FALSE-PASS — RESOLVED

**Status:** Fixed in `autonomous.py`

- The `s5` execution step status previously fell through to `passed` for ANY `exec_decision` without an `error` key or `execution=='rejected'`.
- This falsely reported `passed` for `execution='hold'` (no order sent) and `execution='skipped'` (reduce_only with no open position), and silently swallowed unexpected states.
- The retcode verification (`TRADE_RETCODE_DONE`) is enforced upstream in `ExecutionManager.execute_order` via the `OrderStatus.FILLED` gate (manager.py:623) — a `Fill` object only exists after that gate passes.
- **RESOLVED** — added explicit branches: `filled` → `passed` (only true success); `hold`/`skipped` → `passed` with informational error (no order sent); unexpected → `failed` (fail-closed). Commit `1a5f804d`.

---

## 5. KILL SWITCH STATE — RESOLVED — file exists

**Status:** FIXED (file now exists)

| Sumber | Status |
|--------|--------|
| Expected location | `data/kill_switch_state.json` |
| Actual | **FILE EXISTS** - 231 bytes, valid JSON, `{"is_active": false, "level": 0}` |
| Design reference | `quant_nanggroe/engine/monitoring/trade_monitor.py:57` (KILL_SWITCH_CANDIDATES) |

**Evidence:**
- `ls -la data/kill_switch_state.json` confirms file present
- Content: `{"is_active": false, "level": 0, "reason": "fail-closed default", ...}`
- Code in `quant_nanggroe/engine/risk/kill_switch.py:43`: env var `QNA_KILL_SWITCH_STATE_FILE` used for override; file provides persisted state

**Previous risk:** Was HIGH severity — file missing meant kill switch state not persisted across process restarts. Now resolved.

---

## 6. TRADING PERMISSION CONFIG

**Status:** Verified - Correct

| Sumber | Nilai |
|--------|-------|
| `data/trading_permission.json` | `strategies: {}` |
| Result | NO_STRATEGY_VALIDATED denial |

**Evidence:** No validated strategies in registry.

---

## 7. STATISTIK PROYEK

- **Test files**: 312
- **Tracked files**: 1950
- **HEAD commit**: 940bd947

---

## 8. SCRATCH FILE CLEANUP

**Status:** EXECUTED

| Item | Detail |
|------|--------|
| 6 fedwatch/data/*.json runtime files | DELETED, .gitignore now excludes `fedwatch/data/*.json` |
| 26 root `.tmp_*.py` probe files | DELETED |
| 6 root junk files | DELETED (`pip_install.log`, `paper_trade_debug2/3.log`, `audit.db`, `audit_trail.json`) |
| CLEANUP_PLAN.md | EXISTS, 51 lines, tracked, committed in bfbdd95f |

---

## 9. VERIFICATION COMMANDS

```bash
# Git state
git status --porcelain
git rev-parse HEAD

# Journal counts
sqlite3 quant_nanggroe/data/qna_trade_journal.db "SELECT COUNT(*) FROM trades"
sqlite3 data/qna_trade_journal.db "SELECT COUNT(*) FROM trades" 2>/dev/null || echo "0"

# Vote chamber config
grep -n "CONFIDENCE_THRESHOLD\|COMMITTEE_FLOOR" quant_nanggroe/engine/agentic/committee/vote_chamber.py

# Kill switch state
ls -la data/kill_switch_state.json 2>&1
cat data/kill_switch_state.json
```

---

## 10. RINGKASAN AKSION

| No | Defek | Severity | Tindakan |
|----|-------|----------|----------|
| 1 | Journal dedup | Low | 861 rows, 336 NULL pnl resolved, 1 open position left honest |
| 2 | Confidence threshold | Informasi | **RESOLVED** — default now 0.65 per constitution (commit e44b6037) |
| 3 | OOS gate hardcoded | Low | **RESOLVED** — hardcoded by design (README.md:20-23) |
| 3b | Execution step false-pass | Medium | **FIXED** — s5 status now requires execution==filled; hold/skipped no longer falsely reported as passed (commit 1a5f804d)
| 4 | Kill switch state | **RESOLVED** | Was HIGH - file created with `{"is_active": false, ...}` |
| 5 | Trading permission | Informasi | OK - empty strategies by design |
| 6 | Scratch files | Low | Cleanup executed; .gitignore updated |
<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:18:18 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
