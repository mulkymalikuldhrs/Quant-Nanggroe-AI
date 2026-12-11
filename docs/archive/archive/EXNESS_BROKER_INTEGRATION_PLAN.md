# QNA Exness Broker Integration Plan

## Goal
Connect Exness broker API to QNA as a first-class broker adapter (alongside MT5, Alpaca, IBKR, OANDA). Auto-detect accounts, trade via Exness API, manage/toggle via UI, evaluate autonomously.

## 1. Exness API overview (from docs)
- **Host discovery:** Call discovery endpoint on DNS widget Gateway host to get account Access Point (e.g. `ap-4decef67.exness.com`). Host is per-account, not global.
- **Auth:** EXN-API-KEY (public key) + EXN-SIGN (RSA signature over path+query+body) + EXN-TIMESTAMP + EXN-SIGN-VERSION + EXN-IDEMPOTENCY-KEY.
- **Account endpoint:** `GET /v1/configuration/accounts/{account_id}/account` → returns currency, leverage, margin_call_level, stop_out_level.
- **Trading endpoints:** place orders, modify, close, get positions, get history (see API reference).
- **Rate limits:** 429 on too-fast requests; 503 temporary unavailability.
- **Errors:** 401/1000 invalid API key; 401/1001 invalid signature; 404/2000 account not found.

## 2. Credentials (from C:\Users\Hi\Desktop\exnesss api.txt)
- Account: `#26000014437`
- API key: `REDACTED_API_KEY`
- API secret: stored securely (second line, redacted here)
- DNS host (primary): `api.exness.com`
- DNS host (alternative): `api.exness-api.com`
- Docs: https://www.exness-api.com/trading/get-started/send-first-request

## 3. Broker adapter design
- **New file:** `quant_nanggroe/exchange/exness_broker.py` implementing `BrokerBase` ABC.
- **Methods to implement:**
  - `discover_accounts()` → call host discovery + account config endpoint → return `{login, server, name, currency, leverage, balance, tradable}`.
  - `discover_symbols()` → list available instruments.
  - `place_order(symbol, side, volume, sl, tp, ...)` → signed POST to trading endpoint.
  - `close_position(ticket)` → signed DELETE/POST.
  - `modify_position(ticket, sl, tp)` → signed PATCH/POST.
  - `get_positions()` → signed GET.
  - `get_account_info()` → signed GET account config.
  - `get_history(from, to)` → signed GET.
- **Signing helper:** RSA private key loaded from env (`EXNESS_API_SECRET` or key file), never hardcoded. Sign path+query+body per Exness spec (EXN-SIGN-VERSION 1).
- **Host discovery:** On first use, call discovery endpoint on `api.exness.com` to get account Access Point. Cache per account. Retry on 503.
- **Rate limiting:** Exponential backoff on 429; max 10 req/s per account.
- **Fail-closed:** On auth failure (401), mark account as `unavailable` (not tradable). On 404 (account not found), remove from ledger. On 503, retry with backoff.

## 4. Account policy integration
- Exness account `#26000014437` must be checked against `account_policy.py` hard-deny list. FundedElite `214157` is denied; Exness account is not in deny list → allowed if operator toggles tradable.
- `QNA_TRADABLE_ACCOUNTS` must include `26000014437` for trading (operator decision).
- Auto-detect: on startup, `ExnessBroker.discover_accounts()` populates `account_ledger.json` with the Exness account. No manual login required.

## 5. UI toggle
- Reuse existing multi-broker account management endpoints (`GET /api/accounts/ledger`, `POST /api/accounts/{login}/toggle`, `POST /api/accounts/discover`).
- Exness account appears in the same account list with broker tag "Exness".
- Toggle enable/disable trading per account (operator decision).

## 6. Multi-account simultaneous trading
- ExecutionManager maintains ExnessBroker instance alongside MT5/Alpaca/etc.
- Order routing by account login → correct broker instance.
- Per-account risk limits (daily loss, weekly loss, drawdown) using Exness account equity.
- Per-account journal tagging (account login in trade record).
- Global kill switch affects Exness positions too.

## 7. Implementation phases
1. **P0 — Signing helper:** Implement RSA signing per Exness spec (EXN-SIGN-VERSION 1). Test with read-only account config request.
2. **P1 — Host discovery:** Implement access point discovery on `api.exness.com`. Cache per account.
3. **P2 — Account discovery:** Implement `discover_accounts()` → populate account ledger.
4. **P3 — Trading endpoints:** Implement place_order, close_position, modify_position, get_positions, get_history.
5. **P4 — Broker factory integration:** Add ExnessBroker to broker factory. Auto-detect on startup.
6. **P5 — UI toggle:** Reuse existing account management endpoints. Add Exness to account list.
7. **P6 — Tests:** Behavioral tests for signing, discovery, order placement (mocked), fail-closed on auth failure.

## 8. Safety constraints
- API secret loaded from env (`EXNESS_API_SECRET`) or key file, never hardcoded. `gitleaks` runs in CI.
- Rate limiting: backoff on 429; retry on 503.
- Fail-closed: auth failure (401) → account marked unavailable. Account not found (404) → remove from ledger.
- No auto-enable: operator must toggle tradable.
- All account changes logged to audit trail.
- FundedElite 214157 hard-denied (not affected by Exness).

## 9. Files to modify (backend, opencode-owned)
- `quant_nanggroe/exchange/exness_broker.py` (new)
- `quant_nanggroe/exchange/broker_base.py` — ensure ABC covers Exness methods
- `quant_nanggroe/exchange/broker_factory.py` (new or extend) — add ExnessBroker
- `quant_nanggroe/engine/execution/manager.py` — per-account routing (already planned in multi-broker plan)
- `quant_nanggroe/engine/risk/account_policy.py` — Exness account policy
- `quant_nanggroe/data/account_ledger.json` — auto-populated
- `config/risk_config.json` — per-account risk limits
- `tests/test_exness_broker.py` (new) — behavioral tests

## 10. Cross-reference with multi-broker plan
This plan extends `plan/MULTI_BROKER_MULTI_ACCOUNT_PLAN.md`. Exness is one broker adapter in the multi-broker architecture. Host discovery and RSA signing are Exness-specific; everything else (UI toggle, multi-account execution, autonomous evaluation) is shared.

## Status
Planning phase. Not started. Requires build agent. Human-gated: API secret must be stored securely; trading all accounts simultaneously requires explicit operator approval per account. Credential file: `C:\Users\Hi\Desktop\exnesss api.txt` (do not commit).