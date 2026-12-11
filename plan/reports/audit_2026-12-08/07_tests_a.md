# Audit 07 - tests_a

**Reviewer:** coordinator static review (read-only). The Hermes model reviewer was unavailable: the shared gateway is locked by another session and every one-shot call hung with zero bytes. This report does not claim a line-by-line human read; it states exact mechanical coverage plus targeted contract anchors.

## Coverage

- Files: **3** (2,204 bytes, 3 Python)
- Parse failures: **0**
- Empty files: **0**
- `pass`/`...` stubs: **0**; NotImplemented: **0**; mock references: **3**; TODO/FIXME: **0**; placeholders: **0**; secret-pattern hits: **0**
- Byte-identical groups inside this slice: **0**

## Findings

### Contract / hygiene anchors (first 18)

| Path | Line | Kind | Text |
|---|---:|---|---|
| `tests/conftest.py` | 47 | mock | `def _pin_legacy_broker_backend(monkeypatch):` |
| `tests/conftest.py` | 53 | mock | `monkeypatch.delenv("QNA_BROKER_BACKEND", raising=False)` |
| `tests/conftest.py` | 54 | mock | `monkeypatch.delenv("QNA_MT5X_ENABLED", raising=False)` |

## Verdict

**PASS_WITH_FINDINGS**

A PASS here means the mechanical slice is clean, not that the subsystem is production-ready. Admission and capital remain governed by `CANONICAL.md`.
