# Gate evidence debt — W waves — 2026-11-27

Measured with the corrected `scripts/verify_q_gate.py`
(`resolve_wave()` + at-least-one-evidence-block rule, committed in this
worktree, not yet committed to git).

## Why this exists

Before today the checker accepted only `Q[0-9]` as a gate selector. The ledger
keys 20 of its 29 waves as `W0..W16` with gate ids `G0..G16`, so two thirds of
the roadmap could not be checked at all: `verify_q_gate.py G1` exited 2 with
`invalid gate`. A run that never evaluated a wave is not a passing wave.

With the selector fixed, each W-wave task is evaluated against its own
`done_evidence`. All 119 W-wave tasks fail one specific check: no evidence file
contains the `## Gate evidence` summary block (106 problem lines; some tasks
also report a `blocked` status). Of the 40 Q-wave tasks, the task-level check
passes for every task that is `done`; the Q gates that still fail do so because
of genuinely blocked tasks (Q4, Q6, Q7, Q9).

## Measured state

| Wave | Gate | Tasks | Verdict | Tasks missing the block |
|---|---|---|---|---|
| W0 | G0 | 3 | FAIL | 4 |
| W1 | G1 | 6 | FAIL | 7 |
| W1b | G1b | 8 | FAIL | 8 |
| W2A | G2 | 6 | FAIL | 6 |
| W2B | G3 | 6 | FAIL | 7 |
| W2C | G4 | 5 | FAIL | 5 |
| W2b | G2b | 9 | FAIL | 9 |
| W3D | G5 | 7 | FAIL | 7 |
| W3E | G6 | 10 | FAIL | 10 |
| W4 | G7 | 3 | FAIL | 3 |
| W5 | G8 | 3 | FAIL | 3 |
| W9 | G9 | 2 | FAIL | 2 |
| W10 | G10 | 7 | FAIL | 7 |
| W11 | G11 | 1 | FAIL | 1 |
| W12 | G12 | 3 | FAIL | 4 |
| W13 | G13 | 4 | FAIL | 5 |
| W14 | G14 | 2 | FAIL | 2 |
| W15 | G15 | 6 | FAIL | 7 |
| W16 | G16 | 9 | FAIL | 9 |

"Tasks missing the block" counts problem lines, which can exceed task count when
a task is also `blocked` (status + block problems).

## What this does not mean

- It does not mean those tasks' acceptance commands were not run. Many were,
  and their reports exist.
- It does not authorize adding `- Result: PASS` to a report whose acceptance was
  never re-run. A block is a claim; the claim must be backed by a captured
  command and exit code.

## One Q-wave task surfaced and was closed

Repairing the stale wave lists also made `Q2.8` visible to the `Q2` gate for the
first time. Its evidence report carried no block; its acceptance subset was
re-run (28 passed, ruff exit 0) and the block was added to
`plan/reports/q_gates/Q2_INSTRUMENT_AWARE_SIZING_2026-11-26.md`. `Q2` passes.
`Q2` had "passed" before only because two of its tasks were invisible.

## Disposition

Per-wave evidence reports are a separate work item. The corrective order is:
re-run each task's acceptance command, capture exit code and output, then write
the `## Gate evidence` block from that capture. Do not batch-stamp PASS blocks.

Recorded here rather than by editing 100 tasks' status in one pass, which would
be exactly the fabricated-evidence failure this repository forbids.

## Negative control

`tests/test_verify_q_gate.py::test_no_file_with_block_still_fails` proves a task
whose evidence files exist but carry no block is still rejected, so the relaxed
rule did not turn the check into a no-op.
