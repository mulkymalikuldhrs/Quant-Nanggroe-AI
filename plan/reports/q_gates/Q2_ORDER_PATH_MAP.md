# Q2_ORDER_PATH_MAP.md — Broker Send/Modify/Cancel/Close Inventory

Generated: 2026-11-25 (read-only Q2 audit)

## Order path inventory

### Sanctioned gateway
- **ExecutionManager** (`quant_nanggroe/engine/execution/manager.py`, class at :191)
- Route method: `execute_order` (async, :325); `cancel_order` (:1162)
- Callers: `api/routes/trading.py:293`, `api/routes/brokers.py:197`, `agents/execution/tools.py`, `agents/tools/execution.py`, `trading.py`, `autonomous.py:2965`, `engine_production_bridge.py::ProductionExecutionManager.execute_signal_async/execute_order`, `agents/trader/tools.py`, `engine/colony/worker.py`

### Raw mt5.order_send (confined by order_send_gate.py)
| File | Lines | Role |
|------|-------|------|
| `quant_nanggroe/connectors/mt5_broker.py` | :500 | connector |
| `quant_nanggroe/exchange/mt5_broker.py` | :646, :711, :842, :912 | exchange adapter |
| `scripts/broker_diagnostic.py` | :143, :166, :187, :192 | **diagnostic only** (not production path) |

## Commands run / exit codes
| Command | Result |
|---------|--------|
| `grep -rn "order_send\|place_order\|close_position\|modify_position\|cancel_order\|send_order\|execute_order" quant_nanggroe/ scripts/ qna.py qna_tray.py` | hits classified above |
| `python scripts/order_send_gate.py` | PASS (allowlist: 3 files) |
| `rg -n "async def execute_order\|def cancel_order" quant_nanggroe/engine/execution/manager.py` | `execute_order` :325, `execute_order_copytrade` :904, `cancel_order` :1162 |
| `rg -n "order_send\(" quant_nanggroe scripts qna.py` | adapters + diagnostic only; no engine caller |
| `python -m pytest <Q2 suite> --collect-only -q` | 170 tests collected |

## Path proof

- The sanctioned sender is `send_order_request` in
  `quant_nanggroe/engine/execution/order_gateway.py`; it checks the kill switch,
  trading permission, then size/risk before calling `broker.order_send`.
- Raw `order_send` calls are exactly the three allowlisted files:
  `connectors/mt5_broker.py` (1), `exchange/mt5_broker.py` (4),
  `scripts/broker_diagnostic.py` (4). `order_send_gate.py` fails if that set
  changes.
- `Alpaca` uses `submit_order`, not `order_send`; it is covered by a separate
  file-level gate test rather than the AST allowlist.

## Gate evidence
- Gate: Q2
- Generated: 2026-11-25
- Commands: `python scripts/order_send_gate.py`; `rg -n "order_send\(" quant_nanggroe scripts qna.py`
- Result: PASS

## 2026-11-26 execution bridge addendum

- engine_production_bridge.py no longer submits directly to MT5; its signal and explicit-order methods delegate to ExecutionManager.execute_order.
- agents/trader/tools.py and engine/colony/worker.py now construct explicit Orders and use the same guarded manager.
- live_engine.py records local open/close state only after a broker-confirmed fill and marks exits reduce_only.
- Regression evidence: tests/test_production_bridge_execution.py, tests/test_colony_execution_worker.py, and tests/test_live_engine_broker_ledger.py.
- Full test status is pending final isolated run; see Q2_EXECUTION_BRIDGE_HARDENING_2026-11-26.md.

## 2026-11-26 instrument-aware sizing addendum

- MT5 market-order risk checks now refresh the executable ask/bid before evaluation.
- The MT5 adapter exposes per-symbol contract size; ExecutionManager forwards it to RiskManager and the constitutional risk gate.
- MT5Broker calculates lots from actual account equity and order_calc_profit for one lot at the stop, then floors to volume_step.
- Orders whose risk budget cannot afford volume_min are rejected; volume is never rounded upward to the minimum.
- LiveEngine and Colony ExecutionWorker use broker-native sizing rather than generic price/balance heuristics.
- Evidence: Q2_INSTRUMENT_AWARE_SIZING_2026-11-26.md; focused sizing/execution suite 61 passed.
