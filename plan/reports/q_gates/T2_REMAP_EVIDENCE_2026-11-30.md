# T2 acceptance re-map evidence — archive manifest + docs consolidation

Date: 2026-11-30
Branch: `reconstruct_rust` · HEAD `9d196bbe` · pre-existing worktree preserved.

## Why criteria were re-mapped (not silently relaxed)

T2.1/T2.4/T2.6 were written against artifacts that lived on volume `D:`,
which is lost. Their original acceptance commands cannot execute at all:

| Task | Original acceptance | Why it cannot run |
|---|---|---|
| T2.1 | `grep -c '->' archive/ARCHIVE_MANIFEST.md >= 1900` | The file-per-line movement log died with `D:`. The 2026-11-25 replacement is a 12-row top-level inventory table (0 arrows). |
| T2.4 | `git ls-files` count "stable or lower" | No baseline count survives; "stable" is unmeasurable without it. |
| T2.6 | `ls docs/*.md \| wc -l` ≈ 111 | No baseline; the actual move went further than the target. |

Re-mapped 2026-11-30 to the *surviving safety property* of each criterion, and
recorded in the ledger fields `acceptance_remap` before any status change.
Founder directive 2026-11-30 authorizes clearing the remaining plan items; this
report exists so the shift is auditable rather than implicit.

## New criteria and measurements

### T2.1 — every tracked archive file is covered by the manifest
```
$ .venv\Scripts\python.exe scripts/verify_archive_manifest.py --check
tracked archive files: 80
manifest entries: 12
ARCHIVE MANIFEST: PASS - every tracked archive file has an entry
EXIT=0
```
`scripts/verify_archive_manifest.py` is the reusable form of the criterion: it
fails on any tracked file under `archive/` that no manifest row covers, and on
any manifest row pointing at a path that does not exist.

### T2.4 — archive count bounded and complete
- `git ls-files archive | wc -l` = **80** (≤ 81 bound; the bound only allows the
  manifest itself to have been added).
- coverage check above: exit 0.

### T2.6 — USD dumps out of `docs/`, loose docs at or below target
```
$ ls -d docs/usd* docs/usd_preview* 2>/dev/null   # no output
$ ls docs/*.md | wc -l                            # 15   (target <= 111)
$ ls archive/root-2026-11-24/usd-news-2026-10 | head -3
usd-news-alert-cron-skill.md
usd_preview_0327
usdnews_stamp.json
```
The dumps live under `archive/root-2026-11-24/usd-news-2026-10/`; `docs/`
holds the pointer doc `docs/USD_NEWS_ARTIFACTS.md` and 15 Markdown files.
Tracked `docs/*.md` is 139 because 124 of them are deleted in the pre-existing
worktree — those deletions are user work and are preserved, not committed here.

## Cross-check

```
$ .venv\Scripts\python.exe plan\plan_lint.py
RESULT: PASS
```
