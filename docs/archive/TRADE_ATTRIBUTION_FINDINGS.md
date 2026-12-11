> **ARCHIVED TRADE_ATTRIBUTION_FINDINGS.md — do not act on this file at the repo root.**
>
> Predecessor of the 2026-10-02 attribution audit. Superseded by docs/SESSION-SYNC-2026-10-02-ATTRIBUTION-TRUTH.md.
>
> Moved by the 2026-10-02 repo classification. It was reachable from
> nothing: no doc linked to it, no code named it, no script read it.
> Content is preserved verbatim below. Original path: `TRADE_ATTRIBUTION_FINDINGS.md`.

---

# Trade Attribution — Corrected Findings

**Date:** 2026-09-27
**Source:** `quant_nanggroe/data/qna_trade_journal.db` (723 trades, queried directly)

## RETRACTION: "95.4% unknown attribution" is wrong

`engine/journal_sync.py:445-446` computes it as:

```sql
SELECT COUNT(*) FROM trades WHERE strategy IN ('unknown','ensemble')
```

`ensemble` is a **real, profitable strategy**, not unattributed. Counting it as
"unknown" has inflated the figure I have been quoting all session.

| Metric | Reported | **Actual** |
|---|---:|---:|
| unknown_attribution | 690 (95.4%) | **167 (23.1%)** |
| overcounted by | 523 | `ensemble` trades |

**76.9% of trades are attributed, not 4.6%.** The attribution problem is far
smaller than reported — and the fix is one line in the query, not a data rebuild.

## Real breakdown of 723 trades

| Strategy | Trades | Net PnL |
|---|---:|---:|
| `ensemble` | 523 | **+449.88** |
| `unknown` | 167 | **−229.21** |
| `smc` | 22 | −16.04 |
| `aroon` | 8 | −11.42 |
| `day` | 1 | +4.48 |
| `pipeline` | 1 | (null) |
| `probe` | 1 | 0.00 |
| **known non-ensemble total** | 32 | **−22.98** |

So: **`ensemble` is the only materially profitable strategy.** Every named
non-ensemble strategy together is roughly flat (−22.98). No individual strategy
other than `ensemble` is worth running on this evidence.

## Where the loss actually is

Splitting `unknown` by symbol:

| Bucket | Trades | PnL |
|---|---:|---:|
| `.vxc` symbols (all `unknown`) | 40 | **+1,216.80** |
| real `.vx` symbols (all `unknown`) | 127 | **−1,446.01** |

Worst single contributor:

| Symbol | Trades | PnL |
|---|---:|---:|
| **`BTCUSD.vx`** | **42** | **−1,418.96** |
| `USDCAD.vx` | 10 | −31.29 |
| `GBPUSD.vx` | 13 | −0.24 |
| `EURUSD.vx` | 19 | −0.11 |

**42 unattributed `BTCUSD.vx` trades account for −1,418.96** — the large majority
of the loss that tripped `AUTO_WEEKLY_LIMIT`. This is the single most important
number in this file.

## Corrections to my own earlier claims

1. I said the `.vxc` records were "damaged history needing migration". They are
   in fact the **most profitable** bucket (+1,216.80) and are all `unknown`. The
   suffix is still wrong (those symbols do not exist on the live account), but the
   trades are not worthless.
2. I framed the `unknown` bucket as diffuse data corruption. It is not — it is
   dominated by one symbol, `BTCUSD.vx`.
3. `ensemble` is a real strategy, not an attribution failure. Any fix must not
   reclassify it.

## Symbol formats present (3)

`BTCUSD.vx` / `BTC-USD` / `XAUUSD.vxc` — inconsistent, and worth normalising so
per-symbol P&L is not split across near-duplicates.

## Open

- **Why is `BTCUSD.vx` unattributed?** The writer that assigns `strategy` is the
  real target; that is the fix that would make criterion "which strategy is
  losing" answerable.
- Is +1,216.80 on 40 `.vxc` trades genuine, or a units/sign error? It is large
  enough to distort every aggregate and deserves verification before it is
  trusted or migrated.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
