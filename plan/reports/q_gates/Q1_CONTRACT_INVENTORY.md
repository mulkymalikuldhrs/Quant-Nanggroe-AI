# Q1_CONTRACT_INVENTORY.md — API, Config, and State Contracts

Generated: 2026-11-25 (read-only Q1 audit)

## Generated API contract

| Fact | Value |
|------|-------|
| Generator | `scripts/generate_openapi.py` |
| Output | `plan/reports/q_gates/Q1_OPENAPI.json` (312,262 bytes) |
| Title/version | `Quant Nanggroe Algorithmics`; package `8.2.0` |
| Paths | 193 |
| Component schemas | 65 |
| Path families | `/api/*` 190; `/health`, `/metrics`, `/config` |
| Security schemes in schema | **none declared**; auth is enforced by `AuthMiddleware` (`quant_nanggroe/api/middleware.py`) |

The export requires a non-default `QNAI_JWT_SECRET`; without it the app raises
`RuntimeError: REFUSING TO BOOT`. This audit used a throwaway test secret and
`QNA_KILL_SWITCH_STATE_FILE` under `/tmp`; no real credential or state was used.

## Money-path HTTP contracts

| Path | Risk |
|------|------|
| `POST /api/trading/order` | order submission |
| `GET /api/trading/positions`, `/orders`, `/accounts`, `/accounts/ledger` | exposure/account truth |
| `POST /api/trading/risk-check` | pre-trade risk |
| `DELETE /api/trading/order/{order_id}` | cancellation |
| `POST /api/brokers/{name}/order`, `/modify`, `/close/{ticket}` | broker adapter surface |
| `GET /api/brokers/{name}/account`, `/positions`, `/portfolio` | broker state |

`components.securitySchemes` is empty even though the runtime rejects
unauthenticated requests. Client generators therefore cannot infer auth. This is
a contract defect, not proof that auth is absent.

## State and configuration contracts

| Contract | Location | Observed state |
|----------|----------|----------------|
| Settings | `quant_nanggroe/config/settings.py:17` `Settings(BaseSettings)` | JWT secret field at `:166`; boot guard rejects unset/weak values |
| Permission ledger | `data/trading_permission.json` | `strategies` length 0; capital NO-GO |
| Kill-switch state | `data/kill_switch_state.json` | **absent**; `KillSwitch` defaults fail-closed |
| Daemon PID | `data/daemons/qna_daemon.pid` | runtime file; not present in this audit |
| Trade journal | `quant_nanggroe/data/qna_trade_journal.db` | 72 rows, 2 unresolved |
| Agentic DB | `data/agentic.db` | 11 tables |
| Strategy evaluation | `data/strategy_eval.db` | 70 `signal_outcomes` |
| Frontend | `dashboard/package.json` | Next.js surface; two lockfiles (see dependency map) |

## Contract gaps

1. OpenAPI has no `securitySchemes`; auth semantics are only in middleware code.
2. Permission ledger and journal have no schema version field visible at the file level; evolution depends on SQLAlchemy/application code.
3. The generated OpenAPI file is an audit artifact, not a CI-enforced contract; no drift check compares it against the checked-in spec.
4. `graphify-out/graph.json` is absent, so graph-derived contract discovery is unavailable.

## Gate evidence
- Gate: Q1
- Generated: 2026-11-25
- Commands: `python scripts/generate_openapi.py --output plan/reports/q_gates/Q1_OPENAPI.json` (isolated test env); `jq` path/schema counts
- Result: PASS
