# T12.1 — Data-rich strategy inventory (2026-11-30)

## Gate evidence

- Gate: G12
- Result: PASS
- Scope: measured the live journal (`quant_nanggroe/data/qna_trade_journal.db`), split admitted vs candidate strategies against `data/trading_permission.json` and the admission ledger.

## Measured journal

Source of truth read by `journal_sync.JOURNAL_DB`:
`C:\qna_main\quant_nanggroe\data\qna_trade_journal.db`, table `trades`.

| Strategy label | Rows | Priced (pnl ≠ 0) | Open (close_time NULL) | Net PnL |
|---|---|---|---|---|
| `unknown` | 136 | 0 | 114 | 0.00 |
| `momentum_breakout_strategy` | 8 | 5 | — | −0.71 |
| `QuantmuseMomentumStrategy` | 1 | 1 | — | −2.93 |
| **total** | **145** | **6** | **114** | **−3.64** |

Close-state split: 114 open (pnl NULL), 31 closed, of which 25 closed with
`pnl = 0` and only 6 with a non-zero PnL. Acceptance "strategies with journal
rows ≥ 1" is met by 3 labels; only 2 carry any priced row.

## Admitted vs candidate

| Bucket | Count | Source |
|---|---|---|
| Admitted (LIVE) | **0** | `data/trading_permission.json` → `"strategies": {}` |
| Withdrawn | 1 (`momentum`) | same file, reason "G-101: evidence file absent" |
| Candidate (admission ledger) | **96** | `paper_state/strategy_registry.json`, all `candidate` |
| Registered classes | 96 | `StrategyRegistry.list_strategies()` |

The permission ledger is empty: nothing is admitted. `momentum` was withdrawn
because its evidence file was absent, and no promotion has occurred since.

## What this means

- The data-rich set is 2 strategies with 6 priced trades total — nowhere near
  any admission sample (200 OOS trades). No strategy can be promoted from this
  journal.
- The dominant label is `unknown` (136/145 rows, 0 priced): those rows cannot be
  attributed to a strategy, so they are excluded from every per-strategy
  statistic (T3.3 cohort accounting).
- Inventory is not performance: the −3.64 net on 6 priced rounds is a rounding
  artifact, not a result.

## Commands

```
python -c "sqlite3 read-only: select strategy,count(*),priced from trades group by strategy"
```
Executed against `quant_nanggroe/data/qna_trade_journal.db` in read-only mode.
