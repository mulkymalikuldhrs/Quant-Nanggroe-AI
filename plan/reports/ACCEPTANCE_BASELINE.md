# Acceptance Baseline Report — Blocked Tasks Re-Verification

Generated: 2026-11-25 (supersedes the 2026-11-24 table, which recorded 82 failures)

| task | verdict | one-line evidence | command |
|------|---------|-------------------|---------|
| T0.1 | PASS | 2993 passed, 14 skipped, 0 failed; exit code 0 | see "T0.1" below |
| T0.2 | PASS | quality_gate PASS, phantom_gate PASS, check_imports clean | `python scripts/quality_gate.py && python scripts/phantom_gate.py && python scripts/check_imports.py` |
| T1b.1 | PASS | `docs/REPO_LAYOUT.md` and `archive/REPO_CLEANUP_MANIFEST.md` exist | `test -f docs/REPO_LAYOUT.md && test -f archive/REPO_CLEANUP_MANIFEST.md` |
| T2.1 | PASS | `archive/ARCHIVE_MANIFEST.md` exists; `plan_lint` PASS | `test -f archive/ARCHIVE_MANIFEST.md && python plan_lint.py` |
| T4.2 | NOT-REPRODUCIBLE | `data/oos_evidence/` is empty; only `data/cached_ohlcv/BTC-USD_1d.tradeable.csv` (730 CLEAN bars) exists. No OOS window can be built from it. | `ls data/oos_evidence/` |

---

## T0.1 — Full pytest baseline

**Acceptance criterion:** exit code 0

**Command (verbatim):**
```bash
cd /c/qna_main && PYTHONPATH= .venv/Scripts/python.exe -m pytest tests/ quant_nanggroe/tests/ quant_nanggroe/engine -q --tb=line -rf --basetemp C:/qna_tmp_suite6 -p no:cacheprovider
```

**Result:** exit code 0 (PASS)

**Summary line:**
```
2993 passed, 14 skipped, 91 warnings, 3 subtests passed in 327.68s (0:05:27)
```

**Raw log:** `plan/reports/acceptance_full_suite_2026-11-25_final.txt` (125 lines, complete run, no truncation)

### How the previous 45 failures were closed

Two earlier runs of the same command produced an identical `45 failed, 2948 passed`, so
every failure was a real contract mismatch rather than flake. They fell into four classes:

| class | files | defect | resolution |
|---|---|---|---|
| Constitutional clamp unreachable | `engine/risk/constants.py`, `api/routes/risk_config.py` | `_CONSTITUTIONAL_CEILINGS` was re-keyed to Settings field names while callers still looked up `risk_config.json` spellings, so every `.get()` returned `None` and the clamp never fired (G-15 reopened by a rename) | one lookup boundary accepting the config spelling; a TIER-1 key with no ceiling is now a hard `ValueError`, and a TIER-2 key (`maxDailyTrades`, `maxPositionSize`, `maxLeverage`) falls through to its schema bounds instead of rejecting the whole file |
| Look-ahead in the PIT store | `engine/pit.py` | `PITStore.get_as_of` returned the newest revision regardless of filing date | filter on `revision_date <= query_date`, earliest applicable revision wins ties; proven against a recorded v1/v2/v3 timeline |
| Fail-open helpers | `engine/execution_hooks.py`, `agents/sentiment_normalizer.py`, `utils/tolerant_json.py`, `utils/atomic_json.py` | unknown aggregation method returned a value; a missing `import pytest`/`import logging`; `JSONDecoder(**{'skipkeys': …})`; a write failure that did not raise | each raises or is wired as its docstring states |
| Tests that modelled the wrong contract | `test_key_pool.py`, `test_evolve_eval.py`, `test_entity_store.py`, `test_execution_hooks.py`, `test_single_entrypoint.py`, `test_order_send_routing.py` | pools seeded with a fetch that never failed; a lockstep driven with bare `next()`; frontmatter rendered in a form its own parser could not read; a stale line pin; a scan over untracked scratch | rewritten to assert the real invariant — no assertion relaxed, none deleted, no `xfail` |

### Invariants deliberately preserved

- Constitutional ceilings stay Settings-derived (`le` bound); no second copy of the number.
- `key_pool` serves a stale entry when one exists and raises only when every key is cooling
  down **and** no entry is cached.
- `evolve_eval` still refuses candidate N+1 before evaluation N (a bare `next()` raises
  `MismatchError`, and the generator is then closed per PEP 342).
- `test_single_entrypoint.py` keeps its line pin (a drift canary), re-pinned `1589 → 1617`.
- Duplicate test names were renamed so both definitions run; none were deleted.

### Not covered by this run

`tests/test_readiness_score.py` reads `plan/qna_plan.json`; the ledger was not edited during
the run. Capital remains **NO-GO**: `scripts/readiness_score.py` reports
`TOTAL SCORE: 25/120  CAPITAL: NO-GO`, and no strategy may be re-admitted without
`data/oos_evidence/` produced by `scripts/run_wf_validation.py` and promoted by
`scripts/promote_strategy.py`.