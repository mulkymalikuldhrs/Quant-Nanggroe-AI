# QNA Multi-Broker Multi-Account Autonomous Trading Plan

## Goal
QNA auto-detects brokers and accounts (not just MT5), supports account toggle via UI (connected to backend), can trade all accounts simultaneously, and autonomously evaluates/manages multiple accounts. No manual account configuration required for detection.

## 1. Auto-detect broker & account
- **MT5:** On startup, call `mt5.account_info()` and `mt5.terminal_info()` to auto-detect login, server, name. No manual `QNA_MT5_LOGIN` required for detection (keep as override).
- **Other brokers:** Add broker discovery endpoints for each supported broker API (Alpaca, IBKR, OANDA, Binance, etc.). Each broker adapter implements `discover_accounts()` returning list of `{login, server, name, currency, balance, tradable}`.
- **Unified account registry:** `quant_nanggroe/data/account_ledger.json` becomes the canonical registry. Auto-populate from broker discovery. Mark `tradable` per `account_policy.py` (hard-deny FundedElite 214157).
- **Auto-detect current account:** On MT5 connect, compare detected login/server against `QNA_EXPECTED_*`. If mismatch, log warning + report via `/api/system/doctor` (not silently accept).

## 2. Broker abstraction
- **Broker ABC** (`exchange/broker_base.py`) already defines interface. Add `discover_accounts()` and `discover_symbols()` methods.
- **MT5Broker** implements via `mt5.account_info()` + `mt5.terminal_info()`.
- **AlpacaBroker**, **IBKRBroker**, **OANDABroker**, etc. implement via their respective APIs.
- **Broker factory** (`exchange/broker_factory.py` or in `builder.py`): instantiate all configured brokers, call `discover_accounts()` on each, aggregate into account ledger.

## 3. UI toggle (connected to backend)
- **Endpoint:** `GET /api/accounts/ledger` returns per-account `{login, server, name, tradable, policy_status, policy_reason, balance, equity}`.
- **Endpoint:** `POST /api/accounts/{login}/toggle` — enable/disable trading for an account (operator decision, not auto). Writes to `QNA_TRADABLE_ACCOUNTS` or a new `account_policy.json`.
- **Endpoint:** `POST /api/accounts/discover` — trigger broker discovery, refresh account ledger.
- **Dashboard:** Account management page with toggle switches, "Discover" button, per-account status (tradable/refused, balance, equity, open positions).
- **Native GUI:** Same endpoints, same toggle.

## 4. Multi-account simultaneous trading
- **ExecutionManager** maintains a dict of broker instances keyed by account login.
- **Order routing:** `execute_order(order, account_login)` routes to the correct broker. If `account_login` is None, route to all tradable accounts (fan-out).
- **Position tracking:** per-account positions, per-account P&L, per-account risk limits.
- **RiskManager:** per-account risk checks (daily loss, weekly loss, drawdown) using per-account equity. Global portfolio risk across all accounts (correlation, total exposure).
- **Kill switch:** global kill (all accounts) + per-account kill. Level 2/3 flattens all accounts + cancels all pending orders across all brokers.

## 5. Autonomous evaluation & management of multiple accounts
- **Per-account metrics:** win rate, PF, drawdown, Sharpe, slippage — tracked in canonical journal with account login tag.
- **Per-account strategy admission:** `trading_permission.json` becomes per-account (or per-account-strategy). A strategy admitted for account A may not be admitted for account B.
- **Autonomous reallocation:** Portfolio agent may suggest capital reallocation across accounts based on per-account performance, but only within risk limits and with human approval for capital moves.
- **Account health monitoring:** per-account equity, margin, connection status. Doctor endpoint reports per-account health.
- **Fail-closed:** if any account's risk limit is breached, that account is halted independently. Global halt only on system-level failure.

## 6. Implementation phases
1. **P0 — Auto-detect:** Implement `discover_accounts()` in MT5Broker + account ledger auto-populate. Add `/api/accounts/discover` endpoint.
2. **P1 — Broker abstraction:** Implement discover_accounts in Alpaca/IBKR/OANDA adapters (if they exist; otherwise stub).
3. **P2 — UI toggle:** Add toggle endpoint + dashboard account management page.
4. **P3 — Multi-account execution:** ExecutionManager fan-out, per-account risk, per-account journal tagging.
5. **P4 — Autonomous evaluation:** Per-account metrics, per-account strategy admission, reallocation suggestions.
6. **P5 — Native GUI:** Account management in PyQt6/PySide6 (reuse API).

## 7. Safety constraints
- FundedElite 214157 hard-denied (built-in, not configurable).
- No auto-enable of trading for newly discovered accounts (operator must toggle).
- Per-account risk limits enforced independently.
- Global kill switch affects all accounts.
- All account changes logged to audit trail.

## 8. Files to modify (backend, opencode-owned)
- `quant_nanggroe/exchange/broker_base.py` — add discover_accounts/discover_symbols to ABC.
- `quant_nanggroe/exchange/mt5_broker.py` — implement discover_accounts.
- `quant_nanggroe/exchange/broker_factory.py` (new) — instantiate all brokers, aggregate accounts.
- `quant_nanggroe/engine/execution/manager.py` — per-account routing, fan-out.
- `quant_nanggroe/engine/risk/manager.py` — per-account risk checks.
- `quant_nanggroe/engine/risk/account_policy.py` — per-account toggle.
- `quant_nanggroe/api/routes/trading.py` or new `accounts.py` — discover/toggle endpoints.
- `quant_nanggroe/engine/journal_sync.py` — per-account tagging.
- `data/account_ledger.json` — auto-populated registry.
- `config/risk_config.json` — per-account risk limits.

## Status
Planning phase. Not started. Requires build agent for implementation. Human-gated: adding new broker APIs requires credentials; trading all accounts simultaneously requires explicit operator approval per account.