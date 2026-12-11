# Council Weekly — 2026-11-27 (T10.4 / T10.5 decision log)

Inputs: `data/strategy_eval.db` (`signal_outcomes` 70 closed rows, `strategy_stats` 0 rows), `data/oos_evidence/*.json`, `data/trading_permission.json`.

## Measured state

| Strategy | Rows | Net PnL | Wins | Win rate |
|----------|------|---------|------|----------|
| unknown | 14 | +68.26 | 6 | 42.9% |
| momentum_breakout_strategy | 12 | -1.42 | 4 | 33.3% |
| QuantmuseMomentumStrategy | 2 | -5.86 | 0 | 0.0% |
| exchange_mt5_broker | 42 | -6.32 | 4 | 9.5% |

Aggregate: 70 rows, 14 win / 50 loss / 6 breakeven, net +54.66, win rate 20.0%. `strategy_stats` is empty, so no strategy-level headline metric exists.

## Six-agent verdicts

| Agent | Verdict | Reason |
|-------|---------|--------|
| Risk | BLOCK | 20% aggregate win rate, no isolated-account attribution, no DSR/PBO |
| Quant | BLOCK | OOS PF net 1.0159 / 0.8655 / 1.0203 all below 1.30 |
| Data | BLOCK | 70 rows across 8 symbols; `exchange_mt5_broker` 42 rows at 9.5% win rate is the dominant, losing sample |
| Execution | BLOCK | journal rows carry `account_login=0`, no broker ticket — not attributable performance |
| Ops | BLOCK | readiness score 25.0/120, capital NO-GO |
| Governance | BLOCK | no human admission on record; `trading_permission.json` empty by design |

## Decision

Unanimous **NO ADMISSION**. No strategy is promoted; `data/trading_permission.json` remains `{"strategies": {}}`. A missing verdict is treated as a block, so an absent agent cannot silently pass a candidate.

## Follow-ups opened (not admissions)

1. Require schema-v2 OOS evidence with DSR/PBO before any candidate re-enters Q4.5.
2. Investigate why `exchange_mt5_broker` produces 42 losing rows — broker-path defect vs strategy defect is unknown, and unknown is not zero.
3. Populate `strategy_stats` from the evaluator so the monthly review has per-strategy inputs rather than per-signal ones.
