# USD NEWS ARTIFACTS — Archive Location

**Archive path:** `archive/root-2026-11-24/usd-news-2026-10/`

This directory was created during the root cleanup pass (Wave A9/A11, commit `52af870b`). The files were moved from the repository root to here because they belong to an external USD-news cron project, not the QNA runtime.

## Files moved

| File | Size | Origin | Notes |
|------|------|--------|-------|
| `usd-news-alert-cron-skill.md` | 133 KB | Root (tracked) | TIER 5 skill doc for external USD-news cron; no code/test reference |
| `usd_preview_0327/` (dir) | — | Root (tracked) | Sample output of same external cron, dated 2026-10-05; contains `doc_final.md`, `s1.txt`–`s7.txt` |
| `usdnews_stamp.json` | 58 B | Root (tracked) | Run stamp (`2026-10-05 05:18`) of external cron; no repo reader |

## CLAUDE.md pointer verification

`CLAUDE.md` does **not** contain a direct pointer to these USD news files. The file only contains:
- Pointer to `CANONICAL.md` as authoritative policy
- Pointer to `TRUTH.md` for measured state
- Instruction to verify with `python scripts/verify_truth.py --check`

The earlier cleanup pass (`archive/root-2026-11-24/README.md`) documents the move and confirms the files were only referenced in historical plan tables (`plan/UNIFIED_MASTER_PLAN.md`, `plan/archive/CLEANUP_PLAN.md`), not in live code, tests, CI, or launcher paths.

## No action needed

Files are already in the correct archive location. No further moves required.