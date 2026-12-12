# Audit 01 - strategies

**Reviewer:** coordinator static review (read-only). The Hermes model reviewer was unavailable: the shared gateway is locked by another session and every one-shot call hung with zero bytes. This report does not claim a line-by-line human read; it states exact mechanical coverage plus targeted contract anchors.

## Coverage

- Files: **200** (872,729 bytes, 199 Python)
- Parse failures: **0**
- Empty files: **0**
- `pass`/`...` stubs: **23**; NotImplemented: **1**; mock references: **6**; TODO/FIXME: **0**; placeholders: **2**; secret-pattern hits: **0**
- Byte-identical groups inside this slice: **0**

## Findings

### Contract / hygiene anchors (first 18)

| Path | Line | Kind | Text |
|---|---:|---|---|
| `quant_nanggroe/engine/strategies/market_profile.py` | 135 | unknown_signal_kwarg | `action = SignalAction.BUY` |
| `quant_nanggroe/engine/strategies/market_profile.py` | 139 | unknown_signal_kwarg | `action = SignalAction.SELL` |
| `quant_nanggroe/engine/strategies/market_profile.py` | 143 | unknown_signal_kwarg | `action = SignalAction.HOLD` |
| `quant_nanggroe/engine/strategies/market_profile.py` | 152 | unknown_signal_kwarg | `action = SignalAction.HOLD` |
| `quant_nanggroe/engine/strategies/market_profile.py` | 164 | unknown_signal_kwarg | `metadata={` |
| `quant_nanggroe/engine/strategies/ml/strategies.py` | 74 | unknown_signal_kwarg | `action=direction,` |
| `quant_nanggroe/engine/strategies/ml/strategies.py` | 77 | unknown_signal_kwarg | `metadata={"prediction": latest},` |
| `quant_nanggroe/engine/strategies/ml/strategy_runner.py` | 36 | unknown_signal_kwarg | `self.metadata = self.metadata or {}` |
| `quant_nanggroe/engine/strategies/qlib_strategy_adapter.py` | 50 | unknown_signal_kwarg | `action = str(getattr(decision, "action", getattr(decision, "direction", "hold"))).lower()` |
| `quant_nanggroe/engine/strategies/quantdinger_adapter.py` | 198 | unknown_signal_kwarg | `action = self._extract_action(decision)` |
| `quant_nanggroe/engine/strategies/quantdinger_adapter.py` | 215 | unknown_signal_kwarg | `reasoning = str(reasoning).strip() or f"QuantDinger action={action}"` |
| `quant_nanggroe/engine/strategies/quantmuse/base.py` | 49 | not_implemented | `raise NotImplementedError` |
| `quant_nanggroe/engine/strategies/quantmuse/builtin.py` | 92 | unknown_signal_kwarg | `metadata={` |
| `quant_nanggroe/engine/strategies/quantmuse/builtin.py` | 155 | unknown_signal_kwarg | `metadata={` |
| `quant_nanggroe/engine/strategies/quantmuse/builtin.py` | 214 | unknown_signal_kwarg | `metadata={` |
| `quant_nanggroe/engine/strategies/quantmuse/builtin.py` | 290 | unknown_signal_kwarg | `metadata={` |
| `quant_nanggroe/engine/strategies/quantmuse/builtin.py` | 365 | unknown_signal_kwarg | `metadata={` |
| `quant_nanggroe/engine/strategies/quantmuse/builtin.py` | 437 | unknown_signal_kwarg | `metadata={` |

## Verdict

**PASS_WITH_FINDINGS**

A PASS here means the mechanical slice is clean, not that the subsystem is production-ready. Admission and capital remain governed by `CANONICAL.md`.
