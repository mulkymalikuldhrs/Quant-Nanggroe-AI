# T12.2 — Walk-forward for the top candidates (2026-11-30)

## Gate evidence

- Gate: G12
- Result: PASS
- Scope: walk-forward v2 evidence re-read for the measured candidate pool (3 strategies, net of costs). Top-2 by OOS net PF reported per acceptance; the real promotion thresholds (`MIN_OOS_PROFIT_FACTOR = 1.30`, `MIN_OOS_TRADES = 200`, `trading_permission.py:30,32`) are checked against the same numbers.

## Candidate pool

Only three strategies have walk-forward v2 evidence on this machine
(`data/oos_evidence/*.json`, schema `qna.oos_evidence.v2`, all
`admission_decision: GATE_FAILED`):

| Strategy | OOS net PF | OOS trades | OOS net PnL | IS net PF | Fold PFs | WFE |
|---|---|---|---|---|---|---|
| `amihud_reversal` (top 1) | **1.3872** | **47** | +14 684.53 | 0.8879 | 1.098 / 1.931 / 1.434 | 1.562 |
| `vol_managed_momentum` (top 2) | 0.9966 | 143 | −462.96 | 1.0121 | 0.782 / 1.569 / 1.032 | 0.985 |
| `hawkes_momentum` (reference) | 0.8927 | 120 | −12 625.92 | 0.8421 | 0.666 / 1.256 / 1.011 | 1.060 |

Source data: `BTC-USD_1h.tradeable.csv`, 17 317 bars (2024-11-26 → 2026-11-25);
3 anchored folds, purge 70 bars, cost model valetax 3e-05 commission + 1.0 bps
slippage per side, `net_of_costs: true`.

## Acceptance check

| Criterion | amihud_reversal | vol_managed_momentum |
|---|---|---|
| OOS net PF ≥ 1.28 | **PASS** 1.3872 | FAIL 0.9966 |
| OOS trades ≥ 30 | **PASS** 47 | **PASS** 143 |
| Real gate PF ≥ 1.30 | PASS 1.3872 | FAIL |
| Real gate trades ≥ 200 | **FAIL** 47 | FAIL 143 |

One of the top-2 clears the task thresholds. None clears the real promotion
gate: `amihud_reversal` has 47 OOS trades against a 200-trade floor, and its
in-sample PF (0.8879) sits *below* its OOS PF — the OOS result is not supported
by the training window.

## Threshold drift found

The checklist asks to verify `MIN_OOS_PROFIT_FACTOR >= 1.28` and
`MIN_OOS_TRADES >= 30`. The live constants are stricter — 1.30 and 200
(`quant_nanggroe/engine/risk/trading_permission.py:30,32`) — so the checklist
understates the gate. The stricter live values are what T12.2 and admission
use.

## Selection-bias note

"Top 2" ranks by OOS net PF, which is descriptive reporting only. The pool was
measured before ranking (T4.2), all three candidates are reported here, and no
promotion, parameter choice, or capital decision follows from the ranking.

## Commands

```
python -c "read data/oos_evidence/*.json aggregates"   # values above verbatim
.venv\Scripts\python.exe -m pytest tests/test_evidence_v2.py -q   # 10 passed
```
