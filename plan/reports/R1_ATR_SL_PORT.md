# R1.2 — ATR stop-loss port (`qna-atr-sl`)

Date: 2026-12-07
Branch: `reconstruct_rust`
Source: `quant_nanggroe/engine/risk/atr_sl.py` (62 lines)
Crate: `rust/qna-atr-sl`

## Scope

Pure numeric port of:

- `wilder_atr(high, low, close, period=14) -> float`
- `calculate_atr_sl(high, low, close, entry_price, side="long",
  atr_period=14, atr_multiplier=2.5, min_sl_distance=None) -> dict`

No filesystem, clock, broker, or permission access. The module is advisory:
its output is a proposed stop, never an order.

## Evidence

| Check | Result |
|---|---|
| `record --count 0 --inputs .tmp/atr_inputs.jsonl` | 7 realistic cases, 0 threw |
| Coverage of the Python original | 33/33 lines (100%) |
| `diff` | 7/7 exact |
| `gate` | PASS (seed 806591161; 100 fresh + 31 perturbed held-out inputs match) |
| Rust tests | 2 tests, 3 assertions |
| Bench `wilder_atr` | 1.04x faster |
| Bench `calculate_atr_sl` | 1.03x slower |
| Overall bench | 1.00x |

The benchmark is a wash, not a speedup claim. Parity, not performance, is the
reason to keep the crate. The generated Python module remains available at
`rust/qna-atr-sl/python/qna_atr_sl`.

## Semantics preserved

- Python duck typing (`len`, negative indexing, list/string/object error
  messages) and operand evaluation order (`high[i]` then `low[i]`, then
  subtraction, then `close[i-1]`).
- Non-finite floats (`NaN`, `Infinity`, `-Infinity`) and negative zero travel
  as the recorder's `$num` markers; without this the held-out gate failed.
- `round(x, 5)` half-even behaviour.
- `sl_distance` stays `-0.0` when the minimum equals zero because the guard is
  a strict `>`.

## Wiring decision

Only caller is `quant_nanggroe/agents/telegram_bot.py:155-170`. The module is
not on an order path, so `rust/app` does not route to it. Python remains the
runtime implementation. Revisit only if the Telegram advisory path is moved
behind the Rust front door.

## Remaining limits

- No independent review of this port.
- Disk headroom is 5.8 GB, below the 6 GB compile gate; the next unit cannot
  be compiled until space is restored.
- Capital remains **NO-GO**; this unit grants no permission.
