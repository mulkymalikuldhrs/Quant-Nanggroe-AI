# Audit 10 - plan_reports

**Reviewer:** coordinator static review (read-only). The Hermes model reviewer was unavailable: the shared gateway is locked by another session and every one-shot call hung with zero bytes. This report does not claim a line-by-line human read; it states exact mechanical coverage plus targeted contract anchors.

## Coverage

- Files: **426** (11,925,504 bytes, 4 Python)
- Parse failures: **0**
- Empty files: **1**
- `pass`/`...` stubs: **10**; NotImplemented: **5**; mock references: **10**; TODO/FIXME: **11**; placeholders: **12**; secret-pattern hits: **1**
- Byte-identical groups inside this slice: **12**

## Findings

### Secret-pattern hits (values never printed)

- `plan/reports/q_gates/Q8_BOOTSTRAP.md` — 1 hit(s); classify fixture vs live before acting.

### Byte-identical groups

- `74e3507b51a91f0b`: `plan/reports/_imports_after_ruff.txt`, `plan/reports/_imports_final.txt`
- `265823ccd6a4f3c9`: `plan/reports/_phantom_final.txt`, `plan/reports/_phantom_gate_after.txt`
- `82b3e6a6c090a576`: `plan/reports/_ruff_after.txt`, `plan/reports/_w15_t156_ruff.txt`
- `dc8730dfa352fa92`: `plan/reports/clean_c_round2_2026-11-25.md`, `plan/reports/clean_c_round2_2026-11-25.txt`
- `28fcc84acef283fc`: `plan/reports/q_gates/Q1_OPENAPI.json`, `plan/reports/q_gates/Q5_OPENAPI.json`
- `a81debdbfc8bdf53`: `plan/reports/q_gates/_gate_Q0.txt`, `plan/reports/q_gates/_verify_Q0_2026-11-29.txt`
- `3b9f9eacdddc3248`: `plan/reports/q_gates/_gate_Q1.txt`, `plan/reports/q_gates/_verify_Q1_2026-11-29.txt`
- `e1a61267f1060883`: `plan/reports/q_gates/_gate_Q2.txt`, `plan/reports/q_gates/_verify_Q2_2026-11-29.txt`
- `d75b246f0b5bf4f4`: `plan/reports/q_gates/_gate_Q3.txt`, `plan/reports/q_gates/_verify_Q3_2026-11-29.txt`
- `3d66d94fb631f22a`: `plan/reports/q_gates/_gate_Q5.txt`, `plan/reports/q_gates/_verify_Q5_2026-11-29.txt`

### Contract / hygiene anchors (first 18)

| Path | Line | Kind | Text |
|---|---:|---|---|
| `plan/reports/ARCHITECTURE_CURRENT_VS_INTENDED_2026-12-04.md` | 66 | unknown_signal_kwarg | `C --> D["Order(metadata={strategy_name})"]` |
| `plan/reports/ARCHITECTURE_CURRENT_VS_INTENDED_2026-12-04.md` | 85 | unknown_signal_kwarg | `- `quant_nanggroe/api/routes/trading.py:234-345` — route, `require_role()` di `:250`, `Order` dengan `metadata={"strategy_name": ...}` di `:273-288`, `execute_o` |
| `plan/reports/CI_GATE_TRUTH_2026-11-27.md` | 110 | mock | ``explicit _JOURNAL_DB monkeypatch` → `QNA_JOURNAL_DB` → real journal.` |
| `plan/reports/HERMES_INDEPENDENT_REVIEW_2026-12-03.md` | 97 | mock | `shows a *failed update* keeps the registration, but it monkeypatches` |
| `plan/reports/QNA_FILE_AUDIT_2026-12-07/FILE_INVENTORY.csv` | 1224 | todo | `docs/archive/TODO.md,DOCUMENTATION,tracked,4489,5da2a32fafdce4a6bd15840bbb4a13f68c9bc408451622def0d43de428f43f87,.md,False` |
| `plan/reports/QNA_FILE_AUDIT_2026-12-07/FILE_INVENTORY.csv` | 1458 | todo | `external/mt5x/TODO.md,EXTERNAL_MT5X,ignored,4339,e3c27b4334747cfe88071ead864a1cca3687d0275b10ba8c5763b9a43b5266fd,.md,False` |
| `plan/reports/QNA_FILE_AUDIT_2026-12-07/README.md` | 68 | todo | `- TODO/stub lexical triage: 263 marker hits across 104 files. The scan includes many UI input hints and intentional abstract/fail-closed shims; see STUB_TRIAGE.` |
| `plan/reports/QNA_FILE_AUDIT_2026-12-07/STUB_TRIAGE.md` | 1 | todo | `# TODO / Stub / Placeholder Triage — 2026-12-07` |
| `plan/reports/QNA_FILE_AUDIT_2026-12-07/STUB_TRIAGE.md` | 19 | not_implemented | `\| quant_nanggroe/agents/execution/tools.py, agents/tools/execution.py \| Removed execution-tool paths raise NotImplementedError / fail closed \| Compatibility cod` |
| `plan/reports/QNA_FILE_AUDIT_2026-12-07/STUB_TRIAGE.md` | 20 | not_implemented | `\| quant_nanggroe/engine/data/processors/base.py \| Abstract processor methods raise NotImplementedError \| Base class \| Expected abstract behavior, not a defect. ` |
| `plan/reports/QNA_FILE_AUDIT_2026-12-07/STUB_TRIAGE.md` | 21 | not_implemented | `\| quant_nanggroe/engine/backtest/nautilus_adapter.py \| Unsupported adapter operations raise NotImplementedError \| Adapter fallback catches unsupported operation` |
| `plan/reports/QNA_FILE_AUDIT_2026-12-07/STUB_TRIAGE.md` | 22 | todo | `\| quant_nanggroe/agents/coder.py \| Generates TODO scaffolding \| Code-generation feature \| Expected generated output, not an implementation. \|` |
| `plan/reports/QNA_FILE_AUDIT_2026-12-07/files_2026-12-07.jsonl` | 494 | todo | `{"bytes": 4489, "flags": [{"count": 3, "lines": [1, 13, 15], "rule": "todo_marker"}], "kind": "text", "lines": 102, "path": "docs/archive/TODO.md", "sha256": "5` |
| `plan/reports/QNA_INVENTORY_2026-12-08.csv` | 973 | todo | `docs/archive/TODO.md,4489,.md,5da2a32fafdce4a6` |
| `plan/reports/T16_6_EXNESS_DISCOVERY_2026-11-26.md` | 47 | mock | `tests isolate it with monkeypatch. No production ledger was touched.` |
| `plan/reports/W18_T18.8-T18.10_EVIDENCE.md` | 101 | not_implemented | `async def _place_order(self, order) -> OrderResult              # NotImplementedError` |
| `plan/reports/W18_T18.8-T18.10_EVIDENCE.md` | 121 | not_implemented | ``NotImplementedError` naming the class.` |
| `plan/reports/W19_T19.1_EVIDENCE.md` | 56 | mock | `(monkeypatched `_git`: current-branch pair used, no-upstream → (0,0), detached` |

## Verdict

**PASS_WITH_FINDINGS**

A PASS here means the mechanical slice is clean, not that the subsystem is production-ready. Admission and capital remain governed by `CANONICAL.md`.
