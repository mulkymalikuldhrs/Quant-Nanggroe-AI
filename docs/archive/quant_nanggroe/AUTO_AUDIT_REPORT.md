# QNA Autonomous Engineering Audit Report v2.0
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.

## TL;DR
85% wired; critical gaps: MT5 symbol disabled, missing signal_vote, cron-doctor safety failure.

## Critical Blockers
1. MT5 trade_mode=4 (DISABLED) blocks ALL orders — modify order_send_auto_sltp to block on 0 or 4.
2. Missing signal_vote import — remove import; aggregate() works.
3. Path conflicts causing false positives — verify file:line via grep before reporting.
4. Cron-doctor auto-reverts models — update prompt to be read-only.
5. Fail-closed guardrail degraded — ensure all risk limits VETO execution.

## Top 5 Actions (Imperative, One Line Each)
1. Fix MT5 trade mode check — block all orders when trade_mode in (0,4).
2. Remove dead import — delete signal_vote line from hedge_fund_mtf.py.
3. Enforce file:line verification in council findings — grep first.
4. Harden cron-doctor prompt to "DO NOT modify any cron job settings".
5. Activate fail-closed guardrails — ensure all risk limits VETO execution.

---


---

> **SSOT:** `CANONICAL.md` v8.1.4 — BAL $1,445, weekly 0 WIB, probe 0/32, CPCV 207, launch.bat 1, manager.py WIB
> **Completeness:** Bloomberg `/terminal` `src/app/terminal/page.tsx:1` + TUI `qna.py:539` + Visual `/architecture` `src/app/architecture/page.tsx:1` — `api/routes/orderbook.py:90` MT5 fallback, `qna_tray.py:101` Tray

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
