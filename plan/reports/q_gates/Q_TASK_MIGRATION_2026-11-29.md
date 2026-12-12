# Q Task Migration — 2026-11-29

Source before run: 239 modified / 57 deleted / 202 untracked; HEAD `9d196bbe`
New plan sha256: `1763da8ea97193a244370ba397192dd80d9ac2b4e24891d1272aff23f541a50d`
Tasks: 165; waves: 31; domains: 21
Q tasks restored: 38

Restores the 38 Q0.1–Q9.3 tasks dropped by the 2026-11-28 ledger rebuild.
Legacy W/R/G tasks are preserved; no Q task depends on a W/R/G task.
Initial wave status is `review`; a wave becomes `done` only after
`scripts/verify_q_gate.py <Q>` exits 0 on 2026-11-29 evidence.

## Gate evidence
- Gate: Q0
- Generated: 2026-11-29
- Commands: `.venv/Scripts/python.exe plan/reports/q_gates/migrations/readd_q_tasks_2026-11-29.py`
- Result: PASS
