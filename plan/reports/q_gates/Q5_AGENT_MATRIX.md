# Q5_AGENT_MATRIX.md — Agent Permission Matrix

Generated: 2026-11-25

There are **two unrelated agent systems**. Conflating them is a security
mistake, so they are listed separately.

## A. Trading agents (`quant_nanggroe/agents/registry.py`, 9 roles)

| Agent | Tools | Order authority | Halt authority | Can edit permission ledger | Enforcement |
|-------|-------|-----------------|----------------|----------------------------|-------------|
| `trader` | `place_order`, `get_position`, `get_portfolio` | **intended**, but `ProductionExecutionManager` has no `execute_order`; call raises → no fill | no | no | broken path = fail-closed |
| `execution` | `submit_order`, `cancel_order`, `get_fills`, `kelly_lot_size` | `submit_order` → `ExecutionManager.execute_order` (full guard pipeline) | no | no | gateway enforced |
| `risk` | VaR/CVaR/drawdown/kelly/**`kill_switch`** | no | **activate** yes; **reset** calls `ks.reset()` with no confirmation → `STILL_ACTIVE` | no | Level 3 requires human approval; reset fails closed |
| `portfolio` | optimize/allocation/rebalance | no | no | no | advisory |
| `strategist` | indicators/backtest/evaluate | no | no | no | research |
| `researcher` | web/SEC/news/data | no | no | no | read-only |
| `macro` | macro data/regime/correlations/fedwatch | no | no | no | read-only |
| `forex` | forex data/carry/central bank | no | no | no | read-only |
| `crypto` | on-chain/DEX/contract risk | no | no | no | read-only |

Rules:

- No trading agent has a tool that writes `data/trading_permission.json`,
  `data/kill_switch_state.json` directly, risk limits, or capital.
- `execution.submit_order` cannot bypass the gateway; the gateway runs request
  type → broker capability → kill switch → permission → size.
- `trader.place_order` is currently a dead path (attribute error), not a
  bypass. It must be fixed to call `ExecutionManager`, never the broker.
- The risk agent constructs a private `KillSwitch()`; even though reset fails
  for lack of confirmation, a shared-state instance is the only authoritative
  one.

## B. Platform/dev agents (`data/agentic.db`, 9 rows)

These are database records, not callable agents. No code path in
`quant_nanggroe/` resolves `cybershell`, `prompt_master`, etc.; only
`database/init_db.py` seeds them.

| agent_id | Declared capabilities | Effective authority |
|----------|----------------------|---------------------|
| `prompt_master` | coordination, routing, orchestration | none executable |
| `cybershell` | shell execution, file ops, process management | **none executable today; declared `allowed_commands` = ls/cat/grep/find/git** |
| `agent_maker` | create/spawn up to 50 agents | none executable |
| `ui_designer` | React/Tailwind generation | none |
| `dev_engine` | scaffolding, builds, deps | none |
| `data_sync` | DB sync, backup, replication | none |
| `fullstack_dev` | app/API/DB build | none |
| `deploy_manager` | deploy, CI/CD, `auto_deploy: true` | **none executable today** |
| `prompt_generator` | prompt templates | none |

Risk: `cybershell` and `deploy_manager` declare high-impact authority with no
enforcement layer. If a dispatcher is added, it inherits `auto_deploy: true`
and shell access with no role check. Before any executor is wired, these rows
must be given an explicit allowlist and an approval gate.

## C. Human/API identities

| Identity | Authority | Evidence |
|----------|-----------|----------|
| `ADMIN` | activate/reset kill switch, admin routes | `require_role(..., ADMIN)` |
| `TRADER` | place/cancel orders through gateway | `require_role()` default |
| `VIEWER` | read-only | below TRADER minimum |
| unauthenticated | 401 on `/api/*` except health/metrics/docs | `AuthMiddleware` |

## Prohibited regardless of agent

- promoting a strategy / editing the permission ledger;
- changing constitutional risk limits;
- clearing Level 3 without `approve_level3_deactivation()`;
- sending an order outside the sanctioned gateway;
- using live credentials in tests.

These are policy (`CANONICAL.md`), not merely absent tools.

## Gate evidence
- Gate: Q5
- Generated: 2026-11-25
- Commands: `sqlite3 data/agentic.db 'select agent_id,capabilities from agents'`; `rg -n "TOOLS = \[" quant_nanggroe/agents/*/tools.py`; `require_role` / gateway trace
- Result: PASS
