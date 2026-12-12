# Safety Rules — Quant-Nanggroe-AI
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.

> Created: 2026-09-26 | Referenced by loop-constraints.md

## File Access
- Never edit `.env` files or credential directories
- Never modify `CANONICAL.md`, `AGENTS.md`, `STATE.md` (read-only)
- Preserve rollback before any changes

## Code Safety
- Never disable tests
- Never auto-merge to main
- One fix per run maximum
- Escalate after 3 failed fix attempts

## Trading Safety
- No live trading without LiveModeGuard enabled
- No capital deployment without principal authorization
- MT5 daemon dead over 24 hours = escalate

## Loop Safety
- 50k tokens/day cap for maintenance pattern
- 3 max sub-agent spawns per run
- Budget threshold 80 percent = report-only mode
- Budget threshold 100 percent = immediate exit
- loop-pause-all flag = immediate exit

## Escalation
- L4 blockers (over $20 spend, legal, identity) → log in STATE.md needs_principal
- Daemon/MT5 failures → escalate to principal
- Configuration corruption → full rebuild from CANONICAL.md

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
