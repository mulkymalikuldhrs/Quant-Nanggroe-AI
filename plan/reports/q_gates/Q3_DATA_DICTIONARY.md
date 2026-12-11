# Q3_DATA_DICTIONARY.md — Target Data Dictionary

Generated: 2026-11-25

## Journal: `quant_nanggroe/data/qna_trade_journal.db`

### `trades` — 72 rows

| Column | Type | Meaning / convention |
|--------|------|----------------------|
| `id` | INTEGER | surrogate key; 1..98 with 72 rows (deletions exist) |
| `ticket` | TEXT/INTEGER | broker ticket. **63 rows empty** — identity unresolved |
| `strategy` | TEXT | strategy id. `unknown` on 63 rows; 8 `momentum_breakout_strategy`; 1 `QuantmuseMomentumStrategy` |
| `symbol` | TEXT | all 72 rows are `EURUSD` |
| `side` | TEXT | `buy`/`sell` |
| `entry`, `exit_price` | REAL | prices; `exit_price` absent on 51 rows |
| `sl`, `tp` | REAL | protective levels |
| `confidence` | REAL | model confidence, not calibrated probability |
| `open_time`, `close_time` | INTEGER | **mixed epoch units**: 63 `open_time` values are >1e12 (microseconds); 14 `close_time` values are >1e12. A consumer must not assume seconds |
| `pnl` | REAL | broker money result; absent on 51 rows |
| `outcome` | TEXT | `open` 49, `breakeven` 15, `loss` 4, `win` 2, `unresolved` 2 |
| `comment` | TEXT | free text; includes test markers on quarantined rows |
| `hypothesis`, `setup_ctx`, `close_reason`, `hit_type`, `market_ctx`, `tf_category` | TEXT | research context; nullability not enforced |
| `magic` | INTEGER | EA magic number |
| `source` | TEXT | all 72 rows say `live` — see Q3_RECONCILIATION for why that is not proof |
| `quantity` | REAL | broker volume |

### `trades_quarantined` — 26 rows

Same columns plus `quarantine_reason`, `quarantined_at`. Reasons: 18
`E2E-VERIFY-0.01`, 3 `e2e_test`, 3 `test`, 2 `diag_direct`. These are kept,
not deleted; they must never enter performance statistics.

### `signal_context` — 0 rows

Schema exists (`symbol`, `strategy`, `entry_price`, `sl`, `tp`, `confidence`,
`atr`, `lot_size`, `timestamp`, `ticket`, `filled`, `pnl`, `outcome`,
`hit_type`, `magic`). No data. Zero is measured absence, not null.

### `_sync_meta` — 1 row

Key/value sync watermark. It is not a schema version.

## Evaluation: `data/strategy_eval.db`

| Table | Rows | Notes |
|-------|------|-------|
| `signal_outcomes` | 70 | `strategy`, `symbol`, `ticket`, `entry_price`, `exit_price`, `pnl`, `outcome`, `opened_at`, `closed_at`, `auto_disabled` |
| `strategy_stats` | 0 | empty; no strategy has been promoted into it |
| `sqlite_sequence` | 1 | SQLite bookkeeping |

## Agentic: `data/agentic.db` — 12 tables

`agents` 9, `knowledge_entries` 5, `workflows` / `workflow_executions` /
`workflow_steps` / `api_logs` / `deployments` / `memories` /
`system_metrics` / `tasks` / `trading_signals` / `user_sessions` present.
Only `agents` and `knowledge_entries` are populated; the rest are schema-only.
Agent memory is not trading evidence.

## Key defects

1. **63/72 journal rows have no ticket and `strategy='unknown'`.** They cannot
   be attributed, deduplicated, or reconciled to a broker.
2. **Mixed timestamp units** in `open_time`/`close_time` make ordering and
   duration calculations unsafe without normalization.
3. **`source='live'` is unverified.** No account identity evidence accompanies
   the rows, and `TRUTH.md` records the live account as unresolved.
4. **51/72 rows have no exit price, close time, or PnL**, but only 2 rows are
   labelled `unresolved`; 49 are `open`. Open is not closed, and absent is not
   zero.
5. `signal_context` and `strategy_stats` are empty; any claim of a populated
   signal-to-outcome pipeline is unsupported.

## Gate evidence
- Gate: Q3
- Generated: 2026-11-25
- Commands: `sqlite3`/Python `PRAGMA table_info` and `COUNT(*)` queries against the three databases
- Result: PASS
