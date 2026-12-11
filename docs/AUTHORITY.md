> **TIER 3 — the authority ladder itself (conventions); no measurements. Precedence: `TRUTH.md` > `CANONICAL.md` > `AGENTS.md` > Tier-4 registers > this tiering of everything else.**

# Quant Nanggroe Algorithmics — Document authority — which file you may believe

This repository has produced hundreds of `.md` files over time. Most of them
make confident, specific, numerical claims. Many of those claims were true when
written, some were never true, and a meaningful number were false.

The tiering below is the rule for deciding what to believe.

## The operational rule

> **Any document not in the GENERATED tier is a claim, not a measurement.**
>
> A claim may be checked, quoted, or acted on only after you reproduce it. The
> command that checks the generated tier is:
>
> ```
> python scripts/verify_truth.py --check    # exit 1 if TRUTH.md is stale
> ```

If a document is not listed in Tier 1, you are reading an assertion. Assertions
become measurements when a command reproduces them.

---

## The tiers

| Tier | Files | Who writes them | What a reader may rely on |
|---|---|---|---|
| **1 — GENERATED** | `TRUTH.md` | `scripts/verify_truth.py`. CI runs it with `--check`. | The measured state of the repository at the moment of generation. **Never hand-edit** — a manual edit is destroyed on the next run. |
| **2 — POLICY** | `CANONICAL.md` | Hand-written. Must agree with the code it describes. | What the system is *allowed* to do: the gates, the constitutional limits, the fail-closed rule. Every value carries a `file:line`. Contains no measurements. |
| **3 — CONVENTIONS** | `AGENTS.md`, `docs/AUTHORITY.md`, `docs/STRATEGY_DOSSIER_TEMPLATE.md`, `docs/adr/**` | Hand-written, source-verified. | How to work in this repository: conventions, commands, expectations; accepted decision records (`docs/adr/`). |
| **4 — REGISTER** | `STATUS_INDEX.md`, `docs/GAPS.md`, `docs/SHIP_REVIEW.md` | Hand-written; every figure carries how it was measured. | A defect and verdict *index* — a pointer to evidence. Each number states its measurement. Not a source of truth; a map to the source of truth. |
| **5 — EVERYTHING ELSE** | all other `*.md`, including `docs/*`, `dashboard/*`, `CLAUDE.md`, `CHANGELOG.md`, every `*_REPORT.md`, the five `.github/` templates | Unmanaged. | **Nothing.** A claim at best. Superseded claims at worst. |

**`SOUL.md` and `ORCHESTRATION.md` are Tier 5.** They read as authoritative and
carry no warning banner — MEASURED 2026-10-05, not inferred. They are not in any
tier above, so nothing in them is reliable. Do not treat them as policy —
`CANONICAL.md` is the policy. (Both files have since been removed from the live
tree; `ORCHESTRATION.md` is at `plan/archive/ORCHESTRATION.md`; `SOUL.md` was never archived.
See `docs/archive/archive/SUPERSESSION_2026-11-24.md` for every doc archived on 2026-11-24.)

### ⚠️ The tiering grades documents. It does not certify the code they describe. (MEASURED 2026-10-05)

Every tier above grades a *document*. None of them can tell you whether the
repository actually works, and on 2026-10-05 the measured answer was that
**`HEAD` does not**:

```text
$ git show HEAD:scripts/run_wf_validation.py | grep -c '_regime_anchors'
0
```

The 12-anchor walk-forward mechanism is **uncommitted**. `HEAD`'s
`quant_nanggroe/engine/strategy/registry.py` shim loads a **gitignored** archive
path that a fresh clone does not have, `engine/tautology_gate.py` is absent
entirely, and two test modules fail collection.

**So a green Tier-3 `AGENTS.md` describing a fixed harness, read by someone who
clones the repo, describes code they do not have.** Tier 3 means "this document
was verified against the tree it was verified in." It does not mean the tree is
committed, and it does not transfer to another clone. Full table:
**`AGENTS.md` §CRITICAL** and `docs/GAPS.md` §G-80 / §G-82.

---

