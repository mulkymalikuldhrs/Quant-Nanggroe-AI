# Audit 14 - dashboard_rest

**Reviewer:** coordinator static review (read-only). The Hermes model reviewer was unavailable: the shared gateway is locked by another session and every one-shot call hung with zero bytes. This report does not claim a line-by-line human read; it states exact mechanical coverage plus targeted contract anchors.

## Coverage

- Files: **66** (1,126,622 bytes, 13 Python)
- Parse failures: **0**
- Empty files: **3**
- `pass`/`...` stubs: **0**; NotImplemented: **2**; mock references: **0**; TODO/FIXME: **0**; placeholders: **10**; secret-pattern hits: **0**
- Byte-identical groups inside this slice: **1**

## Findings

### Byte-identical groups

- `e3b0c44298fc1c14`: `electron-app/public/qna-icon.png`, `gui/__init__.py`, `gui/screens/__init__.py`

### Contract / hygiene anchors (first 18)

| Path | Line | Kind | Text |
|---|---:|---|---|
| `gui/screens/base.py` | 104 | not_implemented | `raise NotImplementedError` |
| `gui/screens/base.py` | 107 | not_implemented | `raise NotImplementedError` |

## Verdict

**PASS_WITH_FINDINGS**

A PASS here means the mechanical slice is clean, not that the subsystem is production-ready. Admission and capital remain governed by `CANONICAL.md`.
