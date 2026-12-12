# T2b.7 — Self-eval observability (2026-11-30)

## Gate evidence

- Gate: G2b
- Result: PASS
- Scope: `GET /api/self-eval` serves the latest record verbatim (observed 200); the dashboard status page consumes it. `pytest tests/test_self_eval_http.py tests/test_self_eval_api.py -q` → 9 passed.

## Endpoint

`quant_nanggroe/api/routes/self_eval.py:50` — `@router.get("/self-eval")` mounted
at `/api`. A route-only TestClient probe returned:

```
status 200
{'state': 'insufficient_data', 'usable': False, 'stale': False,
 'reason': 'no closed trades with a measured PnL and a timestamp in the last 30 days (0 rows received)',
 'window_days': 30, 'min_samples': 10, ...}
```

The endpoint reports the honest state — `insufficient_data`, with a reason —
rather than fabricating a score or a 500. That state is itself the signal: the
journal has no recent priced closes (see T3.3 for the cohort accounting).

## Dashboard

`dashboard/src/app/qna-status/page.tsx:181` fetches `/api/self-eval` with
`cache: "no-store"`, separate from the main status load, so a self-eval backend
failure cannot blank the status page (`:176`). The panel renders whatever the
endpoint reports, including `usable: false`.

## Tests

```
.venv\Scripts\python.exe -m pytest tests/test_self_eval_http.py tests/test_self_eval_api.py -q
.........                                                                [100%]
9 passed in 8.34s
```

Coverage includes: record absent → explicit reason, corrupt record → 500 with a
reason not a traceback, stale record → `stale: true`, and the API payload
matching the analytics `api_payload()` shape.
