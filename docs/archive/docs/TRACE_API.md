# TRACE_API — ~130 endpoint: auth, role, live/dead
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


## Auth model
Boot tolak JWT lemah `app.py:199-205`. Wall 401 `middleware.py:62-106` (public: /health /metrics /docs /openapi /favicon). Roles VIEWER<ANALYST<TRADER<ADMIN `security/auth.py:46-81`. Trade TRADER+ 403. Kill-reset/credentials/risk_config ADMIN-only. WS `?token=` else 4001 `ws.py:432-457`. Rate 180/min keyed sha256(header) — drift dari spec 60/min user_id.

## Routes
LIVE: /health /metrics /version · auth/token · market (price/ohlcv/regime/pressure/sentiment/ticks) · orderbook (Binance→CCXT→MT5, 503 jujur) · trading (~12, order/cycle/cancel/slice TRADER+) · brokers (8, order/modify/close TRADER+, register ADMIN) · ws/stream · agents (kill ADMIN-only) · backtest (11) · portfolio/memory/monitor/security/tools/config/scheduler/autonomous/council/debate/channels/pipeline/causal(15)/evolution/data/export/assistant/vector/risk-config · colony (dashboard) · signals (adapters) · options+rl (tests) · otto ADMIN-only.
UNMOUNTED 2026-09-14 (zero callers): ecosystem/fred/personas/sec_edgar/analytics/agentic/whatsapp/ensemble. Modules kept for code imports.

## Breaks (semua tutup kecuali rate-drift)
- [x] A1 otto → ADMIN-only + strip authorization.
- [x] A2 roles → `require_role()` sentral (`security/auth.py`); cancel+slice+register gated.
- [x] A3 WS → `app.state.auth` single truth.
- [x] A4 token → 403 bila identity/role hilang.
- [x] A5 8 unmounted + `__init__` sinkron.
- [x] Rate 180/min header-hash vs spec 60/min user_id → ACCEPTED tercatat: deliberate (`app.py:302-304`), dashboard bursts ~50 reqs false-429 at 60; revisit if multi-user.

## Verify
Anon→401, viewer→403 trade, WS tanpa token→4001. `test_otto_auth.py` satu-satunya wall-test sejati (PASS).

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
