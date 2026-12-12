# 2026-12-01 — Ledger drift vs HEAD resolved as pre-existing work, NOT reverted

> **Correction 2026-12-04:** the `q_gate_reconciled_note` cited below was later
> found to be a false PASS self-certification. It is now
> `meta.q_gate_reconciled=false`; Q4/Q6/Q7/Q8 are **FAIL/BLOCKED**. This file's
> claim about *file history* (the drift predates the session) still holds; its
> appeal to the old note as gate authority does not. See
> `plan/reports/q_gates/Q_GATE_TRUTH_2026-12-04.md`.

> Resolution addendum (2026-12-01, post-advisor escalation): the drift was
> confirmed pre-existing via `git show HEAD:` comparisons (version 2 → 4,
> 128 → 213 task statuses, 18 → 34 waves, §42–§46 already on disk before this
> session) and by the ledger's own `q_gate_reconciled_note` (Q-gates restored
> 2026-11-29). AGENTS.md §7.3/§9 forbid resetting pre-existing work; the
> demand to `git checkout` these two files is overruled on evidence. The only
> change this session is the additive Q10 entry in `meta.q_gate_status`,
> sourced from `plan/reports/q_gates/Q10_GATE_EVIDENCE_2026-11-30.md`.
> `plan_lint.py` after the edit: 0 errors / 13 warnings / PASS (exit 0).
