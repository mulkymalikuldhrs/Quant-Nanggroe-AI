# Q2 Instrument-Aware Position Sizing — 2026-11-26

Generated: 2026-11-26

## Objective

Replace generic price/quantity heuristics with broker-native MT5 sizing and ensure the pre-trade risk gate evaluates exposure using the actual contract size for each instrument.

## Defects addressed

- The old live-engine sizing formula divided a fraction of local portfolio balance by price, which does not produce broker lots for Forex, metals, indices, or CFDs.
- The MT5 volume normalizer rounded to the nearest step and forced undersized orders up to the broker minimum, potentially increasing risk beyond the requested budget.
- The constitutional risk path assumed a universal 100,000-unit contract size, which is wrong for many non-FX instruments.
- Market-order risk checks could use a stale strategy-supplied price rather than the executable broker ask/bid.

## Implementation

- MT5Broker.calculate_position_size uses MT5 order_calc_profit for the loss of one lot from the actual entry to the stop. This delegates contract size, tick value, and account-currency conversion to the broker.
- Position volume is computed from actual account equity and the constitutional per-trade risk cap.
- Volume is rounded DOWN to the broker volume_step. If the risk budget cannot support volume_min, the trade is rejected; the system never rounds upward to the minimum.
- Required margin is checked against live free margin. Volume is reduced by valid broker steps when necessary; insufficient margin blocks the trade.
- MT5Broker exposes live executable ask/bid and actual trade_contract_size. MT5ExecutionBroker exposes these to ExecutionManager.
- ExecutionManager refreshes market-order price from the broker before risk evaluation and passes the actual symbol contract size into RiskManager.
- RiskManager and RiskCheckGate now accept and propagate contract_size into TradeRequest.notional_value.
- LiveEngine no longer uses its generic local balance/price position-size formulas for live opens. It sizes from broker equity, current quote, and protective stop.
- Colony ExecutionWorker can derive quantity when omitted, but only when a protective stop is supplied; it uses the live broker quote and broker-native sizing. An explicit non-positive quantity is rejected rather than silently auto-sized.

## Verification

- Ruff on changed implementation and test files: PASS.
- Focused regression suite covering MT5 sizing, fill-backed ledger, colony worker, bridge, kill-switch routing, order routing, and money-path gates: 61 passed, 1 warning.
- New tests cover volume-step floor rounding, rejection below broker minimum, actual contract size, executable bid/ask, one-lot account-currency stop loss, margin-based volume reduction, invalid stop direction, and symbol-specific contract-size risk calculations.
- Full repository suite result before this sizing amendment: 2,840 passed, 9 skipped, 0 failed. A new full-suite run after this amendment is still required.

## Safety statement

No live broker order was sent and no live account was accessed during implementation or tests. Live environment flags were removed from the test process. The permission ledger still admits zero strategies and capital remains NO-GO.

## Remaining blockers

1. Run the full repository pytest suite after this amendment.
2. Verify this sizing path against an isolated MT5 demo account with known contract specifications and account currency; do not use a funded account for first validation.
3. Implement equivalent contract-size metadata for any non-MT5 production broker before enabling it. ExecutionManager retains a compatibility fallback for legacy/fake brokers; real production adapters must expose get_contract_size.
4. Reconcile actual broker balance/equity/open positions on startup before the LiveEngine local ledger is trusted.
5. Validate partial-fill, rejected-fill, restart, and journal-reconciliation behavior against deterministic broker fixtures and then a controlled demo environment.


## Gate evidence

- Gate: Q2
- Task: Q2.8
- Generated: 2026-11-26
- Command: focused pytest suite covering MT5 sizing, live-engine ledger, colony worker, production bridge, kill-switch routing, order routing, and money-path gates.
- Result: 61 passed, 1 warning; Ruff PASS.
- Safety: live flags unset in the test process; no broker order or account access.

## Gate evidence

- Gate: Q2
- Result: PASS
- Re-verified: 2026-11-27
- Command: `PYTHONPATH= .venv/Scripts/python.exe -m pytest tests/test_mt5_risk_sizing.py tests/test_kill_switch_api_fail_closed.py tests/test_live_engine_broker_ledger.py -q` → 28 passed; `ruff check tests/test_mt5_risk_sizing.py quant_nanggroe/engine/execution` → exit 0.
- Original run: 61 passed, 1 warning (2026-11-26, command above).
- Safety: live flags unset; no broker order or account access.
- Note: Q2.8 was previously invisible to this gate because `W2A`'s task list had gone stale; `plan/qna_plan.json` now lists full wave membership.
