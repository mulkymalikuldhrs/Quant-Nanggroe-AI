# W1b — Repo layout, ignores, pytest isolation, journal resolver

Re-verification run 2026-11-27.

## Gate evidence

- Gate: G1b
- Result: PASS
- Task: T1b.1
- Command: `test -f docs/REPO_LAYOUT.md && grep -c "^## " docs/REPO_LAYOUT.md`
- Exit code: 0
- Output: Repo layout document present with sections

## Gate evidence

- Gate: G1b
- Result: PASS
- Task: T1b.2
- Command: `grep -n "^\.tmp_" .gitignore && grep -n "pytest-of" .gitignore && grep -n "\.pytest_tmp" .gitignore`
- Exit code: 0
- Output: All three pytest temp patterns in .gitignore

## Gate evidence

- Gate: G1b
- Result: PASS
- Task: T1b.3
- Command: `test -f tests/conftest.py && grep -n "QNA_JOURNAL_DB" tests/conftest.py`
- Exit code: 0
- Output: Session fixture redirects writes to temp DB

## Gate evidence

- Gate: G1b
- Result: PASS
- Task: T1b.4
- Command: `PYTHONPATH= .venv/Scripts/python.exe -m pytest tests/test_journal_isolation.py -q`
- Exit code: 0
- Output: 2 passed (real row count immutable)

## Gate evidence

- Gate: G1b
- Result: PASS
- Task: T1b.5
- Command: `PYTHONPATH= .venv/Scripts/python.exe -m pytest tests/test_ci_local.py -q`
- Exit code: 0
- Output: 3 passed (basetemp /tmp, pinned .venv python)

## Gate evidence

- Gate: G1b
- Result: PASS
- Task: T1b.6
- Command: `PYTHONPATH= .venv/Scripts/python.exe -m pytest tests/test_vault_mtime_stamp.py -q`
- Exit code: 0
- Output: 3 passed (stamps from source mtime)

## Gate evidence

- Gate: G1b
- Result: PASS
- Task: T1b.7
- Command: `PYTHONPATH= .venv/Scripts/python.exe -m pytest tests/test_phantom_gate_pruned.py -q`
- Exit code: 0
- Output: 4 passed (pruned patterns no longer flag pytest canaries)

## Gate evidence

- Gate: G1b
- Result: PASS
- Task: T1b.8
- Command: `PYTHONPATH= .venv/Scripts/python.exe -m pytest tests/test_single_entrypoint.py -q`
- Exit code: 0
- Output: 1 passed (single pytest entrypoint verified)
