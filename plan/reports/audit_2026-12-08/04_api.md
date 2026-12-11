# Audit 04 - api

**Reviewer:** coordinator static review (read-only). The Hermes model reviewer was unavailable: the shared gateway is locked by another session and every one-shot call hung with zero bytes. This report does not claim a line-by-line human read; it states exact mechanical coverage plus targeted contract anchors.

## Coverage

- Files: **52** (598,534 bytes, 52 Python)
- Parse failures: **0**
- Empty files: **0**
- `pass`/`...` stubs: **41**; NotImplemented: **0**; mock references: **2**; TODO/FIXME: **0**; placeholders: **0**; secret-pattern hits: **0**
- Byte-identical groups inside this slice: **0**

## Findings

### Contract / hygiene anchors (first 18)

| Path | Line | Kind | Text |
|---|---:|---|---|
| `quant_nanggroe/api/routes/accounts.py` | 270 | mock | `@router.patch("/connections/{conn_id}")` |
| `quant_nanggroe/api/routes/brokers.py` | 287 | unknown_signal_kwarg | `metadata={` |
| `quant_nanggroe/api/routes/causal_engine.py` | 404 | unknown_signal_kwarg | `action = "hold"` |
| `quant_nanggroe/api/routes/causal_engine.py` | 408 | unknown_signal_kwarg | `action = "exit"` |
| `quant_nanggroe/api/routes/causal_engine.py` | 411 | unknown_signal_kwarg | `action = "reduce"` |
| `quant_nanggroe/api/routes/causal_engine.py` | 414 | unknown_signal_kwarg | `action=action,` |
| `quant_nanggroe/api/routes/config.py` | 200 | mock | `@router.patch("")` |
| `quant_nanggroe/api/routes/journal.py` | 66 | unknown_signal_kwarg | `action=str(row.get("side") or "unknown").upper(),` |
| `quant_nanggroe/api/routes/journal.py` | 117 | unknown_signal_kwarg | `action=entry.get("action", "UNKNOWN"),` |
| `quant_nanggroe/api/routes/journal.py` | 140 | unknown_signal_kwarg | `action=fill.side.value,` |
| `quant_nanggroe/api/routes/market.py` | 263 | unknown_signal_kwarg | `action = signal.action.value if hasattr(signal, "action") else "hold"` |
| `quant_nanggroe/api/routes/memory.py` | 198 | unknown_signal_kwarg | `metadata = {k: v for k, v in data.items() if k not in ("content", "data", "id")}` |
| `quant_nanggroe/api/routes/memory.py` | 209 | unknown_signal_kwarg | `metadata=metadata,` |
| `quant_nanggroe/api/routes/rl.py` | 55 | unknown_signal_kwarg | `action = agent.act(state)` |
| `quant_nanggroe/api/routes/rl.py` | 57 | unknown_signal_kwarg | `reward = float(rng.random() - 0.5) - (0.1 if action == 0 else 0.0)` |
| `quant_nanggroe/api/routes/rl.py` | 61 | unknown_signal_kwarg | `action=action,` |
| `quant_nanggroe/api/routes/rl.py` | 105 | unknown_signal_kwarg | `action = agent.act(state)` |
| `quant_nanggroe/api/routes/signal_generator.py` | 42 | unknown_signal_kwarg | `action = str(getattr(raw, "value", raw) or "HOLD").strip().upper()` |

## Verdict

**PASS_WITH_FINDINGS**

A PASS here means the mechanical slice is clean, not that the subsystem is production-ready. Admission and capital remain governed by `CANONICAL.md`.
