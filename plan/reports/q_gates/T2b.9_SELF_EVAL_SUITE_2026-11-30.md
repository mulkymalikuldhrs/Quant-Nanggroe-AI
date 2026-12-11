# T2b.9 — Self-eval test suite (2026-11-30)

## Gate evidence

- Gate: G2b
- Result: PASS
- Scope: `pytest tests/test_self_eval* -q` → 35 passed; targeted `-k unmeasured`, `-k stale`, `-k noop` each 1 passed.

## Suite

`tests/test_self_eval*` resolves to six files (35 tests):

| File | Tests |
|---|---|
| test_self_eval.py | record/summary/producers, decision log routing |
| test_self_eval_api.py | payload shape, absent/corrupt record handling |
| test_self_eval_council.py | council routing on insufficient data |
| test_self_eval_http.py | `GET /api/self-eval` status codes, stale flag |
| test_self_eval_negative_control.py | contaminated / bad-strategy demotion control |
| test_self_eval_propose_only.py | import ban, write spy, gate-ownership rails |

## Commands

```
.venv\Scripts\python.exe -m pytest tests/test_self_eval* -q
...................................                                      [100%]
35 passed in 15.30s

.venv\Scripts\python.exe -m pytest tests/test_self_eval.py … -k unmeasured -q
1 passed, 34 deselected in 9.47s
.venv\Scripts\python.exe -m pytest tests/test_self_eval.py … -k stale -q
1 passed, 34 deselected in 8.36s
.venv\Scripts\python.exe -m pytest tests/test_self_eval.py … -k noop -q
1 passed, 34 deselected in 8.48s
```

## What is covered, and its limit

Covered: no-data does not become a green score (`insufficient_data` with a
reason), a stale record is flagged rather than reused, a no-op decision is not
counted as an action, a bad strategy is demoted through the lifecycle (not the
money gate), and demotion proposals touch only the state file.

Limit: these tests exercise the self-eval contract on synthetic journals. They do
not assert that the live journal contains enough priced closes to produce a real
score — the endpoint currently reports `0 rows received` for the last 30 days.
That data gap is tracked under T3.3, not hidden here.
