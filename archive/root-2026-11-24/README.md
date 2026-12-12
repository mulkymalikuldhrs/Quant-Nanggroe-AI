# Root cleanup archive — 2026-11-24 (Wave A9 / A11)

Stray entries removed from the repository root by the root-cleanup pass
(plan §1 Wave A: A9 scratchpad, A11 stray root files). Nothing here is
referenced by code, tests, CI, or the launcher paths asserted in
`tests/test_launcher_consistency.py` / `scripts/reachability.py`.

Note on staging: `.gitignore:150` ignores `/archive/`, so every file in this
bundle is either an already-tracked file moved with `git mv` or was added with
`git add -f` (this README). A plain `git add archive/` will NOT pick up new
files here — that is the existing rule, not an oversight.

References were searched repo-wide with `rg -F <name>` over code, tests,
scripts, `.github/`, and docs. "Only plan/archive" means the sole hits were
historical audit tables in `plan/UNIFIED_MASTER_PLAN.md` and
`plan/archive/CLEANUP_PLAN.md`, not live references.

## Files moved here

| Original path | Tracked? | References found | Action / reason |
|---|---|---|---|
| `usd-news-alert-cron-skill.md` (133 KB) | yes | only plan/archive (`MD_INVENTORY.md`); self-contained TIER 5 skill doc for an external USD-news cron, no code or test reference | moved to `usd-news-2026-10/` — separate project's skill, not part of the QNA runtime |
| `usd_preview_0327/` (`doc_final.md`, `s1.txt`–`s7.txt`) | yes | only plan/archive; plan table says "UNCLEAR relevance" | moved to `usd-news-2026-10/usd_preview_0327/` — sample output of that same external cron, dated 2026-10-05 |
| `usdnews_stamp.json` | yes | only plan/archive | moved to `usd-news-2026-10/` — run stamp (`2026-10-05 05:18`) of the same external cron; no repo reader |
| `scratchpad/check2.ps1`, `check_obsidian.ps1`, `mt5_check.py`, `phantom_out.txt`, `size.ps1`, `top.ps1`, `zip.ps1` | yes | none in code/scripts/tests; only historical docs | moved to `scratchpad/`; root `scratchpad/` keeps a `.gitkeep` (plan A9 acceptance: "empty except .gitkeep") |
| `.pytest_paper_mode.out` | yes | only plan/archive | moved to `pytest-logs/` — captured pytest stdout, regenerable (`pytest tests/test_paper_mode_gate.py`) |
| `.pytest_summary.txt` (47 KB) | yes | only plan/archive | moved to `pytest-logs/` — captured pytest summary |
| `pytest-full-output.txt` | yes | only plan/archive | moved to `pytest-logs/` — captured pytest stdout |
| `pytest-output.txt` | yes | only plan/archive | moved to `pytest-logs/` — captured pytest stdout |
| `pytest_out.txt` | yes | only plan/archive | moved to `pytest-logs/` — captured pytest stdout (UTF-16) |
| `pytest_output.txt` (0 B) | yes | only plan/archive | moved to `pytest-logs/` — empty placeholder |
| `unused` (untracked; ignored by `.gitignore` `/unused`) | no | written by `tests/test_self_improvement_orchestrator.py:78` (default `state_path="unused"`) | moved to `runtime-state/` — tuner state `{tune_attempts: {drifting: 1}, max_tune_attempts: 2}`; regenerated on the next test run; the ignore rule stays |

These captured logs are archived rather than deleted because they are unique
(no longer reproducible) output, even though they are regenerable in kind.

## Files deleted (no content to preserve)

| Path | Tracked? | Why deleted |
|---|---|---|
| `annual.txt` | yes | 0 bytes; only historical mentions in `docs/archive/STATE.md`, plan tables |
| `query` | yes | 5 bytes, content `sshd` — accidental shell redirect (`which sshd > query`) |
| `test_account_policy.py` | yes | 0 bytes; the real regression pin is `tests/test_account_policy.py`, cited from `quant_nanggroe/exchange/mt5_accounts.py:59` |
| `0<U+F022>` (`0` + private-use char, git-quoted `"0\357\200\242"`) | yes | 0 bytes; accidental filename, plan A10 lists it as "0? (accidental)" |

Deleted with `git rm`, so the removal is recoverable from history.

## Duplicate / second-copy check (`*.recovered`)

`hmm_detector.py` and `hmm_detector.py.recovered` from the work order do not
exist at the root (and no `*.recovered` file exists anywhere in the worktree:
`find . -name '*.recovered'` → empty). The real module is
`quant_nanggroe/engine/regime/hmm_detector.py`; there is no root copy to diff,
so no archive note is needed. Likewise `.probe_syms.txt`, `audit_trail.json`,
and the accidental `-p` directory were already absent.

## Deliberately kept

| Path | References found |
|---|---|
| `run_qna.sh` | `tests/test_launcher_consistency.py:179-187,286`, `scripts/reachability.py:73` (`ENTRY_SCRIPTS`), `scripts/repo_hygiene_gate.py:57` |
| `vault-sync-wrapper.bat` | plan root-file table: "Keep (ops script)" |
| `qna_journal_analysis.py` | `tests/test_journal_unresolved.py:584` (`test_analysis_script_does_not_open_a_hardcoded_path` reads its source); no `main()`/`__main__` so it stays outside the single-entrypoint rule |
| `STATUS_INDEX.md`, `LERS_RESEARCH_RESULT.md`, `P4_JOURNAL_VERDICT.md`, `TRADING_CAPITAL_VERDICT.md` | cited as Tier 4 / verdict registers from `docs/AUTHORITY.md`, `README.md`, `CANONICAL.md` |

## Not touched (out of scope)

`.pytest_cache/`, `__pycache__/`, `quant_nanggroe_ai.egg-info/`, `.qna_basetemp/`
are gitignored directories (or, for `.qna_basetemp/`, handled by a separate
archive move), so this pass left them alone.

No new `.gitignore` rules were needed: the only recurring root artefact
(`unused`) was already ignored, and no script or CI job writes the pytest log
filenames at the root (`rg "pytest_summary|pytest_out|pytest-output"` finds no
writer).
