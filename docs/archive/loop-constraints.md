> **ARCHIVED** — historical document; not current state.

# Loop Constraints - Quant-Nanggroe-AI
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.

> Created: 2026-09-26 | Status: ACTIVE
> Enforced by autonomous maintenance loop

## Paths
- Allowed: quant_nanggroe/, tests/, scripts/, docs/, engine/, qna.py
- Deny: credential files, auth modules, payment modules
- Read-only: CANONICAL.md, AGENTS.md, STATE.md (append only)

## Code
- Never disable tests
- Never auto-merge to main
- One fix per run max
- Escalate after 3 failed attempts

## Safety
- No live trading without LiveModeGuard
- No capital without principal authorization
- Preserve rollback before changes

## Daemon MT5
- Check daemon each loop
- MT5 must run for trading
- Dead over 24 hours equals escalate

## Budget
- 50k tokens per day, 3 max spawns

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:18:18 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
