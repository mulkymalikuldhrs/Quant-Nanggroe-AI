# Audit 20 - crosscut

**Reviewer:** coordinator static review (read-only). The Hermes model reviewer was unavailable: the shared gateway is locked by another session and every one-shot call hung with zero bytes. This report does not claim a line-by-line human read; it states exact mechanical coverage plus targeted contract anchors.

## Coverage

- Files: **76** (4,250,638 bytes, 23 Python)
- Parse failures: **16**
- Empty files: **3**
- `pass`/`...` stubs: **20**; NotImplemented: **0**; mock references: **6**; TODO/FIXME: **5**; placeholders: **1**; secret-pattern hits: **0**
- Byte-identical groups inside this slice: **2**

## Findings

### Parse failures

- `scratchpad/append_wm.py` — `1:invalid non-printable character U+FEFF`
- `scratchpad/patch.py` — `1:invalid non-printable character U+FEFF`
- `scratchpad/q1.py` — `1:invalid non-printable character U+FEFF`
- `scratchpad/wiremap_scan.py` — `1:invalid non-printable character U+FEFF`
- `scratchpad/wm_extract.py` — `1:invalid non-printable character U+FEFF`
- `scratchpad/wm_extract2.py` — `1:invalid non-printable character U+FEFF`
- `scratchpad/wm_extract3.py` — `1:invalid non-printable character U+FEFF`
- `scratchpad/wm_find.py` — `1:invalid non-printable character U+FEFF`
- `scratchpad/wm_inspect.py` — `1:invalid non-printable character U+FEFF`
- `scratchpad/wm_inspect2.py` — `1:invalid non-printable character U+FEFF`
- `scratchpad/wm_inspect3.py` — `1:invalid non-printable character U+FEFF`
- `scratchpad/wm_more.py` — `1:invalid non-printable character U+FEFF`
- `scratchpad/wm_show2.py` — `1:invalid non-printable character U+FEFF`
- `scratchpad/wm_showkeys.py` — `1:invalid non-printable character U+FEFF`
- `scratchpad/wm_topimp.py` — `1:invalid non-printable character U+FEFF`
- `scratchpad/write_wm.py` — `1:invalid non-printable character U+FEFF`

### Byte-identical groups

- `e3b0c44298fc1c14`: `20261203_201552_1ae781`, `scratchpad/visibility_dry/endpoints.csv`, `scratchpad/visibility_inventory_dry/endpoints.csv`
- `86e103eee95f588e`: `scratchpad/provider_test_attacker.json`, `scratchpad/provider_test_empty.json`

### Contract / hygiene anchors (first 18)

| Path | Line | Kind | Text |
|---|---:|---|---|
| `20261203_204101_c21204` | 1 | unknown_signal_kwarg | `{"id": "20261203_204101_c21204", "runtime_revision": 0, "runtime_generation": 0, "source": "cli", "created_source": null, "user_id": null, "session_key": null, ` |
| `conftest.py` | 83 | mock | `def _isolate_live_trading_opt_in(monkeypatch: pytest.MonkeyPatch) -> None:` |
| `conftest.py` | 100 | mock | `monkeypatch.delenv(var, raising=False)` |
| `qna.py` | 939 | unknown_signal_kwarg | `"COT context: %s=%s (grade=%s, action=%s)",` |
| `qna.py` | 1586 | unknown_signal_kwarg | `parser.add_argument("--json", action="store_true", help="machine-readable output")` |
| `qna.py` | 1604 | unknown_signal_kwarg | `add.add_argument("--disabled", action="store_true")` |
| `qna.py` | 1613 | unknown_signal_kwarg | `edit.add_argument("--clear-password", action="store_true")` |
| `qna.py` | 1620 | unknown_signal_kwarg | `edit.add_argument("--clear-api-secret", action="store_true")` |
| `qna.py` | 1622 | unknown_signal_kwarg | `edit.add_argument("--disabled", action="store_true")` |
| `qna.py` | 1623 | unknown_signal_kwarg | `edit.add_argument("--enabled", action="store_true")` |
| `qna.py` | 1632 | unknown_signal_kwarg | `activate.add_argument("--confirm", action="store_true", help="required for non-data_only")` |
| `qna.py` | 1655 | unknown_signal_kwarg | `parser.add_argument("--follow", action="store_true", help="tail new log lines")` |
| `qna.py` | 1656 | unknown_signal_kwarg | `parser.add_argument("--once", action="store_true", help="print a snapshot and exit")` |
| `qna.py` | 1666 | unknown_signal_kwarg | `action = args.action or ("follow" if args.follow else None)` |
| `qna.py` | 1671 | unknown_signal_kwarg | `if action == "export":` |
| `qna.py` | 1690 | unknown_signal_kwarg | `if action == "cleanup":` |
| `qna.py` | 1695 | unknown_signal_kwarg | `if action == "list":` |
| `qna.py` | 1715 | unknown_signal_kwarg | `parser.add_argument("--fix", action="store_true", help="apply all auto-fixable repairs")` |

## Verdict

**FAIL**

A PASS here means the mechanical slice is clean, not that the subsystem is production-ready. Admission and capital remain governed by `CANONICAL.md`.
