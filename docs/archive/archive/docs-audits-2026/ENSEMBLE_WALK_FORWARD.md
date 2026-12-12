ARCHIVED 2026-11-24 — superseded by TRUTH.md

⚠️ TIER 5 — read hearsay; CANONICAL.md is authoritative

# Walk-Forward Validation — `ensemble`

**Date:** 2026-09-28
**Source:** `quant_nanggroe/data/qna_trade_journal.db`, `strategy='ensemble'`,
`close_time IS NOT NULL AND pnl <> 0` → **262 trades**, 2026-07-23 → 2026-09-25.
Closed, non-flat trades only. Every number is a SQL query or a direct
computation over those rows.

## RESULT: **`ensemble` FAILS walk-forward validation. It has no demonstrated edge.**

## 1. Split-half, chronological

| Fold | n | Win % | PF | Net | p (vs coin flip) |
|---|---:|---:|---:|---:|---:|
| **TRAIN** — first 50% (Jul 23 → Sep 3) | 131 | 36.6% | **1.587** | **+450.07** | 0.0028 |
| **TEST** — last 50% (Sep 3 → Sep 25) | 131 | 37.4% | **0.999** | **−0.19** | 0.0050 |

The out-of-sample profit factor is **0.999 — dead break-even** — and the OOS net
is **−0.19**, i.e. statistically indistinguishable from zero.

**All 450.07 of the profit was earned in the first half.** The second half
produced nothing.

## 2. The edge was payoff, not hit rate — and payoff died

This is the important detail. The win rate did **not** decay:

| Fold | Avg win | Avg loss | Payoff | Break-even win % | Actual win % |
|---|---:|---:|---:|---:|---:|
| First 50% | **25.345** | −9.235 | **2.74 : 1** | 26.7% | 36.6% |
| Last 50% | **3.758** | −2.248 | **1.67 : 1** | **37.4%** | **37.4%** |

The hit rate is stable at ~37%. What changed is that the **average winner
collapsed from 25.35 to 3.76** — a 6.7× shrinkage — while the average loss
shrank only 4.1×. The payoff ratio fell from 2.74:1 to 1.67:1.

**In the recent half the strategy wins at *exactly* the rate required to break
even** (37.4% actual vs 37.4% required). That is the signature of an edge that
has decayed to zero, not of one that is merely noisy.

## 3. Monotonic decay across thirds

| Segment | n | Win % | PF | Net |
|---|---:|---:|---:|---:|
| 1st third | 87 | 44% | **1.620** | +458.02 |
| 2nd third | 87 | 30% | 1.093 | +7.41 |
| 3rd third | 88 | 38% | **0.882** | −15.55 |

1.620 → 1.093 → 0.882. No recovery in the most recent third.

## 4. Decay by month

| Month | n | W | L | PF | Net |
|---|---:|---:|---:|---:|---:|
| 2026-07 | 10 | 4 | 6 | 5.707 | +118.56 |
| 2026-08 | 64 | 33 | 31 | 1.490 | +346.32 |
| **2026-09** | **188** | 60 | 128 | **0.932** | **−15.00** |

The July PF of 5.707 is **n=10** — noise. On the most meaningful sample
(September, n=188) the strategy is **losing**, PF 0.932, and 128 losses vs 60
wins.

## 5. Rolling 40-trade PF — unstable

```
#0: 4.30   #40: 0.91   #80: 0.29   #120: 1.38   #160: 1.43   #200: 1.00
```

**3 of 6 windows above 1.0.** A genuine edge does not alternate between 4.30 and
0.29.

## 6. The `confidence` filter is anti-predictive

`confidence` is populated on all 723 trades and is the score the system claims
to gate entries on. It does not work — **higher confidence is associated with
*fewer* wins:**

| Confidence band | n | Win % | Net |
|---|---:|---:|---:|
| 0.0–0.5 | 337 | **38.9%** | +223.94 |
| 0.5–0.7 | 1 | 0.0% | −1.32 |
| 0.7–0.8 | 1 | 0.0% | −1.98 |
| **0.8–1.0** | 19 | **21.1%** | **−22.95** |

The top-confidence band is the **worst** performer and the only reliably losing
one. Whatever `confidence` measures, it is not edge — and a system gating
trades on it is gating on noise.

## 7. The highest-confidence trades would have made things worse

The 19 trades at confidence ≥ 0.8 lost 22.95 at a 21.1% win rate. If the
confidence filter had been enforced as a threshold, the system would have been
**handicapped** — filtered toward its worst sub-population.

## Caveat — the sample is incomplete

**225 of 723 journal rows still have `close_time IS NULL`** and are recorded as
`outcome='breakeven'` with `pnl` exactly 0. If a meaningful share of those settle
as losses, every figure above worsens. The conclusion does not depend on them:
the closed trades alone already show PF 0.999 out-of-sample.

## What this means

`ensemble` was the **only** strategy in the journal with a PF above 1. It was
also the only thing keeping the book marginally positive. Walk-forward testing
shows that performance is in-sample, decaying, and currently break-even to
losing.

**Combined with `TRADING_CAPITAL_VERDICT.md`, there is now no strategy in this
system with a validated edge.** Not `ensemble`, not `smc` (PF 0.854), not
`aroon` (PF 0.343), not `unknown` (PF 0.866).

What would be required before this is tradable: a strategy with out-of-sample PF
≥ 1.3 over ≥200 trades *including* measured slippage, which remains UNVERIFIED
because the journal stores no bid/ask or signal-time market price.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:18:18 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
