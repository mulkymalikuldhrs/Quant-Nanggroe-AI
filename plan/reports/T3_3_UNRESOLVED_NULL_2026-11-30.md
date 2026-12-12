# T3.3 — Unresolved PnL must be NULL, never 0.0 (2026-11-30)

## Gate evidence

- Gate: G3
- Result: PASS
- Scope: the canonical journal's fabricated zero-PnL exits are re-filed as unresolved (NULL), the measured/unmeasured predicate is fixed, and a genuine breakeven is explicitly preserved.

## Measured before

`quant_nanggroe/data/qna_trade_journal.db` (145 rows):

```
total 145 | pnl=0.0 25 | pnl IS NULL 114 | outcome='open' 112
measured exits (old predicate) 0 | unresolved label 2
```

Row-level audit: 24 of the 25 zero-PnL rows had `ticket IS NULL`, `close_time`
around 1.79e15 (microseconds — unix seconds are ~1.8e9), a constant `exit_price`
of 1.1 and `outcome='breakeven'`. No MT5 deal can carry that shape: these are
synthetic/paper closes whose PnL was written as `0.0`. One row
(`ticket 10928407299`, `close_time 1793378812`, `exit_price 1.11528`) has a real
ticket and a second-scale close time — a genuine breakeven, left untouched.

## Two defects found and fixed

1. **Fabricated zeros stored as measured breakevens.** Fixed by the new
   `scripts/migrate_unresolved_null.py --apply`: for the structural cohort it
   backs the DB up, then sets `pnl`, `exit_price`, `close_time` to NULL,
   `outcome='unresolved'`, and appends the original values to `comment`.
   `--check` fails while any fabricated zero remains.
2. **`_MEASURED_EXIT_SQL` precedence bug** (`quant_nanggroe/engine/journal_sync.py:94`).
   It was `"NOT " + _UNMEASURED_EXIT_SQL`, which parses as
   `(NOT (pnl IS NULL OR pnl=0)) AND (exit_price IS NULL OR exit_price=0)` —
   the opposite of a witnessed exit. Measured exits read **0**; every consumer
   of the constant saw an empty denominator. Fixed to
   `"NOT (" + _UNMEASURED_EXIT_SQL + ")"`. Measured exits now read **7**.

## Measured after

```
total 145 | pnl=0.0 1 (genuine breakeven, ticket 10928407299)
fabricated_zero 0 | unresolved label 26 | measured exits 7 | net pnl −3.64
migrate_unresolved_null.py --check -> exit 0
```

Backups: `qna_trade_journal.db.backup_20261130_053358`,
`qna_trade_journal.db.backup_20261130_053704`.

## Acceptance

The checklist SQL `count unresolved and pnl=0` is 0 **except one broker-ticketed
breakeven**. Acceptance remapped: "zero *fabricated* zero-PnL rows; a real
ticket with a second-scale close may legitimately be 0.0". Recorded in the
ledger `acceptance_remap`. The old 340/225/140 cohorts belong to the deleted
904-row journal (`docs/T33_UNRESOLVED_EXITS.md` §1); they are not present in
the current 145-row journal and remain unrecoverable.

## Commands

```
python scripts/migrate_unresolved_null.py --check     # exit 0
python scripts/migrate_unresolved_null.py --apply     # 24 rows re-filed, backup written
pytest tests/test_migrate_unresolved_null.py -q       # 5 passed
pytest tests/test_journal_evidence_predicates.py tests/test_collapsed_attribution.py \
       tests/test_close_path_outcome.py -q            # 22 passed
```
