# Audit 15 - rust

**Reviewer:** coordinator static review (read-only). The Hermes model reviewer was unavailable: the shared gateway is locked by another session and every one-shot call hung with zero bytes. This report does not claim a line-by-line human read; it states exact mechanical coverage plus targeted contract anchors.

## Coverage

- Files: **97** (2,105,007 bytes, 4 Python)
- Parse failures: **0**
- Empty files: **0**
- `pass`/`...` stubs: **0**; NotImplemented: **8**; mock references: **2**; TODO/FIXME: **3**; placeholders: **0**; secret-pattern hits: **0**
- Byte-identical groups inside this slice: **6**

## Findings

### Byte-identical groups

- `37ec4665a8102d11`: `rust/app-cases/http/example-004-get-api.body`, `rust/app-cases/http/example-006-get-api.body`
- `9d645029f3fb432e`: `rust/qna-atr-sl/.gitignore`, `rust/qna-quick-veto/.gitignore`, `rust/qna-trading-profile/.gitignore`, `rust/qna-vix-gate/.gitignore`
- `619d6658e2e4e542`: `rust/qna-atr-sl/build.rs`, `rust/qna-quick-veto/build.rs`, `rust/qna-trading-profile/build.rs`, `rust/qna-vix-gate/build.rs`
- `a7ca2bbb57c4d34e`: `rust/qna-atr-sl/src/js.rs`, `rust/qna-quick-veto/src/js.rs`, `rust/qna-trading-profile/src/js.rs`, `rust/qna-vix-gate/src/js.rs`
- `c0b62b7dfe0f61bf`: `rust/qna-atr-sl/src/pyconv.rs`, `rust/qna-quick-veto/src/pyconv.rs`, `rust/qna-trading-profile/src/pyconv.rs`, `rust/qna-vix-gate/src/pyconv.rs`
- `d07990b4700b49df`: `rust/qna-atr-sl/src/pynum.rs`, `rust/qna-quick-veto/src/pynum.rs`, `rust/qna-trading-profile/src/pynum.rs`, `rust/qna-vix-gate/src/pynum.rs`

### Contract / hygiene anchors (first 18)

| Path | Line | Kind | Text |
|---|---:|---|---|
| `rust/AUDIT_INDEX.csv` | 488 | todo | `docs/archive/TODO.md,docs-1,DOC-DATA-KEEP,4489,103,5da2a32fafdce4a6bd15840bbb4a13f68c9bc408451622def0d43de428f43f87,text` |
| `rust/AUDIT_SLICES.csv` | 488 | todo | `docs/archive/TODO.md,docs-1` |
| `rust/COVERAGE.csv` | 488 | todo | `docs/archive/TODO.md,DOC-NO-ANALYZER-UNIT,DOC-DATA-KEEP` |
| `rust/analyze.json` | 4340 | mock | `"risk": "monkeypatching",` |
| `rust/analyze.json` | 14106 | mock | `"risk": "monkeypatching",` |
| `rust/qna-atr-sl/src/lib.rs` | 173 | not_implemented | `"NotImplementedError" => e::PyNotImplementedError::new_err(text),` |
| `rust/qna-quick-veto/src/lib.rs` | 173 | not_implemented | `"NotImplementedError" => e::PyNotImplementedError::new_err(text),` |
| `rust/qna-trading-profile/src/lib.rs` | 173 | not_implemented | `"NotImplementedError" => e::PyNotImplementedError::new_err(text),` |
| `rust/qna-vix-gate/src/lib.rs` | 173 | not_implemented | `"NotImplementedError" => e::PyNotImplementedError::new_err(text),` |

## Verdict

**PASS_WITH_FINDINGS**

A PASS here means the mechanical slice is clean, not that the subsystem is production-ready. Admission and capital remain governed by `CANONICAL.md`.
