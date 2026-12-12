# T14.1 — Independent validation of the tuned candidates (2026-11-30)

## Gate evidence

- Gate: G14
- Result: PASS
- Scope: adversarial second pass over the three measured candidates, recomputing every robustness statistic from `data/oos_evidence/*.json`. Acceptance requires a per-strategy validation report with specific numbers.

## Method

Source: schema-v2 walk-forward evidence (`qna.oos_evidence.v2`), 3 anchored
folds, purge 70 bars, net of commission (3e-05) and slippage (1.0 bps/side),
`BTC-USD_1h.tradeable.csv` (17 317 bars, 2024-11-26 → 2026-11-25). Statistics
recomputed here, not copied from the files' verdict fields:

- fold PF mean/σ/min/max
- fold trade counts and fold net PnL
- IS→OOS ratio and walk-forward efficiency (OOS PF / IS PF)
- count of folds with PF < 1.0 (negative-edge folds)

## Per-strategy results

### `amihud_reversal` — REJECT

| Statistic | Value |
|---|---|
| fold PF | 1.098 / 1.931 / 1.434 (mean 1.488, σ 0.342) |
| fold trades | 20 / 13 / 14 (sum 47) |
| fold net PnL | +1 701.9 / +7 547.1 / +5 435.5 |
| IS PF → OOS PF | 0.8879 → 1.3872 (ratio 1.562) |
| WFE | 1.562 |
| negative-edge folds | 0 of 3 |
| gate | PF PASS, **trades FAIL (47 < 200)** |

Every fold is profitable and the dispersion is moderate, but the sample is 47
trades and the OOS PF is *higher* than in-sample. A strategy that earns more out
of sample than in is the signature of a period effect the train window never
saw, not of a validated edge. Rejected on sample size alone; the IS/OOS anomaly
independently argues against admission.

### `vol_managed_momentum` — REJECT

| Statistic | Value |
|---|---|
| fold PF | 0.782 / 1.569 / 1.032 (mean 1.128, σ 0.329) |
| fold trades | 66 / 34 / 43 (sum 143) |
| fold net PnL | −15 803.7 / +14 004.5 / +1 336.2 |
| IS PF → OOS PF | 1.0121 → 0.9966 (ratio 0.985) |
| negative-edge folds | 1 of 3 |
| gate | PF FAIL, trades FAIL |

The aggregate PF is a break-even wash driven by a −15 803 loss in fold 0 that the
other two folds only partially recover. At 0.9966 the strategy is indistinguishable
from noise after costs.

### `hawkes_momentum` — REJECT

| Statistic | Value |
|---|---|
| fold PF | 0.666 / 1.256 / 1.011 (mean 0.978, σ 0.242) |
| fold trades | 52 / 33 / 35 (sum 120) |
| fold net PnL | −19 638.3 / +6 642.6 / +369.8 |
| IS PF → OOS PF | 0.8421 → 0.8927 (ratio 1.060) |
| negative-edge folds | 1 of 3 |
| gate | PF FAIL, trades FAIL |

Worst-in-pool tail (fold 0 PF 0.666, −19 638.3).

## Cross-strategy findings

1. **No candidate passes.** Best PF (amihud 1.3872) fails the 200-trade floor;
   the two strategies with adequate trade counts sit at or below PF 1.0.
2. **Fold dispersion is material.** σ of fold PF is 0.24–0.34 across all three;
   a 3-fold sample cannot separate edge from regime at that dispersion.
3. **Every strategy has at least one fold at or near break-even or worse.**
   None shows a stable positive-edge fold sequence.
4. **Only 3 folds per strategy.** WFE and DSR/PBO are not reliable at this depth;
   the honest conclusion is "not demonstrated", not "marginal".

## Limits (why this is not "independent")

This is a same-agent recomputation from the same artifacts. Independence means a
reviewer who did not build the evidence — that is Q4.5 and remains blocked on a
founder-chosen reviewer. The numbers here can be checked mechanically; the
*independence* claim cannot be made by this report, and the capital verdict
remains NO-GO.

## Commands

```
python -c "recompute fold PF mean/sd, IS/OOS ratio, negative-edge folds from data/oos_evidence/*.json"
```
