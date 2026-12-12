# W2B Re-verify — Journal Source, PnL Units, Attribution (2026-11-27)

Scope: T3.1–T3.6. Evidence is a real pytest run plus direct SQL against the live journal.

## Gate evidence

- Gate: G3
- Result: PASS
- Command: `flock .tmp_qna_pytest.lock env PYTHONPATH= QNA_LIVE_TRADING=0 QNA_MT5_LIVE=0 QNA_SCHEDULER_ENABLED=0 .venv/Scripts/python.exe -m pytest --basetemp=<tmp> tests/test_close_path_outcome.py tests/test_strategy_attribution.py tests/test_journal_single_source.py tests/test_journal_unresolved.py tests/test_journal_stats_denominator.py tests/test_journal_row_identity.py tests/test_journal_evidence_predicates.py quant_nanggroe/tests/test_journal_sync.py -q`
- Exit code: 0
- Output: `88 passed in 19.01s`

## Coverage per task

| Task | Test evidence | Result |
|------|---------------|--------|
| T3.1 journal source column | `quant_nanggroe/tests/test_journal_sync.py`, `tests/test_journal_row_identity.py` | 88-passed set includes both |
| T3.2 PnL units per source | `tests/test_journal_stats_denominator.py`, `tests/test_journal_evidence_predicates.py` | included |
| T3.3 unresolved PnL is NULL | `tests/test_close_path_outcome.py` + SQL below | pass |
| T3.4 strategy attribution | `tests/test_strategy_attribution.py` | included |
| T3.5 single-source store | `tests/test_journal_single_source.py` | included |
| T3.6 stats split by source | `quant_nanggroe/tests/test_journal_sync.py` | included |

## Journal facts at measurement time

Command: `.venv/Scripts/python.exe -c "import sqlite3; c=sqlite3.connect('quant_nanggroe/data/qna_trade_journal.db'); ..."`

| Query | Result |
|-------|--------|
| `select count(*) from trades` | 145 |
| `outcome='unresolved'` | 2 |
| unresolved rows with non-null, non-zero `pnl` | **0** |

The 145 rows are live-labelled but carry `account_login=0` and no broker ticket; they are not attributable performance and are never cited as such.

Note: the task ledger named `tests/test_journal_source.py` and `tests/test_stats_source.py`; neither exists in this tree. The equivalent assertions live in the files above (verified with `ls tests` and `grep`), so the acceptance is exercised by real tests rather than the stale filenames.