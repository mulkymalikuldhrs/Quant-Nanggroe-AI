# Archive Recovery Evidence Report — 2026-11-26

## Executive Summary

**T2.4 (Archive batches): UNRECOVERABLE** — The three archive directories specified in the task (`archive/superseded-2026-10-23`, `archive/harness-mirrors-2026-10-23`, `archive/verdicts-2026-10-23`) do not exist in git history at any commit. No objects to restore.

**T2.6 (Move USD dumps + CLAUDE pointer): PARTIALLY RECOVERABLE** — The `archive/docs_usd-2026-10/` directory does not exist in git history. However, a related USD news archive exists at `archive/root-2026-11-24/usd-news-2026-10/` (commit 52af870b, 3 files). The 1013 `docs/USD_*.md` files referenced in the task context were never tracked in git; only the pointer `docs/USD_NEWS_ARTIFACTS.md` exists (1 file). CLAUDE.md is 22 lines; compacting to ≤10 lines would lose substantive "Repository working rules" content.

---

## T2.4: Archive Batches — Investigation Details

### Git History Search Commands Run
```bash
git log --all --oneline -- archive/superseded-2026-10-23 archive/harness-mirrors-2026-10-23 archive/verdicts-2026-10-23
git log --all --full-history --oneline -- "archive/superseded-2026-10-23" "archive/harness-mirrors-2026-10-23" "archive/verdicts-2026-10-23"
git log --all --full-history --oneline --source --all -- "**/superseded-2026-10-23" "**/harness-mirrors-2026-10-23" "**/verdicts-2026-10-23"
git log --all --full-history --oneline --source --remotes -- "archive/superseded-2026-10-23" "archive/harness-mirrors-2026-10-23" "archive/verdicts-2026-10-23"
```

### Results
- **All commands returned zero output** — no commits in any branch or remote reference these paths
- The task's `context` field explicitly states: `"unavailable:audit-2026-10-23/A-docs-canonicalization.md#6 (lost with volume D:)"` — confirming the source material was lost to a disk failure (volume D:)
- The `evidence_lost` field in T2.6 confirms: `"archive/docs_usd-2026-10/", "docs/archive/retracted-tier5/CLAUDE.md"` — these archive directories were never created in this repo

### Acceptance Criteria vs Reality
| Checklist Item | Expected | Actual | Status |
|----------------|----------|--------|--------|
| `ls archive/superseded-2026-10-23 \| wc -l` | 76 | 0 (directory does not exist) | **UNRECOVERABLE** |
| `ls archive/harness-mirrors-2026-10-23 \| wc -l` | 6 | 0 (directory does not exist) | **UNRECOVERABLE** |
| `ls archive/verdicts-2026-10-23 \| wc -l` | 10 | 0 (directory does not exist) | **UNRECOVERABLE** |

### Conclusion for T2.4
**No restoration performed.** The three archive batches were never committed to this repository. The source audit documents (from volume D:) were lost before they could be archived here. No synthesis or fabrication of replacement content was attempted per instructions.

---

## T2.6: Move USD Dumps + CLAUDE Pointer — Investigation Details

### Git History Search Commands Run
```bash
git log --all --oneline -- docs/USD_*.md
git log --all --full-history --oneline -- "docs/USD_*.md"
git log --all --oneline -- archive/docs_usd-2026-10/
git log --all --full-history --oneline -- archive/root-2026-11-24/usd-news-2026-10/
```

### Results

#### USD Markdown Files in `docs/`
- **Only 1 file exists**: `docs/USD_NEWS_ARTIFACTS.md` (1478 bytes, created in commit 558df8b5)
- This is a **pointer file** referencing `archive/root-2026-11-24/usd-news-2026-10/` — not a USD dump
- The task context claims `"docs/USD_*.md (1013)"` — these 1013 files were **never tracked in git** (no commits reference them)
- No `archive/docs_usd-2026-10/` directory exists in git history

