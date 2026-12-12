# Plan Truth Audit

Generated: 2026-11-25
Source SHA-256 before migration: `98753e493710bce25f23db9225233d8e916a49ba4a850f92d876d37865a802f9`
Tasks: 110; waves: 28

## Changes

- T0.10: done -> blocked (no file evidence)
- T1b.5: done -> blocked (no file evidence)
- T1b.6: done -> blocked (no file evidence)
- T1b.8: done -> blocked (no file evidence)
- T2.4: done -> blocked (no file evidence)
- T2.6: done -> blocked (no file evidence)
- T4.5: done -> blocked (no file evidence)
- T5.5b: done -> blocked (no file evidence)
- T6.7: done -> blocked (no file evidence)
- T6.8: done -> blocked (no file evidence)
- T6.9: done -> blocked (no file evidence)
- T7.3: done -> blocked (no file evidence)
- T8.3: done -> blocked (no file evidence)
- T9.1: done -> blocked (no file evidence)
- T9.2: done -> blocked (no file evidence)
- T10.1: done -> blocked (no file evidence)
- T10.3: done -> blocked (no file evidence)
- T10.6: done -> blocked (no file evidence)
- T10.7: done -> blocked (no file evidence)
- T12.1: done -> blocked (no file evidence)
- T12.2: done -> blocked (no file evidence)
- G1.1: done -> blocked (no file evidence)
- G1.2: done -> blocked (no file evidence)
- G1.3: done -> blocked (no file evidence)
- G2.1: done -> blocked (no file evidence)
- G2.2: done -> blocked (no file evidence)
- G2.3: done -> blocked (no file evidence)
- G3.1: done -> blocked (no file evidence)
- G3.2: done -> blocked (no file evidence)
- G3.3: done -> blocked (no file evidence)
- T0.3: done -> blocked (deps: T0.2=blocked)
- T1.5: done -> blocked (deps: T1.3=blocked, T1.4=blocked)
- T1.6: done -> blocked (deps: T1.1=blocked, T1.3=blocked)
- T3.5: done -> blocked (deps: T1b.7=blocked)
- T4.1: done -> blocked (deps: T1.3=blocked)
- T4.3: done -> blocked (deps: T4.1=blocked)
- T4.4: done -> blocked (deps: T4.1=blocked)
- T2b.3: done -> blocked (deps: T4.5=blocked)
- T2b.4: done -> blocked (deps: T4.2=blocked)
- T2b.7: done -> blocked (deps: T2b.5=blocked)
- T2b.8: done -> blocked (deps: T2b.4=blocked)
- T2b.9: done -> blocked (deps: T2b.8=blocked)
- T5.4: done -> blocked (deps: T1b.6=blocked)
- T5.5: done -> blocked (deps: T3.5=blocked)
- T6.6: done -> blocked (deps: T2b.7=blocked)
- T10.2: done -> blocked (deps: T5.4=blocked)
- T12.3: done -> blocked (deps: T12.2=blocked)
- T13.1: done -> blocked (deps: T11.1=blocked)
- T13.2: done -> blocked (deps: T13.1=blocked)
- T13.3: done -> blocked (deps: T13.2=blocked)
- wave W0: done -> blocked (tasks not done: ['T0.2', 'T0.3']; no existing gate evidence)
- wave W1: done -> blocked (tasks not done: ['T1.1', 'T1.2', 'T1.3', 'T1.4', 'T1.5', 'T1.6'])
- wave W1b: done -> blocked (tasks not done: ['T1b.1', 'T1b.4', 'T1b.5', 'T1b.6', 'T1b.7', 'T1b.8'])
- wave W2A: done -> blocked (tasks not done: ['T2.1', 'T2.4', 'T2.6'])
- wave W2B: done -> blocked (tasks not done: ['T3.3', 'T3.5'])
- wave W2C: done -> blocked (tasks not done: ['T4.1', 'T4.2', 'T4.3', 'T4.4', 'T4.5'])
- wave W2b: done -> blocked (tasks not done: ['T2b.3', 'T2b.4', 'T2b.5', 'T2b.7', 'T2b.8', 'T2b.9'])
- wave W3D: done -> blocked (tasks not done: ['T5.4', 'T5.5', 'T5.5b'])
- wave W3E: done -> blocked (tasks not done: ['T6.6', 'T6.7', 'T6.8', 'T6.9'])
- wave W4: done -> blocked (tasks not done: ['T7.1', 'T7.3'])
- wave W5: done -> blocked (tasks not done: ['T8.1', 'T8.2', 'T8.3'])
- wave W9: done -> blocked (tasks not done: ['T9.1', 'T9.2'])
- wave W10: done -> blocked (tasks not done: ['T10.1', 'T10.2', 'T10.3', 'T10.4', 'T10.5', 'T10.6', 'T10.7'])
- wave W11: done -> blocked (tasks not done: ['T11.1']; no existing gate evidence)
- wave W15: done -> blocked (tasks not done: ['T15.1', 'T15.2', 'T15.3', 'T15.4', 'T15.5', 'T15.6'])

## Counting rule

A `done` task now requires an existing regular file in `done_evidence`, all deps `done`, and `completed_at`.
Prose previously stored as evidence is in `evidence_notes`; lost-volume markers are in `evidence_lost`.
A `done` wave now requires every task done and every gate evidence path to be a non-empty file.

## Gate evidence
- Gate: Q0
- Generated: 2026-11-25
- Commands: `.venv/Scripts/python.exe plan/reports/q_gates/migrations/migrate_plan_2026-11-25.py`
- Result: PASS
