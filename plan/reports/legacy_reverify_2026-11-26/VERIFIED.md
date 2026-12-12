# Verified Legacy Tasks — 2026-11-26

Environment: `C:\qna_main`, branch `reconstruct_rust`, HEAD
`9ecd84bd6d819b77ecbcf584f00d3c6269db093d`.
Interpreter: `.venv/Scripts/python.exe` (Python 3.11.15).
Pytest temp redirected: `TMP=TEMP=TMPDIR=C:\qna_main\.tmp_pytest` because the
default `%TEMP%\pytest-of-Hi` is inaccessible (`WinError 5`).

## Task index

| Task | Result | Evidence |
|------|--------|----------|
| T0.2 | three gates exit 0; blind-spot test 10 passed | `T0_2.md` |
| T0.10 | portability gate PASS; 6 tests | this file |
| T1.1 | 15 permission tests | this file |
| T1.2 | closed-set test (now 17 passed) | `T1_2.md` |
| T1.3 | schema-v2 46 passed; dedup 7 passed | `T1_3.md` |
| T1.4 | promotion writer; closed-set 17 passed | `T1_4.md` |
| T1.5 | 31 reason codes asserted; 15 passed | `T1_5.md` |
| T1b.1 | root allowlist 32 vs git; 3 tests | `T1b_1.md` |
| T1b.5 | root classification 0 missing; probe detected | `T1b_5.md` |
| T1b.8 | single-entrypoint test | this file |
| T4.1 | wf check exit 0; per-fold 3 passed | `T4_1.md` |
| T4.3 | purge gap + round-trip metrics; 6 tests | `T4_3.md` |
| T4.4 | fill bar + per-leg costs/EOD; 6 tests | `T4_4.md` |
| T6.7 | provenance badge; 8 tests, build | `T6_7.md` |
| T6.8 | dashboard suite 465/465 | `T6_8.md` |
| T6.9 | dashboard suite 465/465, build | `T6_9.md` |
| G1.3 | live docs 0 old / 11 new | `G1_3.md` |
| G2.2 | prometheus 2 refs, dashboard 2 refs | `G2_2.md` |
| G3.2 | archive markers preserved | `G3_2.md` |

## T0.10 — Path portability

Command:

```
.venv/Scripts/python.exe scripts/path_portability_gate.py
.venv/Scripts/python.exe -m pytest tests/test_path_portability.py -q
```

Result:

```
path_portability_gate: PASS
6 passed, 1 warning in 2.45s
```

Exit codes: `0`, `0`.

## T1.1 — Close permission map

Command:

```
.venv/Scripts/python.exe -m pytest quant_nanggroe/tests/test_trading_permission.py -q
```

Result: `15 passed`, exit `0`.

## T1b.8 — Single entry point

Command:

```
.venv/Scripts/python.exe -m pytest tests/test_single_entrypoint.py -q
```

Result: pass, exit `0`.

## Scope declaration

These checks exercise only repository-local code and temporary directories. No
broker, live account, trading permission file, risk limit, journal, or
kill-switch state was modified. Capital remains NO-GO.
