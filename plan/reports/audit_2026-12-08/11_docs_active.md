# Audit 11 - docs_active

**Reviewer:** coordinator static review (read-only). The Hermes model reviewer was unavailable: the shared gateway is locked by another session and every one-shot call hung with zero bytes. This report does not claim a line-by-line human read; it states exact mechanical coverage plus targeted contract anchors.

## Coverage

- Files: **73** (1,417,220 bytes, 0 Python)
- Parse failures: **0**
- Empty files: **0**
- `pass`/`...` stubs: **0**; NotImplemented: **0**; mock references: **0**; TODO/FIXME: **0**; placeholders: **2**; secret-pattern hits: **0**
- Byte-identical groups inside this slice: **0**

## Findings

### Contract / hygiene anchors (first 18)

| Path | Line | Kind | Text |
|---|---:|---|---|
| `docs/runbooks/weekly-maintenance.md` | 11 | unknown_signal_kwarg | `$action = New-ScheduledTaskAction -Execute "C:\qna_main\.venv\Scripts\python.exe" -Argument "C:\qna_main\scripts\weekly_maintenance.py"` |

## Verdict

**PASS_WITH_FINDINGS**

A PASS here means the mechanical slice is clean, not that the subsystem is production-ready. Admission and capital remain governed by `CANONICAL.md`.
