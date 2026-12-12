# Audit 03 - research_backtest

**Reviewer:** coordinator static review (read-only). The Hermes model reviewer was unavailable: the shared gateway is locked by another session and every one-shot call hung with zero bytes. This report does not claim a line-by-line human read; it states exact mechanical coverage plus targeted contract anchors.

## Coverage

- Files: **71** (4,100,285 bytes, 56 Python)
- Parse failures: **0**
- Empty files: **0**
- `pass`/`...` stubs: **16**; NotImplemented: **2**; mock references: **2**; TODO/FIXME: **2**; placeholders: **2**; secret-pattern hits: **0**
- Byte-identical groups inside this slice: **1**

## Findings

### Byte-identical groups

- `c0e67c0d9510453c`: `quant_nanggroe/engine/portfolio/tests/__init__.py`, `quant_nanggroe/research/__init__.py`

### Contract / hygiene anchors (first 18)

| Path | Line | Kind | Text |
|---|---:|---|---|
| `quant_nanggroe/engine/backtest/engines/forex_engine.py` | 71 | todo | `"""Normalize forex symbol to 'XXX/YYY' format.` |
| `quant_nanggroe/engine/backtest/engines/market_detection.py` | 32 | todo | `# Forex pairs: XXX/YYY or XXXXXX.FX` |
| `quant_nanggroe/engine/backtest/nautilus_adapter.py` | 851 | not_implemented | `raise NotImplementedError(` |
| `quant_nanggroe/engine/backtest/nautilus_adapter.py` | 906 | not_implemented | `except (ImportError, NotImplementedError):` |
| `quant_nanggroe/engine/portfolio/tests/test_optimizer.py` | 40 | mock | `def test_optimize_portfolio_requires_pypfopt(monkeypatch):` |
| `quant_nanggroe/engine/portfolio/tests/test_optimizer.py` | 43 | mock | `monkeypatch.setattr(opt_module, "_PYPFOPT_AVAILABLE", False)` |
| `quant_nanggroe/research/experiment_contract.py` | 185 | unknown_signal_kwarg | `reg.add_argument("--overwrite", action="store_true")` |

## Verdict

**PASS_WITH_FINDINGS**

A PASS here means the mechanical slice is clean, not that the subsystem is production-ready. Admission and capital remain governed by `CANONICAL.md`.
