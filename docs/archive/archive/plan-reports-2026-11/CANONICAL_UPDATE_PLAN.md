ARCHIVED 2026-11-24 — superseded by CANONICAL.md

# Canonical Docs Update Plan — QNA

## Tier rules (from AGENTS.md)
- Tier 1 GENERATED: TRUTH.md (scripts/verify_truth.py only, never hand-edit).
- Tier 2 POLICY: CANONICAL.md — allowed behavior, file:line, no measurements.
- Tier 3 CONVENTIONS: AGENTS.md — how to work, no measurements.
- Tier 4 REGISTER: STATUS_INDEX.md, docs/GAPS.md, docs/SHIP_REVIEW.md.
- Tier 5 OTHER: everything else (unverified).

## Plan
1. Consolidate RISET + architecture findings into CANONICAL.md as policy (file:line anchors), no measurements.
2. Create docs/adr/ and move decisions from root ADR.md (D4).
3. Add Mermaid diagrams for architecture (AS-IS, TO-BE, wiring map) in docs/ (whitelisted).
4. Retire remaining 86 superseded docs (move to docs/archive/ with INDEX entry).
5. Fix 11 known doc-vs-code contradictions (strike with dated CORRECTION).
6. Regenerate TRUTH.md after any code change; never hand-edit.
7. Vault sync after each doc wave.

## New docs to create (whitelisted)
- docs/adr/INDEX.md + individual ADRs
- docs/ARCHITECTURE_AS_IS.md
- docs/ARCHITECTURE_TO_BE.md
- docs/WIRING_MAP.md
- docs/VERIFICATION_MATRIX.md

## Constraints
- No measurements in Tier 2/3.
- New docs/* need .gitignore whitelist entry; verify with git check-ignore -v.
- Strike, never silently overwrite stale claims.