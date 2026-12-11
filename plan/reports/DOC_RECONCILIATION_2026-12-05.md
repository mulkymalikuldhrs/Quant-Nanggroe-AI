# Documentation reconciliation log — 2026-12-05

Successor to `plan/reports/DOC_RECONCILIATION_2026-12-02.md` under its standing
rule ("every future doc move must append a row here or a successor"). Authority:
`AGENTS.md` §15 mandate item (b), "reconcile documentation (active vs archived,
with a written move log)".

Scope: the `docs/` root inventory, the `ACTIVE_DOCUMENTS.md` register, and the
`.gitignore` whitelist that makes a `docs/` file committable. No file was moved,
renamed, or deleted. Capital status unchanged: **NO-GO**.

## Audit result

Every tracked `docs/*.md` was compared against the register. Two active files
were absent from it:

| Path | Git state before | Finding |
|---|---|---|
| `docs/FREE_PUBLIC_DATA_SOURCES.md` | untracked and ignored by `docs/*` | Live provider guide; no archive banner; still the correct reference for which data providers are key-free. |
| `docs/research_mapping.md` | tracked and whitelisted, but unregistered | Cited by `plan/UNIFIED_MASTER_PLAN.md` §X-R and by `plan/qna_plan.json` experiment tasks; active intake register. |

No other active file was missing, and no registered file was absent from the
tree.

## Changes

| # | Path | Action | Why |
|---|---|---|---|
| 1 | `docs/ACTIVE_DOCUMENTS.md` | Added `FREE_PUBLIC_DATA_SOURCES.md` (tier 5) and `research_mapping.md` (tier 5) rows; dated the register update. | Restores the rule that every Markdown file under `docs/` is either registered or archived. |
| 2 | `.gitignore` | Added `!docs/FREE_PUBLIC_DATA_SOURCES.md`. | The register requires a newly active doc to be whitelisted in the same change; the file was previously invisible to git. |

## Moves

None. Both files are active, have live consumers or a distinct operating role,
and carry no superseded claims. Archiving either would break a citation or lose
the only key-free provider inventory.

## Result

`docs/` has one active register, one archive index, and one dated move log per
session. The register now matches the tree; the two edits are additive and do
not change any authority tier.
