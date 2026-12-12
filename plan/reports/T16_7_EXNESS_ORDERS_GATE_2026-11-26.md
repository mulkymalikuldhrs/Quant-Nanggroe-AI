# T16.7 — Exness order endpoint behind the trading-permission gate

- **Task**: `plan/qna_plan.json` T16.7 (W16)
- **Branch**: `reconstruct_rust`, HEAD `9ecd84bd`
- **Date (UTC)**: 2026-11-26T09:36Z
- **Files**: `quant_nanggroe/exchange/exness_broker.py` (`place_order`),
  `tests/test_exness_orders_negative.py` (new)
- **Gate module**: `quant_nanggroe/engine/risk/trading_permission.py` (unchanged)

## Behaviour

`place_order()` runs `enforce_trading_permission(strategy_name)` as its first
statement — before parameter validation, before the connection check, and
before any signature or network traffic. Consequently:

- Missing/invalid evidence, an unadmitted strategy, an out-of-session window,
  or any other denial raises `TradingPermissionDenied` locally. With capital
  NO-GO, no Exness order request is signed or sent.
- There is no reduce-only bypass on this method: it opens risk. Closing paths
  are not exposed through `place_order` yet; when they are, they must call the
  same gate with `risk_reducing=True`.
- Only after permission: limit/stop price requirements are enforced, the broker
  must be CONNECTED, and the signed `POST /api/v1/orders` is mapped to an
  `Order`.
- A response without a broker id raises `OrderError` — an unacknowledged
  submission is never treated as a fill.

## Verification

```text
.venv\Scripts\python.exe -m pytest tests/test_exness_orders_negative.py -q
4 passed
```

1. `test_reject_when_not_authorized` (**negative control**): patch
   `trading_permission._default_path` to a missing file → `EVIDENCE_FILE_MISSING`,
   transport call list unchanged.
2. Denial also wins over `is_connected() == False`, proving the gate precedes
   every other branch.
3. Positive control: with the gate stubbed open, exactly one signed
   `POST /api/v1/orders` reaches the transport and maps to `Order(id="4242")`.
4. Response without an id → `OrderError` mentioning the missing broker id.

## Capital-safety note

Capital remains **NO-GO**. This task only pins that the adapter cannot bypass
the existing evidence gate; it does not authorize live orders. No live
credentials or funded accounts were used.
