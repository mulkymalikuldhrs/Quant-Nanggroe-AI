# Q5_CONTRACTS.md — API and Event Contracts

Generated: 2026-11-25

## Schema artifact

`plan/reports/q_gates/Q5_OPENAPI.json` — generated from the live app with a
throwaway test JWT secret and an isolated kill-switch path:

```
QNAI_JWT_SECRET=qna-gate-only-secret-2026-11-25-not-for-production \
QNA_KILL_SWITCH_STATE_FILE=/tmp/qna_q1_ks.json QNA_SCHEDULER_ENABLED=0 \
python scripts/generate_openapi.py --output plan/reports/q_gates/Q5_OPENAPI.json
→ OpenAPI schema written ... (193 paths), exit 0
```

| Property | Value |
|----------|-------|
| OpenAPI | 3.1.0 |
| Title | Quant Nanggroe Algorithmics |
| Paths | 193 |
| Schemas | 65 |
| Tags | 0 |
| `components.securitySchemes` | **absent** |

## Authentication contract

Enforced by `quant_nanggroe/api/middleware.py::AuthMiddleware`:

- `Authorization: Bearer <jwt>` or `Authorization: ApiKey <key>` on every
  `/api/*` route.
- Missing/invalid → 401. Unsupported scheme → 401.
- Public bypass: `/health`, `/metrics`, `/docs`, `/redoc`, `/openapi.json`,
  `/favicon.ico`.
- Boot guard: app refuses to start with unset/known-default `QNAI_JWT_SECRET`
  (`app.py:216-223`).
- Role gate: `require_role()` defaults to `UserRole.TRADER`; missing role → 403.
  Kill-switch activate/reset additionally require `UserRole.ADMIN`.

**Contract defect:** the generated OpenAPI advertises no security scheme, so a
client generated from it cannot know that `/api/*` needs a bearer token. The
middleware is the source of truth; the schema is not. Add
`components.securitySchemes` before treating this as a client contract.

## Money-path endpoints

| Method | Path | Role | Reaches broker? |
|--------|------|------|-----------------|
| POST | `/api/trading/order` | TRADER+ | via `ExecutionManager.execute_order` |
| POST | `/api/brokers/{name}/order` | TRADER+ | via `ExecutionManager.execute_order` |
| POST | `/api/trading/cycle` | TRADER+ | via execution manager |
| POST | `/api/autonomous/start` | authenticated | starts loop, not a direct order |
| POST | `/api/agents/kill-switch/activate` | ADMIN | no broker; halt only |
| POST | `/api/agents/kill-switch/reset` | ADMIN + `CONFIRM`/approval | no broker; halt state |

The broker route rejects a null `price` for market orders because exposure
cannot be measured without it (fail-closed). Both order routes funnel through
`ExecutionManager.execute_order`; the guard order is documented in
`Q2_GATEWAY_PROOF.md`.

## Event contracts

| Event | Carrier | Contract |
|-------|---------|----------|
| Order attempt/refusal/fill | `data/execution_audit.jsonl` | append-only JSONL; refusal reason read back by `_refusal_reason` |
| Kill-switch transition | `data/kill_switch_state.json` (path overridable) | shared file, level 1/2/3; level 3 requires approval |
| Admission | `data/trading_permission.json` | per-strategy `pbo`, `deflated_sharpe_ratio`, `trade_list_hash` |
| Trade ledger | SQLite `quant_nanggroe/data/qna_trade_journal.db` | 72 rows, schema drift documented in Q3 |
| Signal outcome | SQLite `data/strategy_eval.db` | 70 rows; no `strategy_stats` |
| Agent task | SQLite `data/agentic.db` | agents/tasks/knowledge |

No message bus exists; all cross-process state is file- or SQLite-mediated.

## Versioning gaps

- No API version prefix (`/api`, not `/api/v1`).
- No deprecation policy.
- No schema hash pinned in CI; the OpenAPI artifact is generated on demand.
- No contract tests comparing the generated schema to a stored golden file.

## Gate evidence
- Gate: Q5
- Generated: 2026-11-25
- Commands: `python scripts/generate_openapi.py --output plan/reports/q_gates/Q5_OPENAPI.json` (exit 0); `jq` summary (193 paths, 65 schemas, 0 security schemes)
- Result: PASS
