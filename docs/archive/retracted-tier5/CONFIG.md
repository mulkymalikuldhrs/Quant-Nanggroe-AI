⚠️ RETRACTED 2026-10-17 — contradicts CANONICAL.md: claims "$1M capital" and "7 strategies" while §2 states gate is SHUT with data/trading_permission.json admitting 0 strategies; claims risk at "2% stop-loss, 1% risk per trade" while CANONICAL §3a defines 0.5% per-trade, 2.0% daily, 3.0% weekly. Original content archived.
# QNA Configuration
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


## Provider
UnoRouter - base_url: api.unorouter.com/v1/chat/completions
Model: kilo/kilo-fast/free

## MCP Servers
7 servers: calyx, fomo, hn, papers, filesystem, github, memory

## Database
SQLite for trade journal, JSON for research

## Server
Python HTTP server on port 3000

## Risk
2% stop-loss, 4% take-profit, 1% risk per trade
9-gate RiskManager active
KillSwitch operational

## Hedge Fund
7 strategies, $1M capital
Kelly-optimized allocation

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
