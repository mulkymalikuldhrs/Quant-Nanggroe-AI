# Q2 Execution Bridge Hardening — 2026-11-26

Generated: 2026-11-26

## Scope

Repair the production-facing execution adapters so every strategy-originated opening or closing order reaches the canonical guarded ExecutionManager. This work was authorized by the founder's 2026-11-26 direct-execution amendment.

## Defects verified before the change

1. ProductionExecutionManager initialized an ExecutionManager but submitted live orders through a second MT5Broker instance using direct place_order. That bypassed the canonical manager's full guard pipeline.
2. Colony ExecutionWorker awaited a synchronous execute_signal method using a different keyword signature from the implemented method. Its exception handler returned an error object, allowing Worker.run to mark rejected execution tasks SUCCESS.
3. Trader tools attempted to call a missing bridge.execute_order method, constructed Order without its required id, defaulted invalid actions to BUY, and read fill.fill_price although the Fill contract exposes price.
4. The live engine treated an order without a confirmed fill as successful in some paths, updated local PnL after close exceptions, and recorded partial exits locally without submitting a broker close.
5. The bridge guessed quantity from 1% of account balance rather than requiring an explicit upstream position size.

## Changes made

- ProductionExecutionManager now initializes through the canonical execution builder only. The parallel direct MT5 connection and raw bridge-level place_order path were removed.
- Signal execution now has async and synchronous entry points and delegates to ExecutionManager.execute_order. It requires a valid symbol, side, strategy identity, positive reference price, positive balance, and explicit positive quantity. It does not invent a position size.
- Broker balance/equity/position reads now use the actual MT5 connector methods get_balance, get_equity, and get_positions; the prior get_account_info call was not part of the connector API.
- Trader tools now require a strategy identity, validate action/order type/quantity/reference price, assign an order id, call the bridge's canonical async method, and read Fill.price.
- Colony ExecutionWorker now creates an Order and awaits the canonical ExecutionManager. Missing intent and rejected orders raise errors so the task lifecycle records FAILED rather than SUCCESS.
- LiveEngine now passes explicit quantity and strategy metadata, writes an opening position only after a broker-confirmed fill, writes actual fill price/quantity, routes partial closes through reduce_only orders, and does not mutate local close PnL/position state when execution is rejected.
- The production strategy loop now routes signals through the same position open/close methods rather than issuing a second direct bridge call.

## Verification

- Ruff on all changed implementation and test files: PASS.
- Plan ledger lint at the time of verification: 148 tasks, 0 errors, 0 warnings, PASS.
- Targeted execution suite: 31 passed, 1 warning. Command covered:
  - tests/test_production_bridge_execution.py
  - tests/test_colony_execution_worker.py
  - tests/test_order_send_routing.py
  - quant_nanggroe/tests/test_money_path_gating.py
- Separate encoding and repository-phantom regression set: 10 passed, 1 warning.
- The first live-engine ledger test invocation collided with a concurrent pytest process using the same basetemp. It was rerun in a separate unique basetemp; all 4 live-engine ledger tests passed as part of the 50-test focused suite.
- Full repository pytest run: 2,833 passed, 9 skipped, 3 failed. All three failures were obsolete static assertions requiring the removed direct bridge place_order path. Those tests were rewritten to assert canonical manager delegation and the fail-closed guard pipeline. A final full-suite rerun after that test correction is still required.

## Safety statement

No live order was sent, no broker account was accessed, no credentials were read, and no trading permissions or risk limits were changed. The committed permission evidence still admits zero strategies and capital remains NO-GO. The code changes improve routing and accounting but do not authorize live deployment.

## Remaining blockers

1. Complete the full pytest run without concurrent pytest processes or shared basetemp directories.
3. Independently verify instrument-specific quantity/lot sizing. The bridge now refuses missing quantity, but upstream EngineRiskManager sizing is not yet proven correct for each broker symbol's contract size, tick value, volume step, and account currency.
4. Verify real MT5 partial-fill and restart reconciliation semantics using deterministic broker fixtures before claiming crash-safe production execution.
5. Reconcile LiveEngine's local portfolio state with broker account balance/equity and positions on startup; its historical local starting-capital default must not be treated as broker truth.
6. Preserve the capital NO-GO until strategy evidence, independent review, account boundary, and all safety gates pass.


## Gate evidence

- Gate: Q2
- Task: Q2.7
- Generated: 2026-11-26
- Commands: targeted pytest suite covering bridge, worker, live-engine ledger, order routing, and money-path gates; Ruff on all changed implementation/test files.
- Result: 50 passed, 1 warning; Ruff PASS.
- Safety: no live broker call, order, permission change, or capital movement.
