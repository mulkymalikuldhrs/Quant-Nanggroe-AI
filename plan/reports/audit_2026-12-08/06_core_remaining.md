# Audit 06 - core_remaining

**Reviewer:** coordinator static review (read-only). The Hermes model reviewer was unavailable: the shared gateway is locked by another session and every one-shot call hung with zero bytes. This report does not claim a line-by-line human read; it states exact mechanical coverage plus targeted contract anchors.

## Coverage

- Files: **667** (6,249,865 bytes, 651 Python)
- Parse failures: **0**
- Empty files: **1**
- `pass`/`...` stubs: **279**; NotImplemented: **29**; mock references: **61**; TODO/FIXME: **4**; placeholders: **34**; secret-pattern hits: **1**
- Byte-identical groups inside this slice: **1**

## Findings

### Secret-pattern hits (values never printed)

- `quant_nanggroe/engine/macro/macro_surprise_index.py` — 1 hit(s); classify fixture vs live before acting.

### Byte-identical groups

- `c0e67c0d9510453c`: `quant_nanggroe/channels/__init__.py`, `quant_nanggroe/database/alembic/versions/__init__.py`, `quant_nanggroe/engine/api/ws/__init__.py`, `quant_nanggroe/engine/online/__init__.py`, `quant_nanggroe/engine/smc/__init__.py`, `quant_nanggroe/engine/tests/__init__.py`

### Contract / hygiene anchors (first 18)

| Path | Line | Kind | Text |
|---|---:|---|---|
| `quant_nanggroe/agents/aihf_bridge.py` | 56 | unknown_signal_kwarg | `return [AIHFSignal(action=AIHFAction(a.get("action","hold")), confidence=float(a.get("confidence",0.5)), agent_name=a.get("name","unknown"), reasoning=a.get("re` |
| `quant_nanggroe/agents/bridges/kelly_bridge.py` | 346 | unknown_signal_kwarg | `action = signal.get("action", "HOLD")` |
| `quant_nanggroe/agents/bridges/kelly_bridge.py` | 377 | unknown_signal_kwarg | `action = decision.get("action", "HOLD")` |
| `quant_nanggroe/agents/bridges/risk_gate_bridge.py` | 386 | unknown_signal_kwarg | `metadata = state.get("metadata", {})` |
| `quant_nanggroe/agents/browser.py` | 76 | unknown_signal_kwarg | `action = task.payload.get("action", "navigate")` |
| `quant_nanggroe/agents/browser.py` | 77 | unknown_signal_kwarg | `if action == "navigate":` |
| `quant_nanggroe/agents/browser.py` | 79 | unknown_signal_kwarg | `elif action == "extract":` |
| `quant_nanggroe/agents/browser.py` | 81 | unknown_signal_kwarg | `elif action == "screenshot":` |
| `quant_nanggroe/agents/browser.py` | 83 | unknown_signal_kwarg | `elif action == "interact":` |
| `quant_nanggroe/agents/browser.py` | 85 | unknown_signal_kwarg | `elif action == "fill_form":` |
| `quant_nanggroe/agents/browser.py` | 87 | unknown_signal_kwarg | `elif action == "fill_and_submit":` |
| `quant_nanggroe/agents/browser.py` | 89 | unknown_signal_kwarg | `elif action == "get_page_info":` |
| `quant_nanggroe/agents/browser.py` | 91 | unknown_signal_kwarg | `elif action == "back":` |
| `quant_nanggroe/agents/browser.py` | 233 | not_implemented | `raise NotImplementedError(` |
| `quant_nanggroe/agents/coder.py` | 82 | unknown_signal_kwarg | `action = task.payload.get("action", "generate")` |
| `quant_nanggroe/agents/coder.py` | 83 | unknown_signal_kwarg | `if action == "generate":` |
| `quant_nanggroe/agents/coder.py` | 85 | unknown_signal_kwarg | `elif action == "review":` |
| `quant_nanggroe/agents/coder.py` | 87 | unknown_signal_kwarg | `elif action == "generate_tests":` |

## Verdict

**PASS_WITH_FINDINGS**

A PASS here means the mechanical slice is clean, not that the subsystem is production-ready. Admission and capital remain governed by `CANONICAL.md`.
