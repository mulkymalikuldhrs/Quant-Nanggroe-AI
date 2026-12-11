# Categorized logging

Implementation of `plan/UNIFIED_MASTER_PLAN.md` §51. Every surface writes to
one deterministic tree:

```text
logs/<category>/<status>/<YYYY-MM-DD>.log
logs/ui/button/OK/2026-12-04.log
logs/backend/strategies/ERROR/2026-12-04.log
```

- `category`: lowercase slash path, segments `[a-z0-9][a-z0-9_-]*`.
- `status`: `OK`, `ERROR`, `WARN`, `INFO`, or `DEBUG`.
- dates are UTC.

Both outcomes are required for an operation that can fail: an error branch
must have an `OK` branch.

## Implementation map

| Surface | Entry point | Writes |
|---|---|---|
| Python process boot | `qna.py` calls `configure_logging()` | Installs one root `CategoryRouterHandler` |
| Python modules | `quant_nanggroe.observability.get_logger(category)` | Explicit category/status via `CategorizedLogger` |
| Existing stdlib loggers | `logging.getLogger(__name__)` | Mapped to `backend/<module path>` by `category_from_logger` |
| FastAPI requests | `categorized_logging_middleware` in `quant_nanggroe/api/app.py` | `backend/api/<feature>` with status from the response code |
| Dashboard browser | `dashboard/src/components/observability/` → `logClientEvent` | POST `/api/logs` |
| Dashboard server | `dashboard/src/lib/categorized-logger.server.ts` | Validates, redacts, appends to the same tree |
| Dashboard export | `dashboard/src/app/api/logs/export/route.ts` | Runs `qna.py --logs export --date <today>` |
| CLI | `qna.py --logs …` | Lists, exports, cleans, or follows the tree |

`logs/` is resolved from the repository root unless `QNA_LOG_DIR` overrides it.
The dashboard route resolves the same root and must not introduce a second
location.

## Line format

```text
2026-12-04T09:31:39.123+00:00 [OK] ui/button {"label":"Run backtest"}
```

Shape: `<UTC ISO-8601 timestamp> [STATUS] <category> <event> <fields-json>`.
Fields are optional. Python serializes them with sorted keys and `default=str`;
the dashboard serializes the validated object. Treat field order as
non-contractual and parse the JSON object, not a column position.

A Python exception record appends the formatted traceback on following lines.
A multi-line record still belongs to one event; consumers that split on
newlines must tolerate continuation lines.

## Configuration

| Variable | Default | Effect |
|---|---|---|
| `QNA_LOG_DIR` | `<repo>/logs` | Root of the category/status tree |
| `QNA_LOG_RETENTION_DAYS` | `30` | Cleanup window; values below 1 are rejected |
| `QNA_LOG_DAILY_EXPORT` | `1` | Set `0` to skip the previous-day archive at boot |
| `QNA_LOG_EXPORT_ON_TIMEOUT` | `1` | Set `0` to skip exports triggered by `log.timeout()` |
| `QNA_LOG_LEVEL` | `INFO` | Threshold applied by `CategorizedLogger` (`DEBUG` enables debug records) |
| `QNA_LOG_DISABLE` | unset | Set `1` to skip installing the FastAPI request middleware (tests/isolation) |
| `QNA_PYTHON` | repo `.venv` python, else `python` | Interpreter used by the dashboard export route |

## Use

```python
from quant_nanggroe.observability import get_logger

log = get_logger("backend/strategies")
log.ok("signal_emitted", strategy="momentum", symbol="BTCUSD")
log.error("signal_failed", strategy="momentum", reason="missing_bars")
log.timeout("provider_call", 30.0, provider="mt5x")
```

Existing `logging.getLogger(__name__)` calls are captured automatically and
mapped to `backend/<module path>`. Explicit categories win.

`qna.py` installs the router once at boot. A log-sink failure prints to stderr
and never changes order, risk, or permission control flow.

