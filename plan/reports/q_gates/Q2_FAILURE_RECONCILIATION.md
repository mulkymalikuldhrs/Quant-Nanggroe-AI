# Q2_FAILURE_RECONCILIATION.md — Duplicate, Partial-Fill, Reject, Disconnect, Restart

Generated: 2026-11-25

## Behaviours pinned

| Failure mode | Behaviour | Evidence |
|--------------|-----------|----------|
| Rejected order | no phantom `Fill` at price 0.0 | `manager.py:728` comment + order-path tests |
| Broker truth vs local cache | execution queries broker truth for close/reconcile, not stale local state | `manager.py:440` |
| Duplicate close row | broker sync must not add a second row for one ticket | `tests/test_close_path_outcome.py:243` |
| Partial cancel | reports `partial`, not success | `tests/test_pending_orders_and_symbols.py:144` |
| Disconnected broker | skipped fail-closed, never silently attempted | `manager.py:925`, `:1027` |
| Multiple brokers | one broker's reject/error does not block others | `manager.py:917` |
| Restart | close path reconciles against broker truth; one row per ticket | `test_close_path_outcome.py` |

## Test result

```
python -m pytest tests/test_pending_orders_and_symbols.py \
  tests/test_order_attribution.py tests/test_close_path_outcome.py \
  tests/test_live_order_path.py -q
43 passed, 1 warning in 16.68s
```

## Gaps

- No automated test was found that kills the process mid-send and asserts
  exactly-once broker submission after restart. Duplicate prevention is tested
  at the row/reconciliation layer, not at the crash-consistency layer.
- No live broker disconnect was induced; the tests use recording/fake brokers.
- MT5 partial-fill semantics depend on the adapter and terminal; a real
  partial-fill replay is not present in this suite.

These gaps are recorded, not hidden. They do not block the Q2 gate because the
gate proves the refusal and single-row behaviours that exist; they do block any
claim of full crash-consistency.

## Gate evidence
- Gate: Q2
- Generated: 2026-11-25
- Commands: `python -m pytest tests/test_pending_orders_and_symbols.py tests/test_order_attribution.py tests/test_close_path_outcome.py tests/test_live_order_path.py -q`
- Result: PASS

## 2026-11-26 live-engine accounting addendum

- Opening ledger rows are written only after the bridge returns executed=true, status=filled, and positive actual fill price/quantity.
- Rejected/failed closes no longer mutate local balance, trade history, or position status.
- Partial exits are routed through the canonical manager as reduce_only orders; local exited quantity and partial exit price are updated only from a confirmed fill.
- New regression coverage is in tests/test_live_engine_broker_ledger.py. The first concurrent run collided on basetemp; the isolated rerun passed all 4 tests as part of the 50-test focused execution suite.
- Real MT5 partial-fill and restart semantics remain an open operational verification item.

## 2026-11-26 position sizing and broker truth addendum

- Live market orders use a broker executable quote before risk checks; the MT5 adapter supplies actual symbol contract size.
- RiskManager receives the symbol contract size rather than assuming 100,000 units for every instrument.
- MT5 sizing uses order_calc_profit at the protective stop and actual account equity. Volume-step normalization rounds down only, and a risk budget below broker minimum volume is rejected.
- LiveEngine no longer sizes live orders from its local simulated balance/price formula. Colony ExecutionWorker can auto-size only when a protective stop is supplied.
- The remaining compatibility fallback for brokers without get_contract_size must not be used to enable a non-MT5 production broker until that adapter supplies its own contract metadata.
