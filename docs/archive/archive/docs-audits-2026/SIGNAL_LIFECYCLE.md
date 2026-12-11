ARCHIVED 2026-11-24 — superseded by STATUS_INDEX.md

# Signal & trade lifecycle — measured 2026-10-01

Traced from the order-send sites through to the journal. Every count and
line number below was measured or read, not inferred.

## Where a trade is opened and recorded

**It is not recorded at open time by the execution path.** The journal is
written by a *broker deal poll*, not by the code that sends the order.

Three distinct send sites exist:

| Path | File |
|---|---|
| Primary broker adapter | `quant_nanggroe/connectors/mt5_broker.py:269` |
| Engine MT5 adapter | `quant_nanggroe/engine/execution/brokers/mt5_adapter.py:155` |
| COT position guard (forced close) | `quant_nanggroe/engine/risk/cot_position_guard.py:230` |

Grepping the 12 lines after each `order_send` for `journal|record|insert|sync`
returns **nothing**. No send path writes to the journal.

The journal write is `journal_sync.py:574`, an `INSERT INTO trades` driven by
`mt5.history_deals_get` at `:448`.

## The exposure window

The sync is scheduled by `candle_scheduler.py:342`, on `tick_count % 3600 == 0`
— **hourly**, and only while the daemon is running.

So a trade can be **filled at the broker and absent from the journal for up to
an hour**, and absent entirely if the daemon stops before the next tick.

Two things bound this and were verified rather than assumed:

- **Window overlap.** `journal_sync.py:441` starts from `last_sync - 1 hour`, so
  a tick that misses a boundary self-heals on the next one instead of losing the
  deal permanently.
- **No double-count.** `ticket INTEGER UNIQUE` (`:132`) plus an existence check
  at `:550` means the 1-hour overlap re-reads rows without re-inserting them.

This is a deliberate trade: poll-then-record rather than write-on-send, because
the broker's deal history is the authoritative record of what actually filled.
The cost is the window above. **This is the one place where an order can be sent,
fill at the broker, and not yet appear locally.**

## What is NOT yet proven

Whether any code path can send an order **and never** record it — e.g. a send
that succeeds while every subsequent sync fails, or a path that bypasses
`async_sync_mt5_deals` entirely. The hourly failure is logged
(`candle_scheduler.py:348`) but nothing escalates it. **Undetermined**, and it is
the right next question rather than a conclusion.

## The unmeasured-exit partition (verified)

The 723-row journal partitions exactly, with no overlap:

| outcome | pnl | close_time | n | meaning |
|---|---|---|---:|---|
| loss | real | set | 223 | measured loss |
| win | real | set | 135 | measured win |
| loss | `0.0` | set | 140 | **unmeasured** exit, filed as loss |
| breakeven | `0.0` | **NULL** | 224 | **unmeasured** exit, filed as breakeven |
| open | NULL | NULL | 1 | genuinely live |

**364 rows are unmeasured exits** (140 + 224). Confirmed two ways:
`exit_price = 0.0 AND pnl = 0.0` → 364, and `outcome='open'` → 1.

`sum(pnl)` over those 364 is **exactly 0.0**, which is why the profit factor is
unchanged (1.071006) with or without them — a `0.0` adds `0.0` to both gross
legs. The distortion is in counts, not the ratio: win rate 18.67% as filed.

**Exit price is the discriminator, not P&L.** A row with a real exit price and a
*measured* `0.0` P&L is a genuine breakeven. There are currently **zero** such
rows, so today the discriminator is not doing any work — but it is what keeps a
future real breakeven from being destroyed by this fix.

## Two predicates that must agree

The migration (`journal_sync.py:243`) and the disclosure
(`scripts/measure_oos_evidence.py:140`) independently encode "unmeasured". They
must select the same rows, or the migration would re-file rows the report still
counts, or vice versa.

Verified by execution, not by reading:

```
disclosure predicate (NOT IN ('open','unresolved'))  -> 364
migration  predicate (!= 'open' AND != 'unresolved')  -> 364
AGREE: True
```

An external audit tool reported these as a *conflict*. They are not — they are
the same predicate written two ways, and they agree.

## Per-strategy results (measured, unresolved excluded)

| strategy | n filed | unresolved | n measured | W | L | win rate | PF | net |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ensemble | 523 | 261 | 262 | 97 | 165 | 37.0% | 1.473 | +449.88 |
| **unknown** | 167 | 102 | 65 | 29 | 36 | 44.6% | **0.866** | **−229.21** |
| smc | 22 | 0 | 22 | 6 | 16 | 27.3% | 0.854 | −16.04 |
| aroon | 8 | 0 | 8 | 2 | 6 | 25.0% | 0.343 | −11.42 |
| day | 1 | 0 | 1 | 1 | 0 | 100% | no loss | +4.48 |
| pipeline | 1 | 0 | 1 | 0 | 0 | — | no loss | 0.00 |
| probe | 1 | 1 | 0 | — | — | — | — | — |

**The registry registers 85 strategies. Seven appear in the journal, and 167 of
723 rows (23%) are labelled `unknown`** — unattributed. `unknown` is the
*second-largest* bucket by gross exposure and the **only large bucket that
loses money**: PF 0.866, net −229.21. The single biggest loss cluster in the
book is trades nobody can attribute.

Every strategy with n < 30 — `smc` (22), `aroon` (8), `day`/`pipeline`/`probe`
(1 each) — is statistically meaningless and is listed only so its existence is
on record, not as evidence for anything.

## Profit concentration — the number that actually matters

`ensemble`, measured rows only:

```
net P&L            : +449.88
top 5 trades       : +628.53   (139.7% of net)
net WITHOUT top 5  : -178.65
best single trade  : +172.59
```

**Five trades out of 262 produce 140% of the net result.** Remove them and the
strategy loses money. The edge is far thinner than PF 1.473 suggests, which is
why PF alone must never be the promotion criterion.

## The 140 auto-detected closes are one bulk event, not 140 trades

`close_reason='position gone from MT5 (auto-detected)'` marks 140 rows with
`pnl=0.0`. Their timestamps are degenerate:

```
close_time  2026-08-08 01:20 ->  92 rows
close_time  2026-08-08 01:21 ->  48 rows
open_time   spans 2026-08-04 .. 2026-08-07  (4 distinct days)
```

**140 positions opened across four days were all closed inside a two-minute
window.** That is a single bulk reconciliation, not 140 independent exits. Any
per-trade statistic over those rows describes the reconciliation, not the
trading. All 155 such rows carry magic `888888`, the default — unattributed.

**The code that wrote them no longer exists.** `'position gone from MT5'` appears
nowhere in `quant_nanggroe/**/*.py`; it survives only in
`tests/test_journal_unresolved.py:191` and in docs. So this cannot recur through
that path — but the 140 historical rows remain in the book and remain
unmeasured. The fix prevents recurrence; it does not repair history. Those are
different claims and only the first one is true.
<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