## Dashboard (Next.js / Electron)

The root layout installs one `ObservabilityProvider`, so every page and control
is covered without per-page wiring:

| Surface | Category | Status |
|---|---|---|
| Route view | `ui/page` | `OK` |
| Render failure | `ui/page` | `ERROR` |
| Any button/role=button click | `ui/button` | `OK` |
| Window error / unhandled rejection | `ui/error` | `ERROR` |
| API call under 30 s | `ui/request` | `OK` or `ERROR` |
| API call still pending at 30 s | `ui/request` | `ERROR` + export |

Browser events POST to `/api/logs`; the route validates the category, redacts,
and appends to the same `logs/` tree. `GET /api/logs` is different: the Next
route proxies it to the FastAPI reader, so the dashboard and the Telegram
bridge share one tail implementation. `/api/logs/export` invokes
`qna.py --logs export --date <today>` locally for timeout evidence and stays
excluded from the FastAPI proxy.

### `POST /api/logs` contract (local sink)

Request:

```json
{"category":"ui/button","status":"OK","event":"run_backtest_click","fields":{"label":"Run"}}
```

- `category`, `status`, and `event` are required strings; `fields` must be an
  object when present (arrays and scalars are discarded).
- `event` is non-empty and at most 500 characters.
- Invalid JSON, unsafe category segments, unknown statuses, and event-length
  violations return `400`; the file is not written.
- Success returns `200 {"ok":true,"file":"ui/button/OK/2026-12-04.log"}`.
- A disk/write failure returns `500 {"error":"log write failed"}`. The browser
  logger is fire-and-forget and never throws into the UI path.

### `GET /api/logs` contract (FastAPI reader)

- Query: `limit` (1–1000, default 200), `category` (slash path), `status`.
- The reader walks newest files first, stops at `limit`, and reports
  `{lines, files, limit, truncated, source:"categorized"}`.
- Lines are parsed into `{ts, level, category, message, raw}`; an unparseable
  line is preserved as `raw` rather than dropped.
- A category escaping the log root returns `400` (`LogCategoryError`); a
  missing category directory returns an empty list, not a 404.
- The dashboard `GET /api/logs` forwards `authorization` or `x-qna-api-key`
  and returns `502 {"lines":[]}` when the backend is unreachable.

### `/api/logs/export` contract

- Takes no body. Exports the current UTC date.
- Success returns `200 {"ok":true,"archive":"<path>"}`.
- Requests are throttled per log-root/day for 300 seconds and return
  `200 {"ok":true,"throttled":true}` without writing another archive.
- Failure returns `500 {"ok":false,"error":"export failed: …"}` and clears the
  throttle so an immediate retry is allowed.
- The child process has a 60-second timeout.

The FastAPI app logs every request from an outermost middleware as
`backend/api/<feature>/OK|ERROR|WARN`, including auth rejections and 5xx.
Dynamic path segments are dropped (for example
`/api/accounts/123/positions` logs as `backend/api/accounts/positions`).

## Coverage gate

```powershell
.venv/Scripts/python.exe scripts/log_coverage.py
```

Any module that assigns `log = get_logger(...)` must call both `log.ok(...)`
and `log.error(...)`/`log.timeout(...)`. The gate exits 1 otherwise;
`tests/fixtures/log_coverage_missing_ok.py` is the negative control.

## CLI

```powershell
qna --logs list
qna --logs export --date 2026-12-04
qna --logs export --category backend/strategies --since 2026-12-01
qna --logs cleanup --retention-days 30
qna --logs --follow
qna --logs --follow --category backend/strategies --status ERROR
qna --logs --follow --once
```

- `export` writes `logs/exports/qna-logs-<filter>-<timestamp>.tar.gz`.
- `--out` is accepted only under `logs/exports`.
- `--follow` is read-only, does not boot the API, and exits 0 on Ctrl+C.
- `--once` prints a snapshot and exits, useful for tests and incident review.
- At boot the previous UTC day is archived once as
  `logs/exports/qna-logs-daily-<YYYY-MM-DD>.tar.gz` when it has logs.
  `QNA_LOG_DAILY_EXPORT=0` disables it.

