# Supersession register — 2026-11-24 (Wave A: A6 retire + A7 tier reconcile)

**Status:** executed. Scope: documentation only — `docs/`, repo root, `plan/`, `dashboard/`,
`research/`, `.qna_basetemp/`, `plan/archive/`. No code touched.

**Authority order used for every tier decision** (`docs/AUTHORITY.md`):

```
Tier 1  TRUTH.md            measured state (generated; never hand-edited)
Tier 2  CANONICAL.md        policy
Tier 3  AGENTS.md, docs/AUTHORITY.md, docs/STRATEGY_DOSSIER_TEMPLATE.md, docs/adr/**
Tier 4  STATUS_INDEX.md, docs/GAPS.md, docs/SHIP_REVIEW.md
Tier 5  everything else     a claim, not a measurement
```

`plan/UNIFIED_MASTER_PLAN.md` is the single active plan of record (§34); it is Tier 5
because it schedules work and measures nothing.

## 1. Rule applied

1. A document is **archived only when a named successor exists** (or it is an explicitly
   historical record with a named successor for its live content).
2. Archiving is `git mv` into `plan/archive/<topic>/` — **no content is ever deleted**.
3. `plan/archive/` is excluded from `TRUTH.md` counts by directory name (`archive` in
   `scripts/verify_truth.py::EXCLUDE_DIRS`), so retirement cannot churn the live-doc figures.
4. Every archived file starts with
   `ARCHIVED 2026-11-24 — superseded by <path>` on line 1.
5. Every live `.md` carries exactly one tier claim: the Tier-1..4 files are named in the
   `docs/AUTHORITY.md` table and repeat that claim in their own header; every Tier-5 file
   carries the single banner line
   `> **⚠️ TIER 5 — read hearsay: a claim, not a measurement. Verify with `python scripts/verify_truth.py --check`; policy lives in `CANONICAL.md`.**`

## 2. Numbers

| Measure | Before (2026-11-24, git HEAD) | After |
|---|---|---|
| Live `*.md` (any tree not under a directory named `archive`) | 82 tracked + `docs/T33_UNRESOLVED_EXITS.md` (untracked) = 83 | **43** (`TRUTH.md` §Docs: 43 on disk, 218 tracked, 1 not visible to git) |
| … of which, real documents (excluding `.pytest_cache/README.md`, a pytest artifact) | 83 | 43 |
| Files carrying an explicit `TIER n` claim in the header | 10 of 82 | 43 of 43 (5 of them via a hidden `<!-- TIER 5 -->` comment inside repo-tooling templates) |
| Tier split before (measured) | only 10 of 82 files carried a machine-readable `TIER n`; the rest were prose or silent — not consistently classifiable | 1 / 1 / 6 / 3 / 32 (Tier 1..5, 43 documents) |
| Archived by this task | — | **38** |
| Archived this cycle in total (38 here + 5 root plans moved by the plan-consolidation commit) | — | **43** |
| `needs-human` items left open | — | see §5 |

Tier-3 grew because `docs/AUTHORITY.md`, `docs/STRATEGY_DOSSIER_TEMPLATE.md` and
`docs/adr/**` now carry the tier their own content already asserted; the table in
`docs/AUTHORITY.md` was extended to name them instead of leaving them "everything else".

Measured: `python scripts/verify_truth.py --check` (PASS, see §6) and a header scan
(`head -12` + `grep -i "TIER [1-5]"`) over the live tree.

## 3. Archived (38) — `git mv`, header added

### 3.1 `plan/archive/docs-audits-2026/` (21)

