# Documentation reconciliation log — 2026-12-07

Successor to `plan/reports/DOC_RECONCILIATION_2026-12-05.md` under its standing
rule ("every future doc move must append a row here or a successor"). Authority:
`AGENTS.md` §15 mandate item (b), "reconcile documentation (active vs archived,
with a written move log)".

Scope: the two dated audit folders created on 2026-12-07, their execution
status, and stale `docs/*` whitelist entries. No active document was archived or
deleted. Capital status unchanged: **NO-GO**.

## Audit result

Both 2026-12-07 folders existed on disk but were invisible to git because
`docs/*` ignores everything not explicitly whitelisted. Neither was registered
in `ACTIVE_DOCUMENTS.md`. Both contain a document whose title says "roadmap" or
"remaining work"; read as a plan, that would be a second plan of record under
`AGENTS.md` §8.1.

| Folder | Files | Finding |
|---|---|---|
| `docs/uiux_blueprint_2026-12-07/` | 11 | UI/UX evidence baseline; useful as a page/route inventory. `07_GAPS_DEPENDENCIES_AND_ROADMAP.md` was an unregistered roadmap. |
| `docs/full_audit_remediation_2026-12-07/` | 13 | Full-repository audit evidence. `11_REMAINING_WORK.md` was an unregistered backlog that reads as an execution plan. |

Three `.gitignore` entries named files that do not exist:
`docs/MASTER_PLAN_QNA_READINESS.md`,
`docs/QNA_FULL_AUDIT_AND_IMPLEMENTATION_PLAN.md`, and `docs/UI_AUDIT_PLAN.md`.
They granted no access and made the whitelist look larger than it is.

## Changes

| # | Path | Action | Why |
|---|---|---|---|
| 1 | `docs/uiux_blueprint_2026-12-07/07_GAPS_DEPENDENCIES_AND_ROADMAP.md` | Added a `SUPERSEDED FOR EXECUTION` banner. | It is a proposal register. A row there authorizes nothing; executable work must be in `plan/UNIFIED_MASTER_PLAN.md` and `plan/qna_plan.json`. |
| 2 | `docs/full_audit_remediation_2026-12-07/11_REMAINING_WORK.md` | Added the same banner. | Same reason: findings and backlog are evidence, not a plan of record. |
| 3 | `.gitignore` | Whitelisted both folders (`*.md`); removed the three stale file entries. | Makes the audit evidence committable and the whitelist match the tree. |
| 4 | `docs/ACTIVE_DOCUMENTS.md` | Registered both folder READMEs at tiers 5 and 4; dated 2026-12-07. | Restores the rule that every active Markdown under `docs/` is registered or archived. |

## Moves

None. Both folders are dated evidence with live consumers (dashboard and
execution remediation), so archiving would hide the current audit trail. Their
plan-shaped files carry execution-supersession banners instead.

## Result

`docs/` has one active register, one archive index, and one dated move log per
session. The register and `.gitignore` now match the tree for the two new
folders. Neither folder claims capital readiness; `TRUTH.md` and `CANONICAL.md`
remain the authority for state and policy.
