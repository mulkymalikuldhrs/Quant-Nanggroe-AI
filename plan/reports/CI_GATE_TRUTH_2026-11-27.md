# CI gate truth — 2026-11-27

Scope: reconcile the three commands that `scripts/ci_local.sh` and
`.github/workflows/ci.yml` run before pytest, against the current checkout
(`reconstruct_rust`, HEAD `9ecd84bd6d819b77ecbcf584f00d3c6269db093d`).

## 1. Truth gate — now green

Before this pass: `python scripts/verify_truth.py --check` exited 1 with
`TRUTH.md STALE` (generated 2026-11-25 00:29 UTC).

Action: ran the authorised generator, not a hand edit.

```
PYTHONPATH= .venv/Scripts/python.exe scripts/verify_truth.py      # exit 0, "wrote TRUTH.md"
PYTHONPATH= .venv/Scripts/python.exe scripts/verify_truth.py --check  # exit 0, "TRUTH.md up to date"
```

Backup of the pre-regeneration file:
`plan/reports/backups/2026-11-26_docs/TRUTH.md.pre-regen`.

The regenerated measurements moved in four places, each explained by disk state:

| Figure | Old | New | Cause |
|---|---|---|---|
| Journal rows | 72 | 128 | rows appended to `quant_nanggroe/data/qna_trade_journal.db` on 2026-11-25/26 |
| Live `.py` | 1299 | 1346 | new/untracked source and reports since 2026-11-25 |
| `*.md` on disk | 69 | 231 | `plan/reports/**` growth (176 `.md` under `plan/`) |
| Dashboard pages / API routes | 42 / 40 | 43 / 41 | current tree |

Journal provenance finding (Q3): all 128 rows carry `source='live'` and
`account_login=0`, with no broker ticket. 99 rows carry no exit evidence and 2
are `outcome='unresolved'`. The rows are not attributable to a verified live
account, so no performance claim may cite them. Recorded, not modified: the
journal is user data.

## 2. Import integrity — green

```
PYTHONPATH= .venv/Scripts/python.exe scripts/check_imports.py   # exit 0
check_imports: clean -- no module imports an undefined package name
```

## 3. Ruff — was red at HEAD, now green

At HEAD (files clean in git, i.e. not user edits): **93 errors**.

```
I001 unsorted-imports              86
F541 f-string-missing-placeholders  6
F821 undefined-name                 1
```

- `F821`: `scripts/debug_smc_signal.py` called `generate_signal_at` before its
  definition at module scope — a genuine `NameError` on import of that script.
  Fixed by moving the definition above its first use.
- `I001`/`F541`: fixed with `ruff check . --fix` (safe fixes only). No logic
  changed; import order and f-prefix removal only.

```
PYTHONPATH= .venv/Scripts/python.exe -m ruff check . --fix   # 92 fixed
PYTHONPATH= .venv/Scripts/python.exe -m ruff check .         # exit 0, "All checks passed!"
```

## 4. Mypy — red, and not closable in this pass

`pyproject.toml [tool.mypy]` sets `strict = true`, `disallow_untyped_defs`,
`disallow_incomplete_defs`. The CI command is
`mypy quant_nanggroe/ --ignore-missing-imports`.

```
PYTHONPATH= .venv/Scripts/python.exe -m mypy quant_nanggroe/ --ignore-missing-imports
# exit 1 — Found 5725 errors in 698 files (checked 1019 source files)
```

Concentration: `live_engine.py` 195, `exchange/mt5_broker.py` 99,
`engine_production_bridge.py` 88, `engine/agentic/autonomous.py` 84.

This is a pre-existing, repository-wide annotation deficit, not a regression
from this session: none of the top files were modified by the session's edits.
Closing it means annotating ~700 files; that is a dedicated workstream, not a
closeout fix. The gate is therefore left **red and named**, not bypassed.
Loosening `strict` to make CI green would be weakening a gate and is rejected.

Consequence: `bash scripts/ci_local.sh` cannot exit 0 today. It stops at the
mypy step. T7.3 remains blocked with this evidence.

## 5. What this pass proves

- The truth gate is now satisfiable and green; staleness was the only blocker.
- CI's lint step was failing on HEAD itself, independent of the dirty worktree;
  it is now green after safe mechanical fixes.
- CI's type step is failing at a scale that is a project, not a patch.

No gate threshold was changed. `CANONICAL.md` untouched. No commit, no push.

## 6. Test suite was writing to the operator's real journal

Measured: the journal held 128 rows before a full suite run and 145 after it —
17 synthetic fills appended to `quant_nanggroe/data/qna_trade_journal.db`.