| Path (was) | Tier | Superseded by | Action |
|---|---|---|---|
| `docs/BACKEND_REAUDIT.md` | 5 | `STATUS_INDEX.md` | archive |
| `docs/GAP_REMEDIATION_PLAN.md` | 5 | `docs/GAPS.md` | archive |
| `docs/SHIPPING_READINESS.md` | 5 | `docs/SHIP_REVIEW.md` | archive |
| `docs/SHIP_VERDICT_2026-10-01.md` | 5 | `docs/SHIP_REVIEW.md` | archive |
| `docs/UI_GAP_AUDIT.md` | 5 | `dashboard/UI_ROADMAP.md` | archive |
| `docs/REVIEW_2026.md` | 5 | `docs/SHIP_REVIEW.md` | archive |
| `docs/SIGNAL_LIFECYCLE.md` | 5 | `STATUS_INDEX.md` | archive |
| `docs/PARTNER_SESSION_2026-10-01.md` | 5 | `STATUS_INDEX.md` | archive |
| `docs/REPO_CLEANUP_2026-10-02.md` | 5 | `plan/UNIFIED_MASTER_PLAN.md` (§1 Wave A A8–A11) | archive |
| `docs/RESEARCH-2026-10-04-ADOPTION.md` | 5 | `plan/UNIFIED_MASTER_PLAN.md` (§1 Wave D) | archive |
| `docs/NEW_STRATEGIES_COMPLETE_2026-10-19.md` | 5 | `CHANGELOG.md` (§2026-10-19) + `data/trading_permission.json` | archive |
| `docs/VERIFICATION_2026-10-19.md` | 5 | `TRUTH.md` | archive |
| `docs/PIPELINE_MAP.md` | 5 | `quant_nanggroe/engine/agentic/autonomous.py` | archive |
| `docs/OPERATING_MODE_FUNDED_ELITE.md` | 5 | `CANONICAL.md` (funded-account deny policy) | archive |
| `docs/PORTFOLIO.md` | 5 (was mislabelled `TIER 1`) | `TRUTH.md` (+ its own 2026-10-28 correction) | archive |
| `FORENSIC_AUDIT_2026-09-28.md` | 5 | `STATUS_INDEX.md` | archive |
| `MD_DOCUMENTATION_MANIFEST.md` | 5 | `docs/AUTHORITY.md` | archive |
| `RISK_CONSTANTS_VERIFIED.md` | 5 | `CANONICAL.md` | archive |
| `ENSEMBLE_WALK_FORWARD.md` | 5 | `TRUTH.md` (OOS evidence + `data/trading_permission.json`) | archive |
| `FINAL_USER_ANSWER.md` (root) | 5 | `README.md` | archive |
| `CONTROL_PANEL.md` | 5 | `dashboard/UI_ROADMAP.md` | archive |

### 3.2 `plan/archive/integrations-e-drive-2026/` (6)

| Path (was) | Tier | Superseded by | Action |
|---|---|---|---|
| `docs/E_DRIVE_INTEGRATION_PLAN.md` | 5 | `plan/UNIFIED_MASTER_PLAN.md` (§1 Wave D, §26/§27) | archive |
| `docs/P1_FINANCEPY_INTEGRATION.md` | 5 | `plan/UNIFIED_MASTER_PLAN.md` (§1 Wave D) | archive |
| `docs/P1_QLIB_INTEGRATION.md` | 5 | `plan/UNIFIED_MASTER_PLAN.md` (§1 Wave D) | archive |
| `docs/P1_QUANTDINGER_INTEGRATION.md` | 5 | `plan/UNIFIED_MASTER_PLAN.md` (§1 Wave D) | archive |
| `docs/P1_QUANTMUSE_INTEGRATION.md` | 5 | `plan/UNIFIED_MASTER_PLAN.md` (§1 Wave D) | archive |
| `docs/P1_RDAGENT_INTEGRATION.md` | 5 | `plan/UNIFIED_MASTER_PLAN.md` (§1 Wave D) | archive |

Live inbound links were repointed in `docs/INTEGRATION_EXECUTION_PLAN.md:8`,
`docs/QNA_INTEGRATION_MASTER_PROMPT.md:77`, `docs/SUBAGENT_PROMPTS.md:123,158`.

