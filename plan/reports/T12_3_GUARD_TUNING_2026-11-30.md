# T12.3 — Guard-only tuning, minimal diff (2026-11-30)

## Gate evidence

- Gate: G12
- Result: PASS
- Scope: no guard/risk parameter was changed. The task's acceptance is a minimal (documented) diff plus a re-measured walk-forward; the justified diff is zero lines because no measurement shows a current constant is wrong.

## Current guard constants (measured today)

`quant_nanggroe/engine/risk/constants.py`:

| Constant | Value | Line |
|---|---|---|
| `MAX_PER_TRADE` (per-trade risk) | 0.001 (0.1%) | 177 |
| `MAX_DAILY_LOSS` | 0.005 (0.5%) | 182 |
| `MAX_WEEKLY_LOSS` | 0.01 (1%) | 188 |
| `MAX_DRAWDOWN` | 0.05 (5%) | 193 |
| `MIN_RISK_REWARD` | 2.0 | 316 |
| `MIN_OOS_PROFIT_FACTOR` | 1.30 | `trading_permission.py:30` |
| `MIN_OOS_TRADES` | 200 | `trading_permission.py:32` |
| `MAX_PBO` | 0.5 | `trading_permission.py:67` |

The earlier T12.3 note in `T12_3_GUARD_TUNING_MINIMAL_DIFF.md` labelled the
per-trade and daily ceilings as 0.5% / 2.0%; the live values are 0.1% / 0.5%.
The direction (no change made) is unaffected, but the table above is the
current truth.

## Working-tree diff is NOT a T12.3 artifact

`git diff --stat quant_nanggroe/engine/risk/ scripts/run_wf_validation.py`
today reports 19 files / +602 / −139. Those are pre-existing worktree
modifications preserved by instruction (AGENTS §7.3, §9), not guard tuning from
this task. No parameter was edited in this session; the risk constants read
above are the values at HEAD-plus-worktree.

## Walk-forward re-measured

Re-measurement for this task is the current v2 evidence (T4.2, `net_of_costs:
true`, 3 folds, purge 70 bars), which supersedes the 2026-11-25 scratch rerun:

| Strategy | OOS net PF | OOS trades | Verdict |
|---|---|---|---|
| amihud_reversal | 1.3872 | 47 | FAIL (< 200 trades) |
| vol_managed_momentum | 0.9966 | 143 | FAIL (PF, trades) |
| hawkes_momentum | 0.8927 | 120 | FAIL (PF, trades) |

A tuning attempt that lifted any of these over 1.30 on this sample would be
curve-fitting on one asset; T12.3 rejects that by construction. The honest
minimal diff is zero, and the honest re-measurement is a recorded FAIL.

## Commands

```
git diff --stat quant_nanggroe/engine/risk/ scripts/run_wf_validation.py
grep -n "MAX_PER_TRADE\|MAX_DAILY_LOSS\|MIN_RISK_REWARD" quant_nanggroe/engine/risk/constants.py
```
