# Feature-to-Backend Matrix (Direct Imports)

**Method:** Static inspection of each `page.tsx` for direct imports from `@/lib/api-client`. This matrix is evidence-based for direct imports only. It does not include every transitive child component, generic `apiRequest()` path, Next.js proxy, WebSocket, or runtime route. Those require a full component call-graph trace.

| Page | Direct API-client imports observed |
|---|---|
| `/` | `brokersApi`, `marketApi`, `schedulerApi` |
| `/accounts` | `accountsApi`, `connectionsApi` |
| `/agents` | `agentsApi` |
| `/api-explorer` | `clientApiKey` |
| `/architecture` | `agentsApi`, `apiRequest`, `backtestApi`, `brokersApi`, `healthApi`, `schedulerApi`, `surfaceApi` |
| `/assistant` | `assistantApi`, `streamAssistantChat` |
| `/autonomous` | `apiRequest` |
| `/backtest` | `backtestApi` |
| `/brokers` | `brokersApi` |
| `/candle-monitor` | No direct API-client import; inspect child components and `/api/candle-monitor` |
| `/channels` | `channelsApi` |
| `/colony` | No direct API-client import; legacy route/redirect under active consolidation |
| `/committee` | `committeeApi`, `debateApi` |
| `/config` | `apiRequest`, `channelsApi`, `configApi`, `healthApi`, `llmProvidersApi` |
| `/config/files` | `configFilesApi` |
| `/control` | `agentsApi`, `portfolioApi`, `tradingApi` |
| `/data-pipeline` | `causalApi` |
| `/evaluator` | `evaluatorApi` |
| `/events` | `securityApi` |
| `/evolution` | `apiRequest` |
| `/export` | `apiRequest` |
| `/factors` | `backtestApi` |
| `/logs` | `logsApi` |
| `/macro` | `macroApi` |
| `/market` | `brokersApi`, `marketApi` |
| `/memory` | `memoryApi` |
| `/monitor` | `healthApi`, `monitorApi`, `systemApi` |
| `/notifications` | No direct API-client import; inspect child components and `/api/notifications` |
| `/orderflow` | `orderFlowApi`, `schedulerApi` |
| `/pipeline` | `apiRequest` |
| `/portfolio` | `brokersApi`, `portfolioApi`, `apiRequest` |
| `/projection` | `apiRequest` |
| `/qna-status` | No direct API-client import; inspect child components and `/api/qna-status` |
| `/risk` | `apiRequest` |
| `/runtime` | `systemApi` |
| `/scheduler` | `schedulerApi` |
| `/screener` | `apiRequest` |
| `/security` | `securityApi` |
| `/signals` | `apiRequest` |
| `/strategies` | `agentsApi`, `apiRequest`, `backtestApi`, `healthApi`, `strategiesApi` |
| `/terminal` | `assistantApi`, `marketApi`, `portfolioApi`, `tradingApi` |
| `/tools` | `toolsApi` |
| `/trading` | `brokersApi`, `marketApi` |
| `/trading/history` | No direct API-client import; inspect child components and journal API |
| `/vector` | `apiRequest` |
| `/walkforward` | `backtestApi` |

## API-client families observed

`agentsApi`, `backtestApi`, `tradingApi`, `marketApi`, `macroApi`, `portfolioApi`, `memoryApi`, `colonyApi`, `monitorApi`, `channelsApi`, `securityApi`, `logsApi`, `toolsApi`, `brokersApi`, `ordersApi`, `journalApi`, `riskApi`, `accountsApi`, `connectionsApi`, `schedulerApi`, `strategiesApi`, `evolutionApi`, `llmProvidersApi`, `configApi`, `configFilesApi`, `committeeApi`, `debateApi`, `evaluatorApi`, `causalApi`, `surfaceApi`, `healthApi`, `systemApi`, `assistantApi`, `orderFlowApi`.

## Required next trace

For each page, trace direct imports → child components/hooks → API client method → exact URL/method → FastAPI or Next.js route → service/domain function → persistence/source → authorization role → test. Mark endpoints as implemented, proxy-only, mock/demo, unavailable, or disconnected. `apiRequest()` calls must be expanded to their literal path and method before this matrix is considered complete.