### 3.3 Other destinations (11)

| Path (was) | New path | Tier | Superseded by |
|---|---|---|---|
| `docs/QNA_FULL_AUDIT_AND_IMPLEMENTATION_PLAN.md` | `plan/archive/plans-2026-11/` | 5 | `plan/UNIFIED_MASTER_PLAN.md` §1 |
| `plan/reports/MD_INVENTORY.md` | `plan/archive/plan-reports-2026-11/` | 5 | this file + `TRUTH.md` §Docs (2415-row snapshot was stale) |
| `plan/reports/CANONICAL_UPDATE_PLAN.md` | `plan/archive/plan-reports-2026-11/` | 5 | `docs/adr/INDEX.md` (its plan D4 was executed) |
| `plan/reports/SUBAGENT_BRIEFS.md` | `plan/archive/plan-reports-2026-11/` | 5 | `plan/UNIFIED_MASTER_PLAN.md` §29/§30 |
| `plan/opencode/reports/ORCH-WAVE0.md` | `plan/archive/opencode-2026-11/` | 5 | `plan/UNIFIED_MASTER_PLAN.md` §29 |
| `plan/opencode/reports/ORCH-WAVE1-ARCH.md` | `plan/archive/opencode-2026-11/` | 5 | `plan/UNIFIED_MASTER_PLAN.md` §29 |
| `plan/opencode/reports/ORCH-WAVE1-RESEARCH.md` | `plan/archive/opencode-2026-11/` | 5 | `plan/UNIFIED_MASTER_PLAN.md` §29 |
| `.qna_basetemp/FINAL_USER_ANSWER.md` | `plan/archive/basetemp-2026-11/` | 5 | `README.md` |
| `.qna_basetemp/LIVE_PATH_VERIFIED.md` | `plan/archive/basetemp-2026-11/` | 5 | `TRUTH.md` |
| `dashboard/AGENTS.md` | `plan/archive/dashboard-2026-11/` | 5 | `dashboard/DESIGN.md` (Next.js generator artifact) |
| `research/architecture-survey-2026-10-10.md` | `plan/archive/research-2026-10/` | 5 | `plan/UNIFIED_MASTER_PLAN.md` (§1 Wave D / Wave R) |

`plan/UNIFIED_MASTER_PLAN.md` §34.2/§34.3/§34.7 and its Tier-5 inventory table were updated
in the same change so the plan no longer lists these files as live in `plan/reports/` or
`plan/opencode/reports/`.

## 4. Kept live (43 documents)

### Tier 1 (1)
`TRUTH.md` — generated; claim is its own header ("Generated file. Do not hand-edit.").

### Tier 2 (1)
`CANONICAL.md` — policy; now starts with `> **TIER 2 — policy; contains no measurements.**`

### Tier 3 (6)
`AGENTS.md`, `docs/AUTHORITY.md`, `docs/STRATEGY_DOSSIER_TEMPLATE.md`,
`docs/adr/INDEX.md`, `docs/adr/0001-initial-decisions.md`, `docs/adr/GUARD_PARITY.md`.

### Tier 4 (3)
`STATUS_INDEX.md`, `docs/GAPS.md`, `docs/SHIP_REVIEW.md`.

