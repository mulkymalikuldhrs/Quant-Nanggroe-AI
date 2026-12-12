# Audit 12 - docs_archive

**Reviewer:** coordinator static review (read-only). The Hermes model reviewer was unavailable: the shared gateway is locked by another session and every one-shot call hung with zero bytes. This report does not claim a line-by-line human read; it states exact mechanical coverage plus targeted contract anchors.

## Coverage

- Files: **269** (2,759,816 bytes, 46 Python)
- Parse failures: **0**
- Empty files: **2**
- `pass`/`...` stubs: **13**; NotImplemented: **11**; mock references: **14**; TODO/FIXME: **16**; placeholders: **138**; secret-pattern hits: **2**
- Byte-identical groups inside this slice: **3**

## Findings

### Secret-pattern hits (values never printed)

- `docs/archive/archive/plan-reports-2026-11/MD_INVENTORY.md` — 1 hit(s); classify fixture vs live before acting.
- `docs/archive/archive/research-2026-10/architecture-survey-2026-10-10.md` — 1 hit(s); classify fixture vs live before acting.

### Byte-identical groups

- `e3b0c44298fc1c14`: `archive/root-2026-11-24/pytest-logs/pytest_output.txt`, `archive/root_junk_2026-09-04/temp_file`
- `b5702afcc7f9bc9b`: `docs/archive/archive/PLAN_BACKLOG.md`, `docs/archive/archive/PLAN_TODO.md`
- `ee5aa6e77d6edb1d`: `docs/archive/docs/test_silent_check.md`, `docs/archive/docs/test_taint_probe.md`

### Contract / hygiene anchors (first 18)

| Path | Line | Kind | Text |
|---|---:|---|---|
| `archive/old-scripts/.project_state.json` | 4 | unknown_signal_kwarg | `"main.py": "\"\"\"\n? Agentic AI System - Main Entry Point\nAutonomous Multi-Agent Intelligence System\n\nMade with ?? by Mulky Malikul Dhaher in Indonesia ??\n` |
| `archive/old-scripts/.project_state.json` | 11 | todo | `"doc_12_TASKS.md": "# Python Backend Implementation Status\n\nBased on an audit of the Python codebase (`quant_nanggroe/`), several subsystems contain placehold` |
| `archive/old-scripts/qna-aihf-adapter.py` | 44 | unknown_signal_kwarg | `action="store_true",` |
| `archive/root-2026-11-24/usd-news-2026-10/usd-news-alert-cron-skill.md` | 819 | todo | `BADWORD = re.compile(r'(PLACEHOLDER\|TBD\|XXX\|\u9fff\u6587)', re.I)` |
| `archive/root-2026-11-24/usd-news-2026-10/usd-news-alert-cron-skill.md` | 953 | todo | `BADWORD = re.compile(r'(PLACEHOLDER\|TBD\|XXX\|^-_-$\|_-_)', re.I \| re.M)` |
| `archive/root-2026-11-24/usd-news-2026-10/usd-news-alert-cron-skill.md` | 1949 | todo | ``r'(PLACEHOLDER\|TBD\|XXX\|^-_-$\|^## __\|\.\.\.\|\blol\b)'`.` |
| `archive/scripts_rot_2026-09-05/qna-paper-daemon.py` | 86 | unknown_signal_kwarg | `parser.add_argument("--dry-run", action="store_true",` |
| `archive/scripts_rot_2026-09-05/qna-paper-daemon.py` | 88 | unknown_signal_kwarg | `parser.add_argument("--verbose", "-v", action="store_true",` |
| `archive/scripts_rot_2026-09-05/qna-paper-daemon.py` | 94 | unknown_signal_kwarg | `parser.add_argument("--live-data", action="store_true",` |
| `archive/scripts_rot_2026-09-05/qna-paper-daemon.py` | 737 | not_implemented | `except NotImplementedError:` |
| `archive/scripts_rot_2026-09-14/island_scan.py` | 103 | except_pass | `except Exception: pass` |
| `archive/scripts_rot_2026-09-14/island_scan.py` | 106 | except_pass | `except Exception: pass` |
| `docs/archive/INDEX.md` | 35 | todo | `\| `TODO.md` \| Working task list from an earlier session. \|` |
| `docs/archive/TODO.md` | 1 | todo | `> **ARCHIVED TODO.md — pre-existing, unindexed until 2026-10-02.**` |
| `docs/archive/TODO.md` | 13 | todo | `# Quant Nanggroe AI — Institutional Master TODO & Roadmap` |
| `docs/archive/TODO.md` | 15 | todo | `Dokumen ini adalah **peta jalan resmi (Master TODO)** pengembangan platform **Quant-Nanggroe-AI** menuju sistem **Autonomous Quantitative Hedge Fund Institusion` |
| `docs/archive/agent-notes/agents__SKILL.md` | 41 | not_implemented | `- [ ] Are data providers REAL (actual API calls) or STUBS (hardcoded/NotImplementedError)?` |
| `docs/archive/agent-notes/hermes__2026-09-02_205500-qna-autonomous-hedge-fund.md` | 41 | mock | `Run pytest expect PASS (MagicMock already done).` |

## Verdict

**PASS_WITH_FINDINGS**

A PASS here means the mechanical slice is clean, not that the subsystem is production-ready. Admission and capital remain governed by `CANONICAL.md`.
