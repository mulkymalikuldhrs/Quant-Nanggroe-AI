> **ARCHIVED** — historical document; not current state.

⚠️ TIER 5 — read hearsay; CANONICAL.md is authoritative

# QNA Troubleshooting
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


## Server Not Responding
- Check if qa_server.py is running
- Verify port 3000 is free
- Restart: kill old process, start new one

## No Market Data
- Ensure qa_server.py is running
- Check endpoint: curl http://localhost:3000/api/market/data

## MT5 Disconnected
- Start MT5 desktop application
- Daemon will idle-wait until MT5 connects
- No simulation mode available

## Edge Browser Not Launching
- Verify Edge installation path
- Check if port 9222 is free
- Try both Program Files locations

## Sub-Agent Delegations Fail
- hy3:free model permanently expired
- All delegations must be done directly
- Use execute_code or terminal

## Remote Sync Blocked
- System guard blocks remote operations
- All work committed locally
- Remote sync pending when guard clears

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:18:18 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
