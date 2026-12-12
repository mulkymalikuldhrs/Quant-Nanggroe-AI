> **ARCHIVED SYMBOL_SUFFIX_DEFECT.md — do not act on this file at the repo root.**
>
> Defect note. Status unverified at archive time - re-verify before treating as either open or closed.
>
> Moved by the 2026-10-02 repo classification. It was reachable from
> nothing: no doc linked to it, no code named it, no script read it.
> Content is preserved verbatim below. Original path: `SYMBOL_SUFFIX_DEFECT.md`.

---

# Symbol Suffix Defect — `.vxc` vs `.vx`

**Date:** 2026-09-27
**Severity:** live-data correctness (2 live defaults fixed; historical state damaged)

## Evidence

Queried the live MT5 account directly (`ValetaxIntl-Live2`, 73 symbols):

| Symbol | On account |
|--------|-----------|
| `EURUSD.vx` | **yes** |
| `XAUUSD.vx` | **yes** |
| `XAGUSD.vx` | **yes** |
| `GBPUSD.vx` | **yes** |
| `EURUSD.vxc` | **no** |
| `XAUUSD.vxc` | **no** |
| `XAGUSD.vxc` | **no** |
| `GBPUSD.vxc` | **no** |

Full symbol list for these pairs is `EURUSD`, `EURUSD.vx`, `GBPUSD`, `GBPUSD.vx`,
`XAGUSD.vx`, `XAUUSD.vx`. There is no `.vxc` symbol on this account.

## What was wrong — and what was NOT

A naive count finds 192 `.vxc` occurrences vs 83 `.vx`, which looks like a mass
defect. **It is not.** Most are legitimate prose describing the suffix convention:

- `quant_nanggroe/connectors/mt5_broker.py:125` — comment explaining that a bare
  symbol is probed for a suffix
- `quant_nanggroe/exchange/mt5_broker.py:802` — docstring, same explanation
- `quant_nanggroe/api/routes/orderbook.py:90` — comment
- `quant_nanggroe/api/routes/risk_config.py:233` — normaliser that *correctly*
  handles `EURUSD.vxc / EURUSD.vx / EURUSD.VX / EURUSD.VXC -> EURUSD`

So a blanket find-and-replace would have corrupted documentation and a working
normaliser. Do not do it.

## Real defects found (both fixed)

| # | Location | Problem |
|---|----------|---------|
| 1 | `dashboard/src/lib/websocket.ts:251` | Live default subscription symbols were `["EURUSD.vxc","XAUUSD.vxc"]` — a symbol pair that does not exist, so the default stream subscribed to nothing |
| 2 | `quant_nanggroe/api/routes/scheduler.py:82` | Live default `symbols` for a batch run were `["EURUSD.vxc","GBPUSD.vxc","XAUUSD.vxc"]` — all three invalid, so a `POST` that omitted `symbols` would run the pipeline against symbols the broker cannot resolve |

## Historical damage — NOT fixed, needs a decision

`paper_state/` contains **155 recorded occurrences** of `.vxc`:

| File | count |
|------|-------|
| `paper_state/fills.json` | 69 |
| `paper_state/orders.json` | 46 |
| `paper_state/trades.json` | 40 |

This is the likely origin of the corrupt rows in `strategy_eval.db`
(`unknown/XAUUSD.vxc`, `unknown/XAGUSD.vxc`) and therefore a contributor to the
95.4% `unknown` attribution problem: a trade booked against a symbol the broker
does not have cannot resolve, so it is recorded with no strategy.

**Recommendation:** migrate the stored `symbol` fields `.vxc -> .vx` **only**
where the bare pair exists on the account (all four do), then re-run
attribution. Not done unilaterally — it rewrites trading history and should be
your call.

## Verification

- `scheduler.py` still passes `py_compile` (lint check on write: ok)
- Both edits are default-argument changes only; no control flow altered

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
