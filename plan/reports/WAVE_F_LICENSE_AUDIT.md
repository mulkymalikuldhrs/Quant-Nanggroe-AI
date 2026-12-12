# Wave F License Audit Report

**Date:** 2026-11-25  
**Source:** `plan/UNIFIED_MASTER_PLAN.md` (lines 122-129)  
**Repository:** QNA (this repo)

## Audit Methodology

For each Wave F item (F1-F8), the following sources were checked for license verification:
1. **LICENSE file in this repo** - Root `LICENSE` (MIT)
2. **`third_party/` directory** - Does not exist in this repo
3. **Documentation references** - Scanned all `.md` files for license mentions
4. **External repo extraction reports** - Referenced in GAPS.md but not present as files in this repo

## Audit Results

| Item | Pattern | Source Repo | License Claimed | License Found in This Repo | License in `third_party/` | License Referenced in Docs | Decision |
|------|---------|-------------|-----------------|----------------------------|---------------------------|----------------------------|----------|
| F1 | Adapter base + circuit breaker | openterm | MIT-claimed (no file) | No | N/A (dir doesn't exist) | No | **NO-IMPLEMENTATION: licence unverified** |
| F2 | Terminal command parser + aliases | openterm | MIT-claimed (no file) | No | N/A (dir doesn't exist) | No | **NO-IMPLEMENTATION: licence unverified** |
| F3 | Realtime WS hooks with reconnect | openterm | MIT-claimed (no file) | No | N/A (dir doesn't exist) | No | **NO-IMPLEMENTATION: licence unverified** |
| F4 | Draggable/resizable panel hook | turing-terminal | No license | No | N/A (dir doesn't exist) | No | **NO-IMPLEMENTATION: licence unverified** |
| F5 | Squeeze+volume breakout | tv-indicators | No license | No | N/A (dir doesn't exist) | No | **NO-IMPLEMENTATION: licence unverified** |
| F6 | Multi-TF EMA confluence | tv-indicators | No license | No | N/A (dir doesn't exist) | No | **NO-IMPLEMENTATION: licence unverified** |
| F7 | Discrete rating buckets | tv-indicators | No license | No | N/A (dir doesn't exist) | No | **NO-IMPLEMENTATION: licence unverified** |
| F8 | Three-tier reading curriculum | Financial_freedom | No license | No | N/A (dir doesn't exist) | No | **NO-IMPLEMENTATION: licence unverified** |

## Detailed Findings

### F1-F3: openterm
- **Source:** `openterm` (repository not found in this codebase)
- **License Claimed:** MIT (but "no file" per master plan)
- **Verification:** No LICENSE file from openterm found in this repo. No `third_party/openterm/` directory. No license attribution in any `.md` file.
- **Conclusion:** Cannot verify MIT license from files present in this repo.

### F4: turing-terminal
- **Source:** `turing-terminal` (repository not found in this codebase)
- **License Claimed:** "No license" per master plan
- **Verification:** No license file found. No `third_party/turing-terminal/` directory.
- **Conclusion:** No license to verify. Master plan already says "Reimplement independently."

### F5-F7: tv-indicators
- **Source:** `tv-indicators` (TradingView indicators, repository not found in this codebase)
- **License Claimed:** "No license" per master plan
- **Verification:** No license file found. No `third_party/tv-indicators/` directory.
- **Conclusion:** No license to verify. Master plan already says "Port to Python" (independent implementation).

### F8: Financial_freedom
- **Source:** `Financial_freedom` (content repository, not code)
- **License Claimed:** "No license" per master plan
- **Verification:** No license file found. No `third_party/Financial_freedom/` directory.
- **Conclusion:** Content only, no code to license. Master plan says "Content only."

## Repository License Context

This repository (QNA) is licensed under **MIT License** (see root `LICENSE` file). However, this license applies to the QNA codebase itself, not to the external Wave F source repositories.

The external repo extraction reports referenced in `docs/GAPS.md` (4 reports: WAVE1, WAVE2, WAVE3, EXTRACTION_SUMMARY) are **not present as files** in this repository, so their license evidence cannot be reviewed.

## Recommendation

All 8 Wave F items are marked **NO-IMPLEMENTATION: licence unverified** because:

1. No LICENSE files from the source repositories (openterm, turing-terminal, tv-indicators, Financial_freedom) are present in this repo
2. No `third_party/` directory exists in this repo
3. No license attributions for these sources found in documentation
4. The external repo extraction reports that might contain license evidence are not present as files

Per the assignment: "If a licence cannot be verified from files present in this repo, mark the item `NO-IMPLEMENTATION: licence unverified` — do not implement it."

No Wave F items should be implemented until license verification is complete.