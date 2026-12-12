# QNA UI/UX Master Blueprint

**Date:** 2026-12-07 (WIB)
**Status:** Evidence-based baseline; page-by-page transitive component tracing and final visual review remain in progress.
**Repository:** `C:\qna_main`

This blueprint documents the current dashboard route surface, direct API-client dependencies, information architecture, core domain/state model, interaction rules, safety requirements, and a staged redesign roadmap. It is intended to guide implementation without changing the trading permission model.

## Companion audit

See `../full_audit_remediation_2026-12-07/` for repository findings, test results, safety blockers, and remediation evidence. The two documents are complementary: this folder defines the product/UI target; the audit folder records code-level and runtime evidence.

## Guardrails

- Do not create a second live order submission path.
- Server-side account identity is authoritative; client account selection is only a UI preference.
- Never present missing, disconnected, stale, unavailable, or unauthorized data as a genuine zero.
- Keep readiness, permission, admission, kill-switch, and execution states explicit and fail-closed.
- Do not enable live trading, scheduler, or autonomous execution as part of UI work.
- The existing OMP goal is consolidating Colony into Agents and updating shared UI surfaces. Preserve that work; verify the final redirect/navigation behavior after it completes.

## Documents

- `00_EXECUTIVE_BLUEPRINT.md`
- `01_PAGE_AND_ROUTE_INVENTORY.md`
- `02_FEATURE_TO_BACKEND_MATRIX.md`
- `03_INFORMATION_ARCHITECTURE_AND_NAVIGATION.md`
- `04_DOMAIN_AND_STATE_MODEL.md`
- `05_UI_SYSTEM_AND_INTERACTION_SPEC.md`
- `06_SECURITY_SAFETY_AND_READINESS.md`
- `07_GAPS_DEPENDENCIES_AND_ROADMAP.md`
- `08_EVIDENCE_AND_VERIFICATION_LOG.md`
- `09_OWNER_DECISIONS.md`
