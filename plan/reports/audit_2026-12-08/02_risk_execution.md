# Audit 02 - risk_execution

**Reviewer:** coordinator static review (read-only). The Hermes model reviewer was unavailable: the shared gateway is locked by another session and every one-shot call hung with zero bytes. This report does not claim a line-by-line human read; it states exact mechanical coverage plus targeted contract anchors.

## Coverage

- Files: **98** (1,151,047 bytes, 97 Python)
- Parse failures: **0**
- Empty files: **1**
- `pass`/`...` stubs: **34**; NotImplemented: **2**; mock references: **12**; TODO/FIXME: **0**; placeholders: **3**; secret-pattern hits: **0**
- Byte-identical groups inside this slice: **0**

## Findings

### Contract / hygiene anchors (first 18)

| Path | Line | Kind | Text |
|---|---:|---|---|
| `quant_nanggroe/engine/execution/brokers/mt5_adapter.py` | 226 | unknown_signal_kwarg | `metadata=dict(order.metadata or {}),` |
| `quant_nanggroe/engine/execution/brokers/vibe_broker.py` | 153 | not_implemented | `AccountInfo, or NotImplementedError for mutating operations.` |
| `quant_nanggroe/engine/execution/brokers/vibe_broker.py` | 232 | not_implemented | `raise NotImplementedError("wrapped connector has no submit_order")` |
| `quant_nanggroe/engine/execution/confirmation.py` | 65 | unknown_signal_kwarg | `self.metadata = {}` |
| `quant_nanggroe/engine/execution/confirmation.py` | 242 | unknown_signal_kwarg | `metadata=metadata or {}` |
| `quant_nanggroe/engine/execution/confirmation.py` | 289 | unknown_signal_kwarg | `metadata=metadata or {}` |
| `quant_nanggroe/engine/execution/manager.py` | 187 | unknown_signal_kwarg | `metadata = order.metadata if isinstance(order.metadata, dict) else {}` |
| `quant_nanggroe/engine/execution/order.py` | 92 | unknown_signal_kwarg | `metadata=d.get("metadata", {}),` |
| `quant_nanggroe/engine/execution/order.py` | 182 | unknown_signal_kwarg | `metadata=order.metadata,` |
| `quant_nanggroe/engine/execution/order_gateway.py` | 481 | unknown_signal_kwarg | `"order gateway: sending action=%s symbol=%s volume=%s strategy=%s "` |
| `quant_nanggroe/engine/execution/universe.py` | 254 | unknown_signal_kwarg | `metadata={` |
| `quant_nanggroe/engine/risk/checks.py` | 319 | unknown_signal_kwarg | `request=TradeRequest(symbol="AAPL", action=TradeAction.BUY,` |
| `quant_nanggroe/engine/risk/checks.py` | 788 | unknown_signal_kwarg | `action=TradeAction.BUY if direction.upper() in ("BUY", "LONG") else TradeAction.SELL,` |
| `quant_nanggroe/engine/risk/exit_manager.py` | 174 | unknown_signal_kwarg | `action=ExitAction.CLOSE_ALL,` |
| `quant_nanggroe/engine/risk/exit_manager.py` | 191 | unknown_signal_kwarg | `action=ExitAction.CLOSE_ALL,` |
| `quant_nanggroe/engine/risk/exit_manager.py` | 208 | unknown_signal_kwarg | `action=ExitAction.NONE,` |
| `quant_nanggroe/engine/risk/exit_manager.py` | 223 | unknown_signal_kwarg | `action=ExitAction.CLOSE_PARTIAL,` |
| `quant_nanggroe/engine/risk/exit_manager.py` | 238 | unknown_signal_kwarg | `action=ExitAction.NONE,` |

## Verdict

**PASS_WITH_FINDINGS**

A PASS here means the mechanical slice is clean, not that the subsystem is production-ready. Admission and capital remain governed by `CANONICAL.md`.
