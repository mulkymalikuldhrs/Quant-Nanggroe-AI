# R1.2 — Quick veto port (`qna-quick-veto`)

Date: 2026-12-07
Branch: `reconstruct_rust`
Source: `quant_nanggroe/engine/risk/quick_veto.py` (70 lines; 54 non-blank)
Crate: `rust/qna-quick-veto`

## Scope

Pure numeric port of:

- `quick_veto(symbol, direction, volume, price, account_equity, daily_pnl_pct,
  weekly_pnl_pct, current_drawdown_pct, open_positions_count, max_daily_trades=5)
  -> (vetoed, reason)`
- `quick_veto_dict(data) -> (vetoed, reason)`

No filesystem, clock, broker, or permission access. A veto blocks a proposed
trade; it never sends, closes, or authorizes an order.

## Constants as an input contract

The source binds four limits from `quant_nanggroe/engine/risk/constants.py` at
import time (settings plus `data/risk_config.json`). Measured values on
2026-12-07: `MAX_DAILY_LOSS=0.02`, `MAX_WEEKLY_LOSS=0.03`,
`MAX_DRAWDOWN_PCT=0.10`, `MAX_RISK_PER_TRADE=0.005`.

The port hard-codes these four values in `src/port.rs`, matching the recorder's
environment. This is explicit: changing the live constants requires a new
recording and a rebuild, not a silent config read. The settings loader is not
ported.

## Evidence

| Check | Result |
|---|---|
| `record` (generated grid plus edge types) | 309 cases, 6 threw, 0 dropped |
| Coverage of the Python original | 29/29 lines (100%) |
| `diff` | 309/309 exact |
| `gate` | PASS (seed 444426870; 17 fresh + 50 perturbed held-out inputs match, 357.6 s) |
| second `gate --held-out-cases 5` | PASS (seed 104916393; 5 + 5 held-out, 9.1 s) |
| fmt / clippy / cargo test / lockfile / unsafe / ported / runtime / spawns / panics | pass |
| Ported / literals | pass; `Infinity` and `-Infinity` spellings are named by the Python formatter |
| Size | 176 Rust lines for 54 non-blank Python lines (3.3x) |

## 2026-12-09 re-record

Check 4 was mislabelled: it compares concurrent open positions, not daily trade
count. Python and Rust now call the parameter `max_open_positions` and return
`Max open positions: N >= M`; veto outcomes are unchanged. Re-recorded 334
cases (6 threw, 0 dropped), 334/334 exact, coverage 29/29, gate PASS (50 fresh
+ 50 perturbed, seed 299030851). Negative controls:
`tests/test_quick_veto_semantics.py` (5 passed).

The generated Python module remains at
`rust/qna-quick-veto/python/qna_quick_veto`.

A first `gate` invocation with the default 50 held-out cases ran past 900 s while
the repository's `quant_nanggroe.engine.risk` package imported `sklearn` in each
driver process. An interrupted run left `batch.lock`; removing the stale lock and
rerunning produced the passing seed above. The gate now runs within its limit.

## Semantics preserved

- Check order 1 to 5; the first failed check returns.
- Strict comparisons: daily and weekly use `<=` against the negative limit,
  drawdown uses `>=`, positions use `>=`, risk uses `>`.
- `f"{x:.2%}"` text, including `nan%`, `inf%`, `-inf%`, two decimals, and the
  sign of `-0.0`.
- `account_equity > 0` guard: zero or negative equity yields `risk_pct = 1.0`
  without dividing, so no `0/0`.
- Message 4 reports "Max open positions" for `open_positions_count` (renamed
  from the misleading "Max daily trades" on 2026-12-09).
- `symbol` and `direction` are accepted and never read.
- `quick_veto_dict` uses `dict.get` semantics: an absent key takes the default,
  a present `null` does not; non-mapping input raises the Python
  `AttributeError: '<type>' object has no attribute 'get'`.
- Special floats travel as the recorder's `$num` markers and are decoded at the
  port boundary.

## Wiring decision

No Rust wiring. The Python function stays the runtime path; the crate exists for
parity and deterministic replay. A veto is a risk-authority decision, and moving
its call site is a separate permission-boundary change, not part of this port.

## Remaining limits

- The four constants are a dated contract; a live config reload changes Python
  behavior without changing the crate until it is re-recorded.
- Recorded error messages are compared by class, not text.
- No independent review of this port.
- Disk headroom measured at 5.7 GB, below the 6 GB compile gate in `rust/MAP.md`;
  compiles fit but the gate is not relaxed.
- Capital remains **NO-GO**; this unit grants no permission.
