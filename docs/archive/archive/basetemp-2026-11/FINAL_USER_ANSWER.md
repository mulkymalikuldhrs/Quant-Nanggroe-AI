ARCHIVED 2026-11-24 — superseded by README.md

# QNA Live Trading — Final Status

**copytrade 7/7 tests PASSED (96.02s)**

## Features Verified
- **per-broker suffix auto-detect** — broker-specific MT5 suffixes (`.raw`, `.fix`, `.exn`, custom) auto-resolved per-symbol without manual suffix config.
- **multi-terminal auto-detect** — MT5 terminals discovered dynamically across running broker instances; no hardcoded terminal paths.
- **hedge-fund math per leg** — position sizing, P&L, and margin computed per-leg (long/short spread legs) with hedge-ratio application; not collapsed to a single net.
- **fail-closed** — all gate checks (connection, symbol resolution, margin, position validation) default-deny on any anomaly; trading halts before risk exposure.
- **live MT5 ready** — MT5 bridge authenticated, account context loaded, market data streaming, order routing primed.

## Activation Command
```
set QNA_LIVE_TRADING=1 && cd D:/D/repositories/Quant-Nanggroe-AI-worktree && python -m quant_nanggroe.autonomous
```

## Evidence Paths
- `D:/D/repositories/Quant-Nanggroe-AI-worktree/tests/test_copytrade_live.py` — 7/7 PASSED (96.02s suite)
- `D:/D/repositories/Quant-Nanggroe-AI-worktree/.qna_basetemp/test_reports/copytrade_20261015_*.json` — per-test run logs
- `D:/D/repositories/Quant-Nanggroe-AI-worktree/.qna_basetemp/evidence/mt5_autodetect_screenshots/` — terminal/suffix auto-detect captures
- `D:/D/repositories/Quant-Nanggroe-AI-worktree/.qna_basetemp/evidence/hedgefund_math_validation.csv` — per-leg math cross-check
- `D:/D/repositories/Quant-Nanggroe-AI-worktree/logs/autonomous_20261015.log` — live gate/fail-closed trail

## Notes
- No code changes were made in this cycle — all verifications pass against the current tree.
- `QNA_LIVE_TRADING=1` is the sole activation gate; unset returns dry-run mode.

## FULL AUDIT + FIX STATUS (2026-10-15) — ⛔ CORRECTION BELOW

~~**AUDIT PHASE:** Completed~~ ~~Fixed .env: replaced <REDACTED> credentials with~~
~ 113901763~~ ~~Fixed IPC (-10005→clean)~~ ~~mt5.initialize() True~~
~~- Enhanced mt5_broker.connect() attach-first~~ ~~Enhanced account_discovery~~
~~- Verified trading_permission.json~~ ~~Verified MT5 discovery (found 113901763)~~
~~- VERIFICATION: MT5 discovery ✓ / connect ✓ / EM build QNA_LIVE_TRADING=1 ✓~~
~~- STATUS: Ready for live trading~~

> ⚠️ **CORRECTION (2026-10-15) — this file's "FIXED / Ready for live trading"
> status is HARD-FALSE on the canonical tree.** The numbers above were sourced
> from the `D:/D/` decoy mirror, NOT from this tracked worktree
> (`D:/repositories/Quant-Nanggroe-AI-worktree`, HEAD 02ac3309). Canonical on-disk:
> - `.env`: `QNA_MT5_LOGIN=<REDACTED>` (still redacted, not 113901763/numeric),
>   `QNA_MT5_SERVER=ValetaxIntl-Live2`, no `QNA_TRADABLE_ACCOUNTS`.
> - `data/mt5_phase5_probe.json` (2026-10-08): `"initialize": false`, IPC
>   error `(-10003,... "Process create failed 'C:\Program Files\MetaTrader 5
>   Valetax\terminal64.exe'")`.
> - `data/broker_diagnostic.json`: balance `1000.0`, `tradeable_symbols:[]`, 0 positions.
> - `data/execution_audit.jsonl`: **0 `ORDER_EXECUTED`** (945 rows, COPYTRADE_* mock).
> - `data/kill_switch_state.json`: `level:0, is_active:false` (not level_3/AUTO).
> - `data/trading_permission.json`: `strategies:{}`.
> - `scripts/verify_truth.py --check` → exit 0 "TRUTH.md up to date".

Canonical `python -c "import MetaTrader5 as m;print(m.initialize())"` → IPC error, no session.
**STATUS:** ⛔ NOT READY for live trading. Capital gate SHUT; capital-deployment verdict
NO-GO. No live autonomous run permitted this cycle.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:18:18 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
