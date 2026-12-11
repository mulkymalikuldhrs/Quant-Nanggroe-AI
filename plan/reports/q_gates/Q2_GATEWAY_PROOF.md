# Q2_GATEWAY_PROOF.md — Gateway, Permission, and Pre-Send Risk Proof

Generated: 2026-11-25

## Sanctioned gateway

`quant_nanggroe/engine/execution/order_gateway.py::send_order_request` is the
single raw-send gate. Before calling `broker.order_send(request)` it performs,
in order:

1. request type check (`REQUEST_NOT_A_DICT` refusal);
2. broker capability check (`BROKER_CANNOT_SEND`);
3. kill-switch resolution and check (`KILL_SWITCH_UNREADABLE`,
   `KILL_SWITCH_ACTIVE`, or `KILL_SWITCH_FORBIDS_HOLDING` at level 3);
4. trading-permission check (`TRADING_PERMISSION_DENIED` / `PERMISSION_UNREADABLE`);
5. size/risk check via `RiskManager.check_trade` for opening orders
   (`SIZE_UNVERIFIABLE`, `RISK_UNREADABLE`, `RISK_VETOED`).

`risk_reducing=True` is the only exemption: an exit may skip the edge and size
gates, but at level 3 the kill switch still refuses to hold. This is deliberate:
trap an exit and a bounded loss becomes unbounded.

## Evidence

| Claim | Evidence |
|-------|----------|
| Kill switch is checked before permission | code order in `send_order_request`; behavioural test `test_opening_send_is_refused_before_size_or_permission` |
| A level-1 halt refuses an opening order | same test; state file written for the current UTC day |
| A level-3 halt refuses holding | `test_routed_cancel_refuses_at_level_three` |
| A level-1 halt does **not** trap a risk-reducing cancel | `test_routed_cancel_still_sends_when_only_trading_is_halted` |
| Empty permission ledger denies unattributed opens | `tests/test_live_order_path.py` + `quant_nanggroe/tests/test_money_path_gating.py` |
| Closing orders are not blocked by the edge gate | `test_a_closing_order_is_never_blocked_by_the_edge_gate` |
| Unimplemented/ungated brokers cannot place orders | `tests/test_broker_permission_coverage.py` |

## Test result

The Q2 gate suite collects **170 tests**. Final run after fixing one stale-clock
test fixture:

```
170 passed, 1 warning in 82.44s
```

The one corrected test (`tests/test_order_send_routing.py`) had hard-coded
`activated_at` to 2026-11-24. A level-1 halt is day-scoped by design and
auto-expires on the next UTC day, so the fixture was asserting yesterday's halt.
The fixture now uses `datetime.now(timezone.utc)`. Production policy was not
changed.

## Live / capital statement

No order was sent. No broker was contacted. `data/trading_permission.json`
still admits zero strategies. Capital remains NO-GO.

## Gate evidence
- Gate: Q2
- Generated: 2026-11-25
- Commands: `python scripts/order_send_gate.py`; Q2 pytest suite (170 tests)
- Result: PASS

## Production bridge delegation — 2026-11-26

ProductionExecutionManager now delegates signal and explicit-order submission to ExecutionManager.execute_order; the parallel direct MT5 submission path was removed. ExecutionWorker and Trader Agent tools use the same manager. Signal execution refuses missing strategy identity or quantity instead of inventing a notional-based size. The bridge's account reads use the connector's actual balance/equity/positions methods.

Regression evidence: tests/test_production_bridge_execution.py, tests/test_colony_execution_worker.py, tests/test_order_send_routing.py, and quant_nanggroe/tests/test_money_path_gating.py (31 passed). Detailed implementation record: Q2_EXECUTION_BRIDGE_HARDENING_2026-11-26.md.

No order was sent. No broker was contacted. data/trading_permission.json still admits zero strategies. Capital remains NO-GO. Full repository pytest and the additional live-engine ledger tests are pending final isolated verification.

## Instrument-aware risk sizing — 2026-11-26

The canonical MT5 path now uses the broker's live executable quote and symbol contract size before RiskManager evaluation. Position sizing uses account-currency stop-loss PnL for one lot, actual account equity, free-margin checks, and downward-only volume-step normalization. Below-minimum sizes are vetoed instead of being rounded up. The live engine and colony worker no longer rely on generic price/balance quantity formulas.

Evidence: Q2_INSTRUMENT_AWARE_SIZING_2026-11-26.md and tests/test_mt5_risk_sizing.py (61 focused execution/sizing tests passed across the full selected suite).

No live broker order or account access occurred. Capital remains NO-GO; admitted strategies remain zero.
