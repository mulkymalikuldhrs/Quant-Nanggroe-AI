# Q8_OBSERVABILITY.md — Observability, Alerting, and Runbooks

Generated: 2026-11-25

## Health endpoints

| Endpoint | Contract |
|----------|----------|
| `GET /health` | 200 only when `status == "healthy"`; otherwise 503. Reports `kill_switch_active`, `trading_permission_reason`, `execution_backend`, `journal`, `prop_rules`. Fails closed on unreadable kill-switch state (`STATE_FILE_UNREADABLE`). |
| `GET /metrics` (app) | Prometheus text: `qnai_http_requests_total`, `qnai_http_request_duration_seconds` |
| `GET /api/monitor/health` | daemon `state.json` + **live PID check** (not just PID-file existence) |
| `GET /api/monitor/metrics` | last line of `metrics.jsonl` |
| `GET /api/readiness` | capital readiness score, read-only |

`/health` is honest about the important distinction:

```
kill active                  → degraded
no admitted strategy         → halted_no_validated_edge
execution backend unavailable→ degraded
else                         → healthy
```

A halted system returns 503, not 200 with a JSON warning.

## Logging

- `logs/guardian.log`, `logs/live-engine.log` present.
- Structured `extra={...}` logging in the API; global exception handler logs
  method, path, error type, and message.
- No central log aggregation, no documented retention, no log-rotation policy
  found in the repo.
- No correlation ID propagated from HTTP request to execution audit.

## Metrics gaps

Current Prometheus surface is **transport-only**:

- no `orders_submitted_total`, `orders_refused_total{reason}`, `fills_total`;
- no kill-switch state gauge;
- no permission-ledger gauge;
- no journal unresolved gauge;
- no walk-forward run metrics.

Consequence: the four facts an operator most needs (orders attempted, refused
by which gate, halt state, unresolved trades) are only visible via `/health`
snapshot or SQL, not time series.

## Alerting

- `KillSwitchConfig.notify_on_activation=True`,
  `notification_channels=["log", "api"]` — no email, SMS, or pager.
- Telegram alerts exist in `engine/agentic/autonomous.py` for trade execution,
  guarded against fake "TRADE EXECUTED" messages, but credentials are absent in
  this environment and delivery was not tested.
- No on-call rotation, escalation policy, or alert acknowledgement record.
- Weekly maintenance (`docs/runbooks/weekly-maintenance.md`) is the only
  scheduled operator report; it fails closed on any check.

## Runbooks

| Runbook | Covered | Drift found |
|---------|---------|-------------|
| `docs/runbooks/incident-kill-switch.md` | levels, flatten, reset, rollback | `curl /risk/kill-switch` is **not a route** (real: `/api/agents/kill-switch/status`); imports `quant_nanggroe.brokers.mt5_bridge`, which **does not exist** |
| `docs/runbooks/journal-recovery.md` | missing/corrupt journal, backfill | DB path `data/qna_trade_journal.db`; real path is `quant_nanggroe/data/qna_trade_journal.db`; same missing `brokers.mt5_bridge` import |
| `docs/runbooks/deploy.md` | deploy steps | not executed in this audit |
| `docs/runbooks/weekly-maintenance.md` | scheduled checks | coherent; `verify_truth --check` currently fails, so weekly signal is red |

A runbook with commands that cannot run is worse than no runbook: during an
incident it burns the operator's time on `ModuleNotFoundError`. These two
runbooks require correction before they are relied on.

### Correction — 2026-11-26

All three drifted runbooks were corrected and backed up under
`plan/reports/backups/q8_runbooks_2026-11-26/`:

| Runbook | Correction |
|---------|------------|
| `incident-kill-switch.md` | Uses `/api/agents/kill-switch/status`; uses `KillSwitch.status()` / `flatten_state()`; routes flatten through `/api/scheduler/retry-flatten` and the sanctioned `ExecutionManager`; forbids raw `mt5.order_send`; documents `positions_open=null` as UNKNOWN. |
| `journal-recovery.md` | Uses `quant_nanggroe/data/qna_trade_journal.db` via `journal_sync.JOURNAL_DB`; drops the nonexistent `MT5Bridge`; removes the unsupported Alembic step; adds backup-before-write and unresolved-vs-zero guidance. |
| `deploy.md` | Uses `quant_nanggroe.exchange.mt5_broker.MT5Broker` import check; removes `|| true` from the image pull; separates liveness from capital readiness; records Docker/Poetry gaps. |

Verification: the kill-switch status snippet returned
`current_level=none, flatten.positions_open=null`; the journal query resolved
`quant_nanggroe/data/qna_trade_journal.db` with 72 trades and 51 unresolved.
Deploy remains unexecuted because Docker is absent.

## Observability verdict

- **Sufficient to detect a halt**: `/health` fail-closed + kill-switch file.
- **Insufficient to diagnose an order refusal historically**: no refusal
  counters; audit JSONL exists but is not exposed as metrics.
- **Insufficient for unattended operation**: no pager, no retention policy, no
  correlation IDs.
- **Runbooks partially stale** as of 2026-11-25; the three drifted runbooks
  were corrected on 2026-11-26 (see correction above). Deploy remains
  unexecuted.

These are operational findings, not blockers to the audit gate.

## Gate evidence
- Gate: Q8
- Generated: 2026-11-25
- Commands: `rg -n "def health|/metrics" quant_nanggroe/api`; `ls docs/runbooks`; route and import cross-checks
- Result: PASS