### Tier 5 (32)
`CHANGELOG.md`, `CLAUDE.md`, `LERS_RESEARCH_RESULT.md`, `P4_JOURNAL_VERDICT.md`,
`README.md`, `TRADING_CAPITAL_VERDICT.md`, `dashboard/DESIGN.md`, `dashboard/UI_ROADMAP.md`,
`docs/AUDIT_METHOD.md`, `docs/CAPITAL_VERDICT_2026-11-12.md`,
`docs/INTEGRATION_EXECUTION_PLAN.md`, `docs/KILL-SWITCH-ACCOUNT-SCOPING-PLAN.md`,
`docs/QNA_INTEGRATION_MASTER_PROMPT.md`, `docs/STRATEGIES.md`, `docs/SUBAGENT_PROMPTS.md`,
`docs/T33_UNRESOLVED_EXITS.md`, `docs/auto/graphs/ORPHANS.md`, `plan/README.md`,
`plan/UNIFIED_MASTER_PLAN.md`, `plan/reports/CONFLICT_REGISTER.md`,
`plan/reports/GRAPHIFY_AUDIT.md`, `plan/reports/ORPHAN_DECISIONS.md`,
`plan/reports/STRATEGY_UI_RESEARCH.md`,
`quant_nanggroe/engine/data/processors/README.md`, `quant_nanggroe/engine/pricing/curves/README.md`,
`quant_nanggroe/engine/risk/quantlib/README.md`, `quant_nanggroe/engine/strategies/quantmuse/README.md`,
`.github/PULL_REQUEST_TEMPLATE.md`, `.github/ISSUE_TEMPLATE/{bug_report,feature_request,good_first_issue,question}.md`.

The five `.github` templates carry the tier claim as an HTML comment (`<!-- TIER 5 — repo
tooling template, not a document. -->`) so it does not render into the issue body.

## 5. needs-human

| Item | Why it is not closed here |
|---|---|
| `docs/GAPS.md` content | The file is a 17-line stub at HEAD (the historical G-01..G-99 register is gone from the tree; only the 2026-11-24 evidence-lost section survives). A tier-4 banner was added, but the register content must be restored by whoever owns the D:-corruption evidence recovery. Do not treat the current file as the full register. |
| `docs/T33_UNRESOLVED_EXITS.md` | Created untracked and still under its owning investigation task; it now carries a Tier-5 banner, but it is not tracked by git yet and is not whitelisted under `docs/*`. |
| `plan/qna_plan.json` A6 acceptance | The plan task still says "retire 15 superseded docs … archive count = 86". The executed shape is 38 docs into `plan/archive/` (plus 5 already done by the consolidation commit) and `archive count` is not the right metric (records, not files). Only the JSON owner should change the acceptance text. |
| `docs/STRATEGIES.md` | Kept live: `README.md:687,692` and `TRADING_CAPITAL_VERDICT.md:232` link it as the admission catalogue. Its own numbers must still be checked against `data/trading_permission.json`. |
| `docs/KILL-SWITCH-ACCOUNT-SCOPING-PLAN.md` | Kept live: it is an actionable, PARTIALLY IMPLEMENTED spec, not a historical record. |
| `plan/reports/{CONFLICT_REGISTER,GRAPHIFY_AUDIT,ORPHAN_DECISIONS,STRATEGY_UI_RESEARCH}.md` | Kept live as 2026-11-12/14 audit evidence per plan §34.2; they are dated snapshots and will drift. |
| `.pytest_cache/README.md` | Pytest artifact, not a document — deliberately not tiered and not counted. |

## 6. Verification

Run from `C:\qna_main`:

```
git status --short                     # 38 renames: R  <old> -> plan/archive/<topic>/<name>
grep -rl "^ARCHIVED 2026-11-24" plan/archive --include=*.md | wc -l   # 38
python plan/plan_lint.py 2>&1 | tail -3            # RESULT: PASS
python scripts/verify_truth.py --check 2>&1 | tail -3  # TRUTH.md up to date
```

TRUTH.md was regenerated after the moves (`python scripts/verify_truth.py`), because the
live-doc figures and the `SUPERSEDED`-banner list are rendered from disk.

## 7. Concurrent, not part of this task

Another agent moved unrelated root artifacts into `archive/root-2026-11-24/` while this
task ran (`.pytest_*` logs, `scratchpad/`, `usd-news-alert-cron-skill.md`,
`usd_preview_0327/`, `usdnews_stamp.json`). Those files are outside this task's table: the
first two live `.md` in that move keep the Tier-5 banner this task gave them before the
move. That tree is also excluded from TRUTH counts (directory name `archive`).
