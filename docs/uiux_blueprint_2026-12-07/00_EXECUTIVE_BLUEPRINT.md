# Executive UI/UX Blueprint

## Product intent

QNA is a trading research, risk, execution-readiness, and autonomous operations console. The dashboard must help an operator answer five questions quickly:

1. **What is happening?** Market, macro, orderflow, data-provider, and account state.
2. **What does QNA believe?** Signals, strategy evidence, committee decisions, agent activity, and rationale.
3. **What is allowed?** Readiness, permissions, admission, account policy, kill switch, and risk gates.
4. **What has happened?** Orders, positions, fills, journal, realized P&L, attribution, and audit events.
5. **What needs attention?** Stale feeds, unavailable services, failed jobs, missing evidence, warnings, and operator actions.

## Core design rule

**Evidence before action.** The UI must distinguish observed facts from estimates, model outputs, stale snapshots, and unavailable data. A green status is only allowed when the underlying source and timestamp support it.

## Primary information architecture

- **Command Center:** overview, readiness, system health, alerts, recent decisions.
- **Market Intelligence:** market data, macro, orderflow, calendar, candle monitor, factors, screener, signals, projections.
- **Research & Validation:** strategies, backtests, walk-forward, evaluator, evolution, exports.
- **Accounts & Execution:** accounts, brokers, trading ticket, positions, orders, history, risk.
- **Autonomous Operations:** agents, committee, scheduler, pipelines, channels, memory, assistant.
- **Platform Administration:** configuration, files, security, API explorer, tools, terminal, architecture, runtime.

## Critical operator journeys

### A. Verify readiness before any trading action

Command Center → Readiness/Health → Account connection state → Permission/admission evidence → Risk and kill-switch state → only then access the trading workflow. Any unknown or unavailable prerequisite blocks the action.

### B. Research and validate a strategy

Strategies → Strategy detail → Backtest → Walk-forward → Evaluator → Committee/review → admission evidence → risk policy. Registry `ACTIVE` must never be presented as proof of validation or tradability.

### C. Inspect a live position

Accounts → select account → Portfolio/Positions → Position detail → Journal/attribution → risk checks. The account identity must remain visible and server-verified across the journey.

### D. Investigate a data problem

Market/Data Pipeline → Provider status → source timestamp → logs/events → explicit recovery or refresh action. Empty data is not equivalent to an empty market.

## Readiness posture

Current runtime evidence is **CAPITAL: NO-GO** (25/120; hard gates false). The API `/health` is 503 because the execution manager refuses to initialize in REAL-ONLY mode without a connected broker account. The UI should surface this as a clear blocking condition, not a generic server error or a false healthy state.

## Success criteria

- Every page has a defined owner, data source, freshness rule, primary action, and failure state.
- Every trading action displays the selected account and the exact server-side destination.
- No duplicate order paths bypass risk controls.
- All data panels distinguish value, zero, empty, stale, partial, disconnected, unavailable, unauthorized, and failed.
- Keyboard, screen-reader, mobile, and desktop interaction are consistent.
- Tests validate contracts and safety behavior, not only component rendering.
