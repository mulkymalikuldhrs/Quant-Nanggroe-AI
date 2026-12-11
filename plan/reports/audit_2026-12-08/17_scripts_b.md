# Audit 17 - scripts_b

**Reviewer:** coordinator static review (read-only). The Hermes model reviewer was unavailable: the shared gateway is locked by another session and every one-shot call hung with zero bytes. This report does not claim a line-by-line human read; it states exact mechanical coverage plus targeted contract anchors.

## Coverage

- Files: **101** (994,144 bytes, 92 Python)
- Parse failures: **0**
- Empty files: **1**
- `pass`/`...` stubs: **22**; NotImplemented: **1**; mock references: **2**; TODO/FIXME: **1**; placeholders: **20**; secret-pattern hits: **0**
- Byte-identical groups inside this slice: **0**

## Findings

### Contract / hygiene anchors (first 18)

| Path | Line | Kind | Text |
|---|---:|---|---|
| `scripts/oos_decay_tracker.py` | 65 | unknown_signal_kwarg | `parser.add_argument("--alert-if-decayed", action="store_true", help="Exit 1 if Sharpe decayed below threshold")` |
| `scripts/oos_decay_tracker.py` | 66 | unknown_signal_kwarg | `parser.add_argument("--json", action="store_true", help="Output JSON")` |
| `scripts/paper_completion_gate.py` | 400 | unknown_signal_kwarg | `parser.add_argument("--progress", action="store_true", help="Show ASCII progress bar and exit")` |
| `scripts/paper_completion_gate.py` | 401 | unknown_signal_kwarg | `parser.add_argument("--json", action="store_true", help="Output JSON report (default)")` |
| `scripts/path_portability_gate.py` | 172 | unknown_signal_kwarg | `ap.add_argument("--all", action="store_true",` |
| `scripts/permission_evidence_gate.py` | 377 | unknown_signal_kwarg | `ap.add_argument("--json", action="store_true", help="Output JSON report")` |
| `scripts/permission_evidence_gate.py` | 379 | unknown_signal_kwarg | `ap.add_argument("--quiet", action="store_true", help="Only print summary line")` |
| `scripts/promote_strategy.py` | 177 | unknown_signal_kwarg | `action="store_true",` |
| `scripts/promote_strategy.py` | 182 | unknown_signal_kwarg | `action="store_true",` |
| `scripts/promote_strategy.py` | 187 | unknown_signal_kwarg | `action="store_true",` |
| `scripts/purge_archive_wf.py` | 22 | unknown_signal_kwarg | `parser.add_argument("--confirm", action="store_true", required=True)` |
| `scripts/qna-architect.py` | 667 | unknown_signal_kwarg | `parser.add_argument("--json", action="store_true", help="Output JSON report")` |
| `scripts/qna-architect.py` | 668 | unknown_signal_kwarg | `parser.add_argument("--mermaid", action="store_true", help="Output mermaid graph only")` |
| `scripts/qna-architect.py` | 669 | unknown_signal_kwarg | `parser.add_argument("--check", action="store_true", help="CI mode: exit 1 on issues")` |
| `scripts/qna-cli.py` | 375 | unknown_signal_kwarg | `parser.add_argument("--json", action="store_true", help="Output as JSON")` |
| `scripts/qna-cli.py` | 416 | unknown_signal_kwarg | `p_serve.add_argument("--reload", action="store_true", help="Enable auto-reload")` |
| `scripts/qna-export.py` | 33 | unknown_signal_kwarg | `p.add_argument("--list-tables", action="store_true",` |
| `scripts/qna-warehouse-query.py` | 29 | unknown_signal_kwarg | `p.add_argument("--list-tables", action="store_true", help="Show available tables with row counts")` |

## Verdict

**PASS_WITH_FINDINGS**

A PASS here means the mechanical slice is clean, not that the subsystem is production-ready. Admission and capital remain governed by `CANONICAL.md`.