> **2026-12-02 — the 2026-10-05 banner counts were removed from this file.**
> They described a tree that no longer exists (566 docs, 87 banners, 16 unbannered
> roots) and were themselves measurements in a Tier-3 conventions document, which
> this file's own rule forbids. The historical numbers survive in git history and
> in `plan/reports/DOC_RECONCILIATION_2026-11-30.md`.
>
> Current document counts are generated: `TRUTH.md` §Docs. Current active document
> roles are registered in [`ACTIVE_DOCUMENTS.md`](ACTIVE_DOCUMENTS.md). Archived
> documents are indexed in [`archive/INDEX.md`](archive/INDEX.md).
>
> What remains true independently of any count: **banner presence is not a signal
> of authority.** Trust the tier table, never the decoration. A Tier-5 document
> with no banner is still hearsay; a Tier-3 document with no banner is still
> conventions, not measurement.
>
> The 2026-11-24 retirement of 38 superseded documents to `plan/archive/`
> (`docs/archive/archive/SUPERSESSION_2026-11-24.md`) is recorded history. Do not
> recompute the 2026-10-05 numbers from today's tree.

---

## Why `TRUTH.md` is the only SSOT — and why it is still not enough

`TRUTH.md` is generated from the tree, so it cannot silently drift from the
code the way a hand-maintained document can. That is the property that makes it
Tier 1.

But it has two limits worth stating plainly:

1. **It is strippable.** `TRUTH.md` can be deleted or regenerated with an
   incomplete collector. The regeneration command is the durable fact; the file
   is a rendering of it.
2. **It reports what the tree contains, not whether the tree works.** A file
   count is not a capability. `TRUTH.md` can tell you how many strategies are
   registered and cannot tell you that 83 of them have never traded. For
   "does this actually function," see `docs/GAPS.md` and `docs/SHIP_REVIEW.md`.

So: **Tier 1 is authoritative about state, Tier 4 is authoritative about
defects, and neither is a substitute for reading the code on a money path.**

---

## Rules for anyone writing in this repository

- **Never hand-edit `TRUTH.md`.** Edit the collector in `scripts/verify_truth.py`
  and regenerate.
- **Never put a measurement in Tier 2 or 3.** `CANONICAL.md` and `AGENTS.md`
  carry policy and conventions. A number in either is a bug — move it to
  `TRUTH.md` and cite the command.
- **Every number outside Tier 1 states how it was measured** — a command, a
  `file:line`, or a named measurement.
- **Mark what you could not verify as `unverified`.** Do not omit it and do not
  guess. An omitted unknown is indistinguishable from an absent fact; a labeled
  one is actionable.
- **Do not document a capability that is dead, stubbed, or unreachable.** It
  belongs in `docs/GAPS.md`.
**Adding a file under `docs/` requires a `.gitignore` whitelist entry.**
`.gitignore:335-346` (the `# --- docs whitelist (single block) ---` block) sets
`docs/*` and whitelists individual files. A new file
  without an entry is invisible to git: not committed, not reviewable, not
  restorable from history. Measured: `git check-ignore -v docs/<new>.md` reports
  the matching rule; a `!` prefix means tracked.

---

## If two documents disagree

1. Run `python scripts/verify_truth.py --check`. If it exits non-zero,
   `TRUTH.md` is stale and regenerating it is the first step.
2. For a performance or P&L figure, run `python scripts/measure_oos_evidence.py`
   and compare. State the sort key you used — these figures are order-sensitive.
3. For a code claim, open the cited `file:line`.
4. If the disagreeing document is Tier 5, it loses. If it is Tier 2 or 3, the
   **code** wins and the document is the defect — fix the document, do not
   adjust the code to match a stale description.

## Precedence, compactly

```
TRUTH.md          measured state          generated, CI-checked, never hand-edited
CANONICAL.md      policy                  hand-written, must match the code
AGENTS.md         conventions             hand-written, source-verified
STATUS_INDEX.md   defect/verdict index    measured, cites its evidence
docs/GAPS.md      gap register            measured, cites its evidence
docs/SHIP_REVIEW  ship verdict            measured, cites its evidence
--------------------------------------------------------------
everything else   claim                   verify before you rely on it
```
<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->


## Roadmap authority and current amendment

`plan/UNIFIED_MASTER_PLAN.md` is a Tier-5 execution plan: it organizes work but does not measure repository state or certify capability. Its §§37–38 amendment dated 2026-11-25 supersedes conflicting historical priorities and sequencing in earlier sections. Use `TRUTH.md` for generated repository measurements, `CANONICAL.md` for policy, and `STATUS_INDEX.md` / `docs/GAPS.md` for evidence-linked defect registers. A roadmap task is not complete until its own acceptance evidence exists.

The current local audit snapshot is defined by the branch and commit captured with `git rev-parse --abbrev-ref HEAD` and `git rev-parse HEAD` at the start of the audit, with pre-existing worktree modifications recorded in the report. It is not interchangeable with a remote branch snapshot. Re-baseline under Q0 before using old PASS statements or task counts.
