# Page & Route Inventory

**Measured surface:** 46 `page.tsx` files (root `/` plus 45 non-root pages). This is a source inventory, not proof every route is linked or fully functional.

| Route | Product area | Primary purpose |
|---|---|---|
| `/` | Command Center | Overview, key market/account/system widgets |
| `/accounts` | Accounts | Account ledger and connection policies |
| `/agents` | Autonomous Operations | Agent roster, status, runs, and consolidated colony operations (current OMP work) |
| `/api-explorer` | Platform Admin | API surface discovery and request exploration |
| `/architecture` | Platform Admin | Architecture and system surface visibility |
| `/assistant` | Autonomous Operations | Assistant chat, history, and actions |
| `/autonomous` | Autonomous Operations | Autonomous lifecycle and execution orchestration |
| `/backtest` | Research | Historical strategy simulation |
| `/brokers` | Accounts & Execution | Broker connections, accounts, positions |
| `/candle-monitor` | Market Intelligence | Candle/feed monitoring |
| `/channels` | Autonomous Operations | Messaging and event channels |
| `/colony` | Autonomous Operations | Legacy colony route; current OMP work is consolidating it into `/agents` |
| `/committee` | Research & Governance | Committee members, votes, decisions, debates |
| `/config` | Platform Admin | Application/provider configuration |
| `/config/files` | Platform Admin | Configuration file inspection/editing |
| `/control` | Accounts & Execution | Operational controls and guarded actions |
| `/data-pipeline` | Market Intelligence | Data and causal pipeline status |
| `/evaluator` | Research | Strategy evaluation and evidence status |
| `/events` | Market Intelligence | Events and security-event view |
| `/evolution` | Research | Strategy evolution and mutation lifecycle |
| `/export` | Research / Reporting | Data and report exports |
| `/factors` | Research | Factor zoo and factor research |
| `/logs` | Platform Operations | Application and audit logs |
| `/macro` | Market Intelligence | Macro indicators, FedWatch, FOMC data |
| `/market` | Market Intelligence | Prices, symbols, candles, market pressure |
| `/memory` | Autonomous Operations | Knowledge, memory, graph, vector retrieval |
| `/monitor` | Platform Operations | Health, probes, diagnostics, doctor report |
| `/notifications` | Platform Operations | Notifications and alert state |
| `/orderflow` | Market Intelligence | Order book, ticks, orderflow signals |
| `/pipeline` | Autonomous Operations | Pipeline lifecycle and execution state |
| `/portfolio` | Accounts & Execution | Equity, positions, allocation, performance, stress |
| `/projection` | Market Intelligence | Forward projections and scenario views |
| `/qna-status` | Command Center | QNA readiness/status surface |
| `/risk` | Accounts & Execution | Risk metrics, limits, checks, correlation |
| `/runtime` | Platform Operations | Runtime health/readiness/live probes |
| `/scheduler` | Autonomous Operations | Scheduler status and controls |
| `/screener` | Market Intelligence | Symbol/strategy screening |
| `/security` | Platform Admin | Security events and security status |
| `/signals` | Market Intelligence | Agent/strategy signals |
| `/strategies` | Research | Strategy registry, status, performance, toggles |
| `/terminal` | Platform Operations | Terminal-style command/assistant surface |
| `/tools` | Platform Admin | Tool registry and execution surfaces |
| `/trading` | Accounts & Execution | Order entry and account positions |
| `/trading/history` | Accounts & Execution | Trade/order history |
| `/vector` | Autonomous Operations | Vector store and semantic retrieval |
| `/walkforward` | Research | Walk-forward validation |

## Next.js API route files

- `/api/candle-monitor`
- `/api/cot-data`
- `/api/crypto-pulse`
- `/api/econcalendar`
- `/api/logs`
- `/api/logs/export`
- `/api/macro-pulse`
- `/api/news-scan`
- `/api/notifications`
- `/api/qna-status`
- `/api/readiness`

These routes are dashboard-side handlers/proxies. Do not confuse them with FastAPI routes under `quant_nanggroe/api/routes/`.
