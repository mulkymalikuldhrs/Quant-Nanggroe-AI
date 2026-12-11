# Dashboard gateway consolidation — 2026-12-02

## Change

`dashboard/src/proxy.ts` is the only `/api/*` gateway:

- rewrites non-local `/api/*` (and `/health`) to FastAPI at `QNA_API_URL`
  (default `http://127.0.0.1:8000`);
- translates a browser-supplied `X-QNA-Api-Key` into `Authorization: ApiKey …`;
- leaves seven local-probe handlers executable (`NextResponse.next()`):
  `qna-status`, `candle-monitor`, `cot-data`, `crypto-pulse`, `macro-pulse`,
  `news-scan`, `notifications`.

`next.config.ts` no longer declares `beforeFiles` rewrites. That block ran
before route handlers and silently bypassed `/api/qna-status`, so the dashboard
could not read kill-switch state. Routing now has one owner.

## Deleted

105 `dashboard/src/app/api/**/route.ts` handlers were deleted. Every one of
them was a fetch proxy whose destination equalled the incoming path; the
gateway performs the same rewrite centrally. None carried local state, and none
was importable by a page or test (the only test that reads a route source is
`guard-config-honesty.test.ts`, which reads the retained `qna-status` handler).

Manifest: the deletion set was generated as every `route.ts` whose first path
segment under `dashboard/src/app/api/` was not one of the seven local probes.
The seven retained files are:

```
candle-monitor/route.ts
cot-data/route.ts
crypto-pulse/route.ts
macro-pulse/route.ts
news-scan/route.ts
notifications/route.ts
qna-status/route.ts
```

## Kill-switch observability fix

`qna-status` previously resolved state from `process.cwd()`, which is
`dashboard/` under `next start`, so it looked for
`dashboard/data/kill_switch_state.json`. It also parsed only a top-level
`status`, while the persisted schema is v2 (`global.status`). Both faults made
the page report "unreadable" for a valid, inactive switch.

- Root resolution: `QNA_REPO_ROOT`, else the nearest ancestor containing
  `quant_nanggroe/`.
- Parsing: `dashboard/src/lib/kill-switch.ts` accepts v2 `global.status` and
  legacy top-level `status`; missing/corrupt/status-less is `active: null`,
  `state_file_readable: false` (unknown, never inactive).

## Verification (executed 2026-12-02)

- `npx vitest run src/lib/__tests__/kill-switch.test.ts` → 4 passed.
- `env -u QNA_LIVE_TRADING PYTHONPATH=. .venv/Scripts/python.exe -m pytest tests/test_dashboard_no_server_admin_key.py -q` → 3 passed.
- `npm run build` → success, TypeScript clean.
- Live matrix against `next start -p 3005` with FastAPI on `:8000`:

| Request | Dashboard | Direct backend | Meaning |
|---|---|---|---|
| `GET /api/autonomous/status` | 401 | 401 | rewritten to the same backend path |
| `GET /api/assistant/models` | 401 | 401 | rewritten, no 404 prefix error |
| `GET /api/vector/status` | 401 | 401 | rewritten |
| `GET /api/export/trades` | 401 | 401 | rewritten |
| `GET /api/auth/token` | 401 | 401 | rewritten |
| `GET /api/qna-status` | 200 | 401 | local handler executes |

`GET /api/qna-status` body after the fix:

```json
{"kill_switch":{"active":false,"state_file_readable":true,"file_path":"C:\\qna_main\\data\\kill_switch_state.json"},"guard_config":{"allowed_symbols":null,"blocked_symbols":[],"cooldown":60,"max_position_pct":0.25,"max_notional":null},"graph_queue":[],"last_ledger":""}
```

Credential translation was verified separately: `X-QNA-Api-Key: invalid`
produces `{"detail":"Missing Authorization header"}` when sent directly to the
backend but `{"detail":"Invalid API key"}` through the dashboard.

## Residual risk

- `qna-status` reads process environment for guard display. That is intentional
  (the guard reads the same environment) and was pinned by
  `guard-config-honesty.test.ts`.
- `graph_queue` and `last_ledger` currently return empty because
  `docs/graph.html` and `docs/DECISION_LEDGER.md` are absent at the expected
  root paths; the handler reports empty rather than fabricating entries.
