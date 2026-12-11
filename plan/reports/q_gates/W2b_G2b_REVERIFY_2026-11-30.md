# W2b / G2b re-verification (2026-11-30)

## Gate evidence

- Gate: G2b
- Result: PASS
- Scope: T2b.1, T2b.2, T2b.5, T2b.6 re-run against the current checkout; T2b.3, T2b.4, T2b.7, T2b.8, T2b.9 verified in their own dated reports. Two acceptance commands were dead paths (remapped, see §Remaps).

## Re-verified tasks

| Task | Acceptance run now | Result |
|---|---|---|
| T2b.1 Evaluation contract store | `sqlite3 data/strategy_eval.db` → `['signal_outcomes','sqlite_sequence','strategy_stats']` | PASS (exit 0) |
| T2b.2 Closed-trade feedback | `pytest tests/test_pipeline_closed_trade_evidence.py -q` | 3 passed |
| T2b.5 Persisted cadence + decision log | `scripts/self_eval_idempotence_check.py` | `SELF-EVAL IDEMPOTENCE: PASS`, exit 0 |
| T2b.6 Meta-evaluation negative control | `pytest tests/test_self_eval_negative_control.py -q` | 4 passed |
| T2b.3 Demotion enforced | `pytest tests/test_demotion.py -q` | 6 passed |
| T2b.4 Evolver real-only | `pytest tests/test_evolver_real_only.py -q` | 7 passed |
| T2b.7 Self-eval observability | `GET /api/self-eval` → 200; `pytest tests/test_self_eval_http.py tests/test_self_eval_api.py -q` | 9 passed |
| T2b.8 Propose-only rails | `pytest tests/test_self_eval_propose_only.py -q`; greps = 0/0 | 4 passed |
| T2b.9 Self-eval suite | `pytest tests/test_self_eval* -q` | 35 passed |

## Remaps (dead checklist paths)

1. **T2b.1** — the checklist opened `data/strategy_eval.json`; the evaluator
   persists to SQLite `data/strategy_eval.db` (`strategy_stats`,
   `signal_outcomes`). No JSON file ever existed. Acceptance now queries the
   actual store. `signal_outcomes` currently holds 70 rows; `strategy_stats`
   holds 0, so no strategy has enough recorded outcomes for a stats rollup.
2. **T2b.2** — `tests/test_self_eval_loop.py` does not exist. Closed-trade
   feedback is wired at `journal_sync.py:1154/1180` and `evaluate_strategy`
   (`:1265`), covered by `tests/test_pipeline_closed_trade_evidence.py`.

## Limits

- `data/strategy_eval.db` is a working artifact; its 70 signal outcomes are not
  an admission sample. No strategy promotion follows from this gate.
- The prior `LEGACY_RE-EVIDENCE_2026-11-29.md` citations were replaced by these
  measured runs for T2b.1/T2b.2/T2b.6; that legacy report remains historical
  context only.
