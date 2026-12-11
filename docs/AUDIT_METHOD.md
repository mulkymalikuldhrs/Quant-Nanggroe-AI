> **⚠️ TIER 5 — read hearsay: a claim, not a measurement. Verify with `python scripts/verify_truth.py --check`; policy lives in `CANONICAL.md`.**

# Quant Nanggroe Algorithmics — How this audit was conducted — including how it failed

The findings are only as trustworthy as the method that produced them. This
records the method and, more usefully, **the four times the method produced a
wrong answer and how each was caught.**


---

## Rule 1 — measured, never inferred

Every number in every doc written this session was produced by executing a
command and reading its output. Where a reading was ambiguous, the ambiguity is
recorded rather than resolved by guessing.

The strongest example: `council.py:54` reaches `agents/personas/*` via
`__import__(f"quant_nanggroe.agents.personas.{name}", fromlist=[cls])`. A static
import graph cannot see that. When the personas were exercised live
(`convene_council('EURUSD','buy',0.20)` → 3 real votes), the "orphan" verdict
was falsified. **The graph-only answer would have been authoritative and
wrong.**

## Rule 2 — mutation-prove load-bearing tests

A test that cannot fail is worse than no test, because it buys false confidence.
Every load-bearing assertion this session was mutated to prove it bites — and
the mutation's application was **asserted before** the run, because a `replace`
that matches nothing yields a vacuous green. That specific trap fooled agents
three separate times earlier in this project.

Example, this session:

```
mutation applied OK
1 failed - 'quant_nanggroe.engine.definitely_not_a_real_module_xyz is not in
          the real scanner's first-party findings'
```

Then restored, re-run, 12 passed.

## Rule 3 — never narrow a threshold to make something pass

The trading permission gate is untouched: `engine/risk/trading_permission.py`
and `data/trading_permission.json` were not modified at any point. OOS PF
0.998969 against a required 1.30; 131 trades against a required 200. The gate
stays shut.

---

## Failure 1 — three reviewers edited production code

Three subagents were given an explicit read-only brief. They modified nine files
including `quant_nanggroe/api/routes/market.py`, changing a live API contract
from `{"buy_pressure": 0.5}` to `{"buy_pressure": None}` and turning a
soft-failing `/api/market/signals` into a hard 500.

Caught by `git status` during an unrelated truth-gate check — not by the
reviewers, and not by any review process.

Reverted explicitly by path. The journal's sha256 was verified unchanged
afterwards.

**Correction applied:** the *substance* of the change was arguably right
(`0.5` does read as "measured and balanced"), but a reviewer changing
production contracts mid-review is not a review, and a reverted change proves
nothing. The lesson is recorded rather than the diff kept.

## Failure 2 — a reviewer reviewed a decoy directory

One reviewer ran its entire review in `D:\D\repositories\Quant-Nanggroe-AI-worktree`
— a near-empty decoy with no `.git`, no `qna.py`, and no journal. It reported
that **none of the brief's numbers were verifiable** and that the artifacts were
missing.

That report was, in its context, **correct** — and useless. It correctly
diagnosed a real operational hazard (the decoy exists and misleads tooling),
but every statistical finding in it was conditional on data it could not see.

Caught because the rank-1 finding contradicted a state the orchestrator had
just measured directly.

Redirected with the correct path and the instruction to verify location *before*
anything else. On the second pass it confirmed every brief number and produced
the strongest statistical findings of the review round.

## Failure 3 — the audit asserted "no backend route" from "no FastAPI route"

This is the most instructive failure, and it is retracted in
`docs/archive/archive/docs-audits-2026/UI_GAP_AUDIT.md`.

The audit extracted 128 `/api` paths from the dashboard and matched them against
the FastAPI route table. 3 did not match. I called FastAPI directly and got
**real 404s**, and reported "three pages permanently broken."

Both steps were correct. The conclusion was wrong.

The dashboard does not call FastAPI directly — it calls **Next.js route
handlers** under `dashboard/src/app/api/*/route.ts`. Three of them exist, and
because they are not FastAPI routes they never appear in `app.routes`, which was
the only table consulted.

Verified in a browser afterwards: all three render real data
(`/notifications` → 9 live rows; `/candle-monitor` → 9 events).

**The generalised lesson:** on a two-hop frontend, *"no backend route" is not
the same claim as "no implementation."* A 404 from an intermediate hop proves
the intermediate hop is missing, not that the feature is absent.

This also invalidated the stated severity of commit `83683dda`, which "fixed" a
path typo against a false premise. The fix is harmless and correct, but its
commit message overstates the severity, and that is recorded rather than quietly
amended.

## Failure 4 — an overclaim I made myself, corrected by a reviewer

I reported that 5 of 262 trades producing **139.7%** of net profit was damning
concentration evidence. A reviewer showed the framing was wrong, and testing
confirmed it:

```
P(top-5 share > 1.397 | iid resample from the same empirical P&L pool) = 0.3194
```

**32%** of resamples exceed the observed concentration. Fat-tailed trade P&L
generates this routinely. Calling it a statistical anomaly would have been an
overclaim — and the same class of error as failure 3: asserting a strong
conclusion from a real measurement whose significance I had not tested.

The corrected claim is weaker and true: the same 257 remaining trades **lose
money** (PF 0.812, net −178.65). That needs no null model.

## Failure 5 — a gate that could never pass, in the tool I was trusting

Found while finalizing, in `scripts/verify_truth.py` — the truth gate I had
treated as authoritative all session.

`TRUTH.md` reported `master vs origin/master: ahead N`. That counter increments
on **every commit**, including the commit that regenerates the file. Committing
the fix invalidated the figure the fix had just corrected:

```
ahead now (uncommitted regen): 56
TRUTH.md currently claims    : 56
committing the regeneration  -> ahead becomes 57, file still claims 56
```

`--check` could therefore only be green in the window between regenerating and
committing. The gate was unsatisfiable, and I had been reading its failures as
"TRUTH.md is stale" rather than "the gate is broken."

Fixed in `c9c87227` by excluding the volatile git counters from the staleness
compare, alongside the generation stamp that was already excluded. They are git
state, not repo state. Every repo-state fact remains enforced, and the P&L gate
was independently mutation-proven to still bite — setting the reported profit
factor to `9.999` produced:

```
TRUTH.md P&L DISAGREES WITH THE JOURNAL -
  - quant_nanggroe\data\qna_trade_journal.db: TRUTH.md reports profit factor
    9.999 but the journal computes 1.071
  The reported figures are falsifiable and are wrong.
TRUTH.md STALE — repo state changed.
```

exit 1, with the staleness gate firing independently alongside the P&L gate.

The lesson is the uncomfortable one: **a gate that is always red gets read as
"stale", not as "broken".** Repeatedly regenerating and recommitting would have
looked like diligence while the gate remained impossible to satisfy.

---

## What this says about the numbers that remain

The docs distinguish three states, and the distinction is load-bearing:

- **Measured and verified** — produced by a command whose output is quoted.
- **Independence-proved** — verified against a genuinely separate measurement
  (e.g. per-strategy figures corroborated by a second agent using a different
  query path).
- **Undetermined** — deliberately left open rather than guessed (e.g. whether a
  sync failure can send-and-never-record; whether the 445 importable modules are
  reachable from any user action).

Anything presented as the first when it is really the third is a defect in the
argument, not in the code. Failures 3, 4 and 5 are exactly that.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