Cause: `ExecutionManager.execute_order` calls `journal_sync.record_open()` on
every fill, and `record_open()` opened `_get_db()`, which returned the hardcoded
journal path unconditionally. Any test that drove the real manager to a fill
wrote into production data.

Fix (write-only redirection; readers unchanged):

- `journal_sync._get_db()` is now the **write** target with precedence
  `explicit _JOURNAL_DB monkeypatch` → `QNA_JOURNAL_DB` → real journal.
- `journal_sync._read_db()` is the **read** target and always returns
  `_JOURNAL_DB`; `read_trades`, `journal_trade_sum`,
  `get_signal_context_by_ticket`, `journal_row_count`, `self_eval` and
  `get_journal_stats` use it. A redirected write target therefore cannot make
  the real journal read as empty.
- Root `conftest.py` gained a session fixture `_isolate_trade_journal_writes`
  that sets `QNA_JOURNAL_DB` to a per-session temp file.
- Regression test:
  `tests/test_journal_single_source.py::test_write_redirection_cannot_append_to_the_real_journal`
  asserts (a) writes land in the redirected DB, (b) the real row count does not
  move, (c) an explicit `_JOURNAL_DB` patch beats the session env, and
  (d) `_read_db()` ignores the override.

One existing test pinned the old internal: `test_journal_stats_no_db` patched
`_get_db` while asserting on `get_journal_stats()` — a reader. It passed only
because the real journal was absent. Repointed to `_read_db`.

Verification: full suite with isolation → journal still 145 rows afterwards.

## 7. `pytest-timeout` was declared but not installed

`pyproject.toml` sets `timeout = 120` and declares `pytest-timeout` in the dev
dependency group, but the package was absent from `.venv`. Every run printed
`PytestConfigWarning: Unknown config option: timeout` — the 120 s hang guard was
inert. Installed the declared version:

```
PYTHONPATH= .venv/Scripts/python.exe -m pip install "pytest-timeout>=2.4.0"
# Successfully installed pytest-timeout-2.4.0
```

## 8. Remaining gate chain

`bash scripts/ci_local.sh` still cannot exit 0 because of the mypy step
(§4). Ruff, truth and import-integrity steps are now green; pytest is green
(see `plan/reports/_pytest_final2.txt`).

`scripts/ci_local.sh` was also grading the wrong interpreter: it invoked bare
`python`, which on this host resolves to 3.14.6, while the project runs on
`.venv` (3.11.15). It now resolves `$PY` from `.venv` first and invokes
`"$PY" -m ruff/mypy/pytest`, plus a pytest basetemp rooted outside the repo
(`/tmp/qna-pytest-$$`, falling back to `$LOCALAPPDATA/Temp`, failing closed
otherwise). The default previously landed under `$TEMP`, which on this host is
`<repo>/.tmp_pytest` — the source of the `.tmp_pytest` scan noise. `mktemp -t`
was rejected for the same reason: it honours `$TEMP`.

## 9. `sync_obsidian_vault.py` was not idempotent

`test_sync_idempotent` failed intermittently: `_front_matter()` stamped
`date:` from wall-clock `now` and re-stamped `measured_at` for TRUTH.md on
every call, so every sync rewrote every note and the `skipped` branch was
unreachable. It passed only when both syncs landed inside the same second.

Fixed by deriving both stamps from the source file's mtime, which makes the
note bytes a pure function of the source. `tests/test_obsidian_vault_sync.py`
passes deterministically now (3 passed).

## 10. Gate verifier could not see 20 of 29 waves

`scripts/verify_q_gate.py` accepted only `Q[0-9]`, but 20 of the 29 waves in
`plan/qna_plan.json` are keyed `W0..W16` and gated `G0..G16`. Passing `G1`
printed `invalid gate` and exited 2 — so roughly two thirds of the roadmap had
no working gate-artifact check, and a green run proved nothing about them.

Fixed:

- `resolve_wave()` accepts an exact wave id (`Q0`, `W15`), then a gate id
  (`G15`, `G0`). `Q0..Q9` keep their previous meaning.
- The `## Gate evidence` block is required in **at least one** evidence file
  per task, not every file. Requiring it everywhere forced prose into source
  modules (`plan/plan_lint.py`,
  `quant_nanggroe/api/routes/e_feature_surface.py`), which is why those tasks
  could never have satisfied it. Existence, emptiness and placeholder checks
  still run on every listed file.
- New negative controls: block in one of several files passes, block in none
  fails, `G0` resolves to the same wave as `Q0`.
  (`tests/test_verify_q_gate.py`, 12 passed.)

Consequence: the W-wave gates now actually run, and most of them fail because
their evidence reports never carried a gate block. That is newly measured
documentation debt, not a regression — see `plan/reports/GATE_EVIDENCE_DEBT_2026-11-27.md`.


