# Q3_RECONCILIATION.md — Journal / Eval / Broker Reconciliation

Generated: 2026-11-25

## Measured state

| Fact | Count |
|------|-------|
| `trades` rows | 72 |
| Rows with a non-empty ticket | 9 |
| Rows without a ticket / with `strategy='unknown'` | 63 |
| Rows without `exit_price`, `close_time`, or `pnl` | **51** |
| Explicit `outcome='unresolved'` | 2 |
| `outcome='open'` | 49 |
| Closed with exit evidence (`win`/`loss`/`breakeven`) | 21 |
| `open_time > 1e12` (microseconds, unit mismatch) | 63 |
| Duplicate tickets inside `trades` | 0 |
| Quarantined test artefacts | 26 (separate table) |
| `signal_outcomes` rows | 70 (70 distinct tickets) |
| Journal/eval ticket overlap | 7 of 9 journal tickets |

## Verdict

**51 rows lacking exit evidence are `UNRESOLVED`, not flat, not open P&L,
and not zero.** The two rows explicitly labelled `unresolved` are a subset of
those 51; the remaining 49 carry `outcome='open'` while lacking any exit data.
Any performance calculation must use the 21 rows that have exit evidence, and
must disclose that denominator. Using 72 as the trade count is fabrication.

The 63 ticketless/`unknown` rows cannot be attributed to a strategy or broker
order. They must not be combined into strategy performance. Keeping them
visible is correct; silently deleting them would hide the identity defect.

## `source='live'` is not evidence

All 72 rows say `source='live'`. No account identity, broker statement, or
ticket exists for 63 of them, and `TRUTH.md` records the live account as
unresolved. Treat `source` as a caller-supplied label, not proof of venue.
Paper, demo, shadow, and live separation is therefore **not demonstrated** by
this database.

## Eval database mismatch

`data/strategy_eval.db` contains 70 `signal_outcomes` (50 loss, 14 win,
6 breakeven) and zero `strategy_stats`. It overlaps the journal on only 7
tickets and includes `exchange_mt5_broker` as a strategy name and 14 `unknown`.
These two stores do not reconstruct one another. Neither is a broker statement.

## Guards exercised

```
python -m pytest tests/test_journal_single_source.py \
  tests/test_journal_unresolved.py tests/test_journal_row_identity.py \
  tests/test_journal_stats_denominator.py \
  tests/test_journal_evidence_predicates.py \
  tests/test_no_fabricated_oos_evidence.py \
  tests/test_strategy_attribution_evidence.py -q
87 passed, 1 warning in 24.44s
```

`python scripts/permission_evidence_gate.py` → `No strategies in ledger.`
exit 0.

## Required corrections (not applied)

1. Normalize `open_time`/`close_time` to one unit (seconds or ISO-8601) with a
   migration that records the old encoding.
2. Backfill tickets from broker history where possible; otherwise mark the 63
   rows permanently unattributed.
3. Recompute any published win rate, PF, or expectancy using only the 21
   evidenced closed rows and label it as such.
4. Decide whether `signal_outcomes` or `trades` is the single evaluation
   source; today neither is a superset of the other.

## Gate evidence
- Gate: Q3
- Generated: 2026-11-25
- Commands: journal/eval SQL counts; Q3 pytest suite (87 tests); `permission_evidence_gate.py`
- Result: PASS
