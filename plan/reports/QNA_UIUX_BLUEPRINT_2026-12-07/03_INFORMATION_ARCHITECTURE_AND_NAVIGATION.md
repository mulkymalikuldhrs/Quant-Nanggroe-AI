# Information Architecture & Navigation

## Recommended navigation model

Use a small number of durable workspaces. Keep high-frequency operator tasks one click from the main navigation and move specialist diagnostics into grouped sub-navigation.

| Workspace | Routes |
|---|---|
| Command Center | `/`, `/qna-status`, `/monitor`, `/runtime`, `/notifications`, `/logs` |
| Market Intelligence | `/market`, `/macro`, `/orderflow`, `/candle-monitor`, `/events`, `/factors`, `/screener`, `/signals`, `/projection` |
| Research & Validation | `/strategies`, `/backtest`, `/walkforward`, `/evaluator`, `/evolution`, `/portfolio`, `/export` |
| Accounts & Execution | `/accounts`, `/brokers`, `/trading`, `/trading/history`, `/risk`, `/control` |
| Autonomous Operations | `/agents`, `/autonomous`, `/committee`, `/scheduler`, `/pipeline`, `/data-pipeline`, `/channels`, `/memory`, `/assistant`, `/vector` |
| Platform Administration | `/config`, `/config/files`, `/security`, `/api-explorer`, `/architecture`, `/tools`, `/terminal` |

## Navigation rules

- One canonical route per capability. Do not keep separate navigation entries for duplicate surfaces.
- Colony lifecycle belongs under Agents if the current OMP consolidation is accepted; `/colony` should redirect to `/agents` or remain a compatibility route, not duplicate the navigation item.
- Keep `/trading` and `/trading/history` visually linked but distinct: order entry vs immutable history/journal.
- Keep `/runtime` and `/monitor` distinct only if they answer different questions: runtime probes vs operational diagnostics. Otherwise merge.
- Avoid exposing low-level `/api-explorer`, `/terminal`, and `/tools` in the primary operator navigation unless role-gated.
- Navigation labels must describe user tasks, not internal architecture names.

## Global context

The selected account should be a persistent, visible context across Accounts, Brokers, Portfolio, Risk, Trading, and Trading History. The server must independently validate the account identity for every protected request. A global selector is not an authorization mechanism.

## Page shell

Every page should use the same shell regions:

1. Global navigation and active workspace.
2. Context bar: selected account, environment, data freshness, permission/readiness state.
3. Page title, one-sentence purpose, and primary action.
4. Main content with clear hierarchy.
5. Evidence/source/time metadata.
6. Inline errors and recovery actions; no hidden failure-only banners.