## Retention

Default 30 days (`QNA_LOG_RETENTION_DAYS`). Cleanup runs at boot and at most
once per UTC day. It deletes only dated `*.log` files under `QNA_LOG_DIR`;
symlinks, `exports/`, non-log files, and anything outside the root are left
alone.

## Redaction

Python records pass through `quant_nanggroe.core.pii_redaction.redact_pii`
before they reach disk. Dashboard records are redacted by
`dashboard/src/lib/categorized-logger.ts`; the server route is the final writer
and does not accept an already-formatted line from the browser. API keys,
JWTs, e-mail addresses, cards, IPs, and phone numbers become `[REDACTED_*]` on
both paths.

Redaction is pattern-based. It reduces accidental leakage; it is not a licence
to log raw credentials, full request bodies, or account identifiers. A secret
must never be passed to a logger in the first place.

## Timeout export

`log.timeout()` writes an `ERROR` record and, when
`QNA_LOG_EXPORT_ON_TIMEOUT=1` (default), exports the current UTC day once per
category per five minutes. Repeated timeouts do not create one archive per
event.

## Tests and negative controls

Measured 2026-12-04 on the logging commit:

```powershell
.venv/Scripts/python.exe -m pytest tests/test_categorized_logging.py tests/test_api_logging.py tests/test_log_coverage.py -q -p no:cacheprovider
# 18 passed

cd dashboard
npx vitest run src/lib/__tests__/categorized-logger.test.ts
# 6 passed
```

The Python suite proves path traversal is rejected, retention leaves an outside
file untouched, an export cannot escape `logs/exports`, follow exits 0 with no
match, a fake API key/e-mail is redacted before disk, FastAPI writes `OK` and
`WARN` files with the mapped category, and the coverage gate accepts a complete
module while rejecting `tests/fixtures/log_coverage_missing_ok.py`.

## Operator checks

```powershell
# Is anything being written?
qna --logs list

# Snapshot errors without starting the API
qna --logs --follow --once --status ERROR

# What shipped for a day?
qna --logs export --date 2026-12-04

# Is the tree healthy?
.venv/Scripts/python.exe scripts/log_coverage.py
```

| Symptom | Check |
|---|---|
| `list` is empty | `QNA_LOG_DIR`, current repository root, and whether the process called `configure_logging()` |
| Dashboard POST returns `400` | Category segments must be lowercase and safe; status must be one of the five; event ≤ 500 chars |
| No API request logs | `QNA_LOG_DISABLE=1`, or the app was not created through `create_app()` |
| No daily archive | The previous UTC day had no logs, `QNA_LOG_DAILY_EXPORT=0`, or the archive already exists |
| Export says no files | The filter selected nothing; exports never invent empty archives |
| Log file missing after a crash | Writes are synchronous; there is no in-memory buffer to flush. A failed disk write prints to stderr |

## Known limits

- One file per category/status/day and **no intra-day rotation**. A very chatty
  category produces a large single file until retention removes it.
- Retention is keyed to the `YYYY-MM-DD` filename, not file mtime. A copied or
  future-dated filename is not cleaned by age.
- Python writes are synchronous and unbuffered with respect to the caller. A
  slow or full disk can add latency; the handler reports and continues rather
  than failing the operation.
- There is no cross-process lock or ordering guarantee. Use the timestamp to
  order records from concurrent processes.
- The tree stores text, not structured events. Downstream tooling that needs
  reliable fields must parse the trailing JSON object and tolerate traceback
  continuation lines.

## Safety

Logging opens no trading gate. It does not write to `paper_state/`, bypass the
execution gateway, or replace the evidence ledger. Capital remains **NO-GO**.
