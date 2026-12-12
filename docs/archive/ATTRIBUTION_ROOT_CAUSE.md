> **ARCHIVED ATTRIBUTION_ROOT_CAUSE.md — do not act on this file at the repo root.**
>
> SUPERSEDED by commit 7115c5b8. Its central claim - that the collapsed 'ensemble' bucket is a real profitable strategy rather than an attribution failure - was measured and DISPROVED: 523 of 523 rows carry the legacy default magic 888888, the fallback for 81 of 85 registered strategies. Only 32 of 723 rows (4.4%) carry a genuine strategy name. Kept for the record, not for its conclusion.
>
> Moved by the 2026-10-02 repo classification. It was reachable from
> nothing: no doc linked to it, no code named it, no script read it.
> Content is preserved verbatim below. Original path: `ATTRIBUTION_ROOT_CAUSE.md`.

---

# Root Cause — Why Trades Land as `unknown`

**Date:** 2026-09-27
**File:** `quant_nanggroe/engine/journal_sync.py:198-215` (`_attribute_strategy`)

## The logic

```python
def _attribute_strategy(magic, comment, symbol):
    if magic in _MAGIC_MAP:              return _MAGIC_MAP[magic]     # 4 entries
    if comment and len(comment) > 2:                                  # substring match
        ...
    admitted = admitted_for_symbol(symbol)
    if admitted and len(admitted) == 1:  return admitted[0]           # <-- requires EXACTLY 1
    return "unknown"
```

`admitted_for_symbol` returns the strategies allowed to trade a given symbol.
The code only uses the answer when there is **exactly one**. Zero *or two or
more* both fall through to `"unknown"`.

## The inversion

**The more candidates there are, the less we record.** When 2+ strategies are
admitted for a symbol, that is the *most* informative case — "this was one of
these two" — yet it is discarded in favour of the string `"unknown"`, which
asserts nothing.

Measured directly against the running system:

| Symbol | `admitted_for_symbol` | recorded as | result |
|---|---|---|---|
| `BTCUSD.vx` | `['kaufman_ama', 'multi_timeframe']` | `unknown` | 42 trades, **−1,418.96** |
| `BTC-USD` | `['kaufman_ama', 'multi_timeframe']` | `unknown` | 3 trades, 0.00 |
| `XAUUSD.vxc` | `[]` | `unknown` | 32 trades |
| `EURUSD.vx` | `[]` | `unknown` | 19 trades |
| `XAUUSD.vx` | `[]` | `unknown` | — |

`BTCUSD.vx` is the single largest loss bucket in the journal and it is
unattributed **because two strategies were eligible**, not because none were.
Every currency in the table records `[]` and falls through for a different
reason (nothing admitted), which the same `"unknown"` string also represents.

So `"unknown"` conflates three distinct states:
1. no strategy admitted for that symbol,
2. two or more admitted (ambiguous — the case above),
3. an unmapped magic number with an unrecognised comment.

They have different fixes and should not share one label.

## The fix (not applied — changes attribution semantics)

Record the candidate set instead of collapsing it:

```python
if admitted:
    return admitted[0] if len(admitted) == 1 else "|".join(admitted)
```

Optional and better: add a `candidates` column rather than overloading
`strategy`, so `strategy` stays single-valued and grouping stays clean.

**Not applied unilaterally** — this changes what gets written to the trade
journal, and per-strategy P&L is a trading decision input. It needs your call,
and the kill switch is currently active so attribution is being written at all.

## Secondary finding — MCP process bloat (Hermes, not QNA)

While diagnosing a page-file failure I wrongly assumed 46 idle `node.exe`
processes were orphaned Next build workers and tried to kill them. They were
**Hermes's own MCP servers**. I checked before retrying; nothing was killed.

Actual composition: **16 × `server-memory`**, 14 npx wrappers, 4 × `mirror-mcp`,
2 each of 9router/playwright/github/filesystem, 1 next.

Sixteen copies of the same MCP server is real waste and a plausible contributor
to the page-file exhaustion that made `scipy` fail to load
(`ImportError: DLL load failed ... paging file is too small`). Not touched —
this is the user's stack, and pruning it is their decision.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
