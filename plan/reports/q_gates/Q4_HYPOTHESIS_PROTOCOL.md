# Q4_HYPOTHESIS_PROTOCOL.md — Hypothesis Registry and Experiment Protocol

Generated: 2026-11-25

## Current state

There is **no hypothesis registry** in the repository. There is a strategy
registry (96 classes) and a dossier template
(`docs/STRATEGY_DOSSIER_TEMPLATE.md`, 7 lines). Neither is a hypothesis ledger.
No file in `plan/` or `docs/` records hypothesis → experiment → verdict
lineage.

This document defines the protocol that a registry must implement. It does not
claim the registry exists.

## Required record (minimum schema)

```json
{
  "hypothesis_id": "H-YYYYMMDD-NNN",
  "title": "one sentence",
  "economic_rationale": "why this should persist after costs",
  "falsifiable_prediction": "a direction and magnitude, not 'it works'",
  "universe": ["EURUSD"],
  "data_snapshot": {"path": "...", "sha256": "...", "timezone": "UTC"},
  "period": {"is_start": "...", "is_end": "...", "oos_start": "...", "oos_end": "..."},
  "cost_model": {"commission_per_lot": 0, "spread": "measured", "slippage": "assumption"},
  "parameters": {"fixed": {}, "searched": {}},
  "trials": 1,
  "owner": "name or role",
  "state": "PROPOSED|PREREGISTERED|RUNNING|MEASURED|REJECTED|ADMITTED",
  "reason_code": "...",
  "evidence_path": "...",
  "created_at": "...",
  "updated_at": "..."
}
```

## Lifecycle and allowed transitions

```
PROPOSED → PREREGISTERED → RUNNING → MEASURED → REJECTED
                                         └────→ ADMITTED (human only)
```

- `MEASURED` requires a data snapshot hash, a run command, and an artifact.
- `REJECTED` requires a reason code (failed OOS, insufficient trades, unstable
  folds, cost-negative, multiple-testing failure).
- `ADMITTED` is **not** an agent decision. It requires the independent review
  (Q4.5) and the human admission path in `CANONICAL.md`.
- Any rerun with changed parameters creates a new record or increments `trials`;
  it must never overwrite the prior result.

## Experiment rules

1. **Preregister before running.** Write the prediction, universe, period,
   parameters, trial count, and rejection threshold first.
2. **Freeze the snapshot.** Record SHA-256 of the bar file and the code HEAD.
   No result is accepted against an unhashed dataset.
3. **Purge/embargo.** Adjacent overlapping labels require a purge gap and an
   embargo; the walk-forward code uses `purge_bars=5` in the measured stats.
4. **Costs are mandatory.** Gross Sharpe is not a result. Report commission,
   spread, slippage, swap/funding, and rejected orders.
5. **Multiplicity.** Log every trial. Deflated Sharpe / PBO must account for the
   number of trials, not just the winner.
6. **OOS is locked.** OOS may be evaluated once per preregistered hypothesis.
   Repeated looks are in-sample.
7. **Negative control.** Run the same pipeline on shuffled or synthetic data and
   show it does not produce the claimed edge.
8. **Unresolved stays unresolved.** No missing trade is silently dropped or
   turned into a zero.

## Current evidence posture

| Item | State |
|------|-------|
| Hypothesis registry file | absent |
| Preregistered experiments | 0 found |
| OOS evidence files | 3, all `GATE_FAILED` |
| Permission ledger | 0 strategies |
| Independent validation | not performed (Q4.5 blocked) |

The absence of a registry is itself a finding: the repo can generate strategy
classes faster than it can record why any of them should work.

## Gate evidence
- Gate: Q4
- Generated: 2026-11-25
- Commands: `test -d plan && test -f docs/STRATEGY_DOSSIER_TEMPLATE.md`; repository search for hypothesis/experiment records
- Result: PASS
