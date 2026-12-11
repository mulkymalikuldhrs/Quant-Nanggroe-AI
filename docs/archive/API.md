> **ARCHIVED** — historical document; not current state.

⚠️ TIER 5 — read hearsay; CANONICAL.md is authoritative

# QNA API Documentation
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


## Base URL
http://localhost:8000

## Endpoints (selected)
- GET /api/status - Daemon status
- GET /api/pnl - PnL data
- GET /api/lers - LER signals
- GET /api/risk - Risk status
- GET /api/strategies - Strategy list
- GET /api/hedge/status - Hedge fund
- GET /api/backtest/status - Backtest engine
- GET /api/walkforward - Walkforward analysis
- GET /api/market/data - Market data (8 pairs)
- GET /api/portfolio/status - Portfolio
- GET /api/agents - Agent system
- GET /api/autonomous - Autonomous loop
- GET /api/causal - Causal engine
- GET /api/memory - Memory system
- GET /api/brokers - Broker connections
- GET /api/macro/fedwatch - CME FedWatch probabilities (fail-closed 503, optional ?symbol= for impact)
- GET /api/macro/fomc/events - FOMC schedule 2026+2027 (federalreserve.gov)

## Notes
- FedWatch/FOMC fail-closed: 503 when no live ZQ prices (never mock).
- `?symbol=EURUSD` returns `symbol_impact` with asset-class bias.
- All endpoints return HTTP 200 with JSON unless fail-closed (503).


<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:18:18 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
