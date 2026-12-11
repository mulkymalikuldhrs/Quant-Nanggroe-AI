⚠️ RETRACTED 2026-10-17 — contradicts CANONICAL.md: instructs starting server and daemon and "Check all 15 endpoints return 200" while §2 states gate is SHUT and §1.3 requires fail-closed denial when verification cannot complete. No live deployment is possible. Original content archived.
# QNA Deployment Guide
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


## Start Server
C:/Python314/python.exe quant_nanggroe/engine/qa_server.py

## Start Daemon
C:/Python314/python.exe qna.py daemon

## Launch UI
Open http://localhost:3000

## Launch Edge for Testing
C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe --remote-debugging-port=9222 http://localhost:3000

## Verify
Check all 15 endpoints return 200.

## Shutdown
Kill the Python server process (PID shown in logs).

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