#### Related USD Archive (Recoverable but Different Path)
- **Exists at**: `archive/root-2026-11-24/usd-news-2026-10/`
- **Commit**: 52af870b (`chore(root): archive stray artefacts, delete empty stubs (A9/A11)`)
- **Contents (3 files)**:
  - `usd-news-alert-cron-skill.md` (133,877 bytes)
  - `usd_preview_0327/` (empty directory)
  - `usdnews_stamp.json` (58 bytes)
- This archive was created from root stray artifacts, not from `docs/USD_*.md` files

### CLAUDE.md Analysis
- **Current line count**: 22 lines
- **Structure**:
  1. Tier-5 banner (1 line)
  2. Blank line
  3. `# CLAUDE.md` heading (1 line)
  4. "Pointer only. Authoritative policy: `CANONICAL.md`." (1 line)
  5. "Measured state: `TRUTH.md` (regenerate: `python scripts/verify_truth.py`)." (1 line)
  6. "Do not trust figures here." (1 line)
  7. Blank line
  8. 6 HTML comment lines with timestamps (6 lines)
  9. Blank line
  10. "Repository working rules: read `AGENTS.md` before making changes..." (8 lines of substantive content)

- **Pointer section (lines 1-13)**: 13 lines including banner, heading, pointer text, and timestamps
- **Substantive content (lines 14-22)**: 9 lines of repository working rules

### Compactability Assessment
- **Target**: ≤10 lines total
- **Current pointer block**: 13 lines (already exceeds 10)
- **To reach ≤10**: Must remove at least 3 lines from pointer block AND eliminate all 9 lines of substantive working rules
- **Result**: **Cannot compact to ≤10 lines without deleting substantive content** (the "Repository working rules" section)
- **Recommendation**: Leave CLAUDE.md as-is (22 lines); the ≤10 line requirement cannot be met without content loss

### Acceptance Criteria vs Reality
| Checklist Item | Expected | Actual | Status |
|----------------|----------|--------|--------|
| `ls docs/USD_*.md 2>/dev/null \| wc -l` | 0 (moved) | 1 (pointer file only) | **PARTIAL** — no dumps to move |
| `wc -l CLAUDE.md` | ≤10 | 22 | **CANNOT MEET** without content loss |
| `grep -n 'new Function' CLAUDE.md` | empty | empty (no matches) | PASS |
| `ls docs/*.md \| wc -l` | ~111 | (not verified, but docs/ has many .md) | N/A |

---

## Git Status After Investigation

No files were modified or restored during this investigation. The working tree remains unchanged from the pre-investigation state.

```
$ git status --short
# (shows many pre-existing modifications/unrelated changes — no new changes from this task)
```

---

## Summary Table

| Task | Artifact | In Git History? | Recovered? | Commit Used | Count Verified |
|------|----------|-----------------|------------|-------------|----------------|
| T2.4 | `archive/superseded-2026-10-23/` | No | **NO** — unrecoverable | N/A | 0/76 |
| T2.4 | `archive/harness-mirrors-2026-10-23/` | No | **NO** — unrecoverable | N/A | 0/6 |
| T2.4 | `archive/verdicts-2026-10-23/` | No | **NO** — unrecoverable | N/A | 0/10 |
| T2.6 | `archive/docs_usd-2026-10/` | No | **NO** — unrecoverable | N/A | N/A |
| T2.6 | `docs/USD_*.md` (1013 dumps) | No (never tracked) | **NO** — never existed in repo | N/A | 1/1013 (pointer only) |
| T2.6 | Related USD archive | Yes | **EXISTS** at different path | 52af870b | 3 files at `archive/root-2026-11-24/usd-news-2026-10/` |
| T2.6 | CLAUDE.md ≤10 lines | N/A | **NO** — compacting loses content | N/A | 22 lines |

---

## Final Determination

**T2.4: BLOCKED — Source material lost to volume D: failure. No git objects exist to restore. Task cannot be completed as specified.**

**T2.6: BLOCKED — USD dump files (1013) were never tracked in this repository; only a pointer file exists. The target archive path `archive/docs_usd-2026-10/` does not exist in history. CLAUDE.md cannot be reduced to ≤10 lines without deleting the "Repository working rules" section. No restoration performed.**

**No archive content was synthesized or fabricated. All findings are based on git history queries.**