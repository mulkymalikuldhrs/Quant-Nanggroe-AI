# T13.4 — Promotion only through `promote_strategy.py` (2026-11-30)

## Gate evidence

- Gate: G13
- Result: BLOCKED
- Scope: measured the sanctioned promotion path against the current v2 evidence. The path fails closed (good), but it cannot admit anything, for two independent reasons measured below.

## Measured

```
.venv\Scripts\python.exe scripts\promote_strategy.py \
    --strategy amihud_reversal --evidence data/oos_evidence/amihud_reversal.json
REFUSED: EVIDENCE_SCHEMA_V2_REQUIRED        (exit 1)

same refusal for vol_managed_momentum and hawkes_momentum
```

`data/trading_permission.json` is unchanged (`git status --short` empty for it;
map still `"strategies": {}`).

## Blocker 1 — evidence format gap

`scripts/build_oos_evidence_v2.py` emits a **report**:

```
{"schema": "qna.oos_evidence.v2", "strategy": ..., "folds": [...],
 "aggregate": {"oos_pf_net": ..., "oos_trades": ...}, "admission_decision": ...}
```

`scripts/promote_strategy.py` — via `_extract_entry()` and
`evaluate_permission()` — consumes a flat **entry**:

```
{"evidence_schema": "v2", "oos_profit_factor": ..., "oos_trades": ...,
 "oos_profit_factor_basis": "net", "wf_refit_per_fold": true,
 "deflated_sharpe_ratio": ..., "pbo": ..., "trade_list_sha256": ...}
```

`evidence_schema` vs `schema` is only the first mismatch; the builder also never
emits `deflated_sharpe_ratio`, `pbo`, or a trade list. No adapter exists, and no
current script produces the entry shape. So v2 report evidence is not
promotable as-is — refusal is correct but for a format reason, not a numeric
one.

## Blocker 2 — no admissible candidate

Even with a format adapter, the gate would refuse on the numbers:

| Strategy | OOS net PF | OOS trades | Gate effect |
|---|---|---|---|
| amihud_reversal | 1.3872 | 47 | `OOS_SAMPLE_TOO_SMALL` |
| vol_managed_momentum | 0.9966 | 143 | `OOS_PROFIT_FACTOR_BELOW_THRESHOLD` |
| hawkes_momentum | 0.8927 | 120 | `OOS_PROFIT_FACTOR_BELOW_THRESHOLD` |

Of the proof fields, only `deflated_sharpe_ratio` has an implementation
(`quant_nanggroe/engine/analytics/deflated_sharpe.py`). PBO has no producer
(`MAX_PBO` is enforced at `trading_permission.py:67`), and no trade-list hash is
emitted.

## Why this is recorded blocked, not done

Acceptance is `promote_strategy.py` exit 0 with docs updated. The path was run,
exited 1, and must exit 1: admitting anything here would require fabricating
proof fields the evidence does not contain. Closing it needs:

1. a builder-side entry emitter with DSR + PBO + trade list, or a conversion
   function owned by the promoter; and
2. a candidate that actually clears PF ≥ 1.30 on ≥ 200 net OOS trades.

Neither exists, and (2) cannot be manufactured without an edge.

## Note on the format gap's severity

It does not weaken safety: fail-closed refusal is the correct behaviour and no
order path is affected. It does make T4.2's evidence inert for promotion until
the adapter and PBO producer exist. That is a real, separate work item, not a
silent pass.
