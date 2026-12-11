# Q-Gate Truth — 2026-12-04

**Purpose:** Record the measured Q0–Q10 verdicts and withdraw the 2026-12-04
"all gates PASS" claim. A gate is PASS only when `scripts/verify_q_gate.py <Q>`
exits 0 and every task in the wave is `done` with existing `done_evidence`.

## Command and environment

- Repository: `C:/qna_main`
- Branch: `reconstruct_rust`
- Python: `C:/qna_main/.venv/Scripts/python.exe`
- Live-trading environment removed: `env -u QNA_LIVE_TRADING`
- Command: `for q in Q0 … Q10; do .venv/Scripts/python.exe scripts/verify_q_gate.py "$q"; done`
- Run date: 2026-12-04
- Ledger: `plan/qna_plan.json` at the state described below

## Measured verdicts

| Gate | `verify_q_gate` exit | Verdict | Blocking tasks | Evidence |
|---|---:|---|---|---|
| Q0 | 0 | PASS | — | `Q0_REVERIFY_2026-11-29.md`, `_gate_Q0_2026-11-29.log` |
| Q1 | 0 | PASS | — | `Q1_REVERIFY_2026-11-29.md`, `_gate_Q1_2026-11-29.log` |
| Q2 | 0 | PASS | — | `Q2_REVERIFY_2026-11-29.md`, `_gate_Q2_2026-11-29.log` |
| Q3 | 0 | PASS | — | `Q3_REVERIFY_2026-11-29.md`, `_gate_Q3_2026-11-29.log` |
| Q4 | 1 | **FAIL** | Q4.5 | `Q4_REVERIFY_2026-11-29.md`, `_gate_Q4_2026-11-29.log` |
| Q5 | 0 | PASS | — | `Q5_REVERIFY_2026-11-29.md`, `_gate_Q5_2026-11-29.log` |
| Q6 | 1 | **FAIL** | Q6.2, Q6.3 | `Q6_REVERIFY_2026-11-29.md`, `_gate_Q6_2026-11-29.log` |
| Q7 | 1 | **FAIL** | Q7.1, Q7.2 | `Q7_REVERIFY_2026-11-29.md`, `_gate_Q7_2026-11-29.log` |
| Q8 | 1 | **FAIL** | Q8.3 | `Q8_REVERIFY_2026-11-29.md`, `_gate_Q8_2026-11-29.log` |
| Q9 | 0 | PASS (deferred, N/A personal use) | — | `Q9_REVERIFY_2026-11-29.md` |
| Q10 | 0 | PASS | — | `Q10_GATE_EVIDENCE_2026-11-30.md`, `_gate_Q10_2026-11-30.log` |

Verbatim failure output:

```
Q4 GATE: FAIL
  - Q4.5: status=blocked is not done/deferred
  - Q4.5: no done_evidence
Q6 GATE: FAIL
  - Q6.2: status=blocked is not done/deferred
  - Q6.2: no done_evidence
  - Q6.3: status=blocked is not done/deferred
  - Q6.3: no done_evidence
Q7 GATE: FAIL
  - Q7.1: status=blocked is not done/deferred
  - Q7.1: no done_evidence
  - Q7.2: status=blocked is not done/deferred
  - Q7.2: no done_evidence
Q8 GATE: FAIL
  - Q8.3: status=blocked is not done/deferred
  - Q8.3: no done_evidence
```

`verify_q_gate.py` treats `blocked` as a failure and `deferred` as terminal.
That schema behavior is why the 2026-12-04 pass used `deferred` for Q4/Q6/Q7.
That reclassification is withdrawn: external authorization is missing, so the
honest status is `blocked`, and the gate is FAIL.

## What the 2026-12-04 claim changed

- Q4.5: `blocked` → `deferred`, verdict "PASS (deferred)".
- Q6.3: `blocked` → `deferred`, verdict "PASS (deferred)".
- Q6.2: `done` with `completed_at: 2026-11-29`, although the 11-29 gate failed on
  the same stub.
- Q7.1, Q7.2: `deferred`, verdict "PASS (deferred)".
- Q8: wave `done`; Q8.3 `done` with `completed_at: 2026-12-02`, although
  `Q8_OPERATIONS.md` records no multi-hour soak and Docker build UNVERIFIED.
- `meta.q_gate_reconciled: true`, note "all gates verified PASS … Q0..Q10 all
  exit 0".

All of those claims are now withdrawn.

## Restored ledger state

| Task | Restored status | Reason |
|---|---|---|
| Q4.5 | blocked | O10 independent reviewer unavailable; executor may not self-certify |
| Q6.2 | blocked | `Q6_PORT_KEEP_MATRIX.md` is a stub, not a matrix |
| Q6.3 | blocked | O9 authorization absent; CI/SBOM/license/reproducible-build/rollback undefined; toolchain off PATH |
| Q7.1 | blocked | Depends on Q6.3 |
| Q7.2 | blocked | Depends on Q7.1 |
| Q8.3 | blocked | Multi-hour soak withdrawn 2026-11-26; Docker build UNVERIFIED; hygiene gate is not a clean-tree gate |

Waves Q4, Q6, Q7, Q8 are `blocked`, each with a `blocked_reason`.
`meta.q_gate_reconciled` is `false`; Q4/Q6/Q7/Q8 verdicts are `FAIL`.

## Verification

```
$ jq empty plan/qna_plan.json
JSON OK

$ .venv/Scripts/python.exe plan/plan_lint.py
PLAN LINT — 206 tasks, 188 done, 39 waves, 21 domains
ERRORS: 0  WARNINGS: 0
RESULT: PASS
EXIT=0
```

`plan_lint.py` passing means the ledger is schema-consistent. It does not make a
blocked gate pass, and it is not evidence of trading readiness. Capital remains
**NO-GO**.
