ARCHIVED 2026-11-24 — superseded by docs/GAPS.md

# Backend gap plan — measured 2026-10-01

Plan only. Nothing here is implemented. Every claim is measured; every fix is
specified against the exact line that causes the defect.

Priority is by *consequence for trust in the numbers*, not by effort.

---

## P0 — Strategy attribution is structurally impossible

**This is the root cause of the `unknown` bucket, and it cannot be fixed by
backfilling data.**

### Evidence

```
signal_context rows                     : 2375
  carrying a ticket                     :   11
trades joined to signal_context by ticket:   11   (of 723)

magic distribution across all trades:
  888888 -> 706
  0      ->  17
```

**Zero of 723 trades have a candidate `signal_context` within the join's
tolerance:**

```
trades with a signal_context within 0.001 ABS price : 0 of 723
```

### Cause 1 — the magic map covers 0 of 85 strategies

`engine/agentic/autonomous.py:1297-1302`:

```python
_magic_map = {
    "ensemble": 888888,
    "hedge_fund_v3": 20260718,
    "hedge_fund_multipair": 20260719,
    "exchange_mt5_broker": 9001,
}
_magic = _magic_map.get(trigger_strategy, 888888)
```

Measured against the live registry:

```
registered strategies                 : 85
have a magic mapping                  :  0
silently default to 888888            : 85
```

**`ensemble` is not itself a registered strategy** — it is a composite label.
So every real strategy name falls through to the default, and 706 of 723 rows
carry magic `888888`. At the broker, every trade is indistinguishable from
every other trade. Attribution cannot be recovered downstream because the
information was never written.

### Cause 2 — the join tolerance is absolute, not relative

`engine/journal_sync.py:291-299`:

```python
def link_signal_to_ticket(symbol, entry_price, ticket, tolerance=0.001):
    """...by symbol+price match."""
    ... WHERE symbol=? AND ticket IS NULL AND ABS(entry_price - ?) < ?
```

`tolerance=0.001` is **absolute**, so its meaning scales with the instrument:

| Instrument | entry range | 1 tick | 0.001 is… |
|---|---|---|---|
| EURUSD.vx | 1.141–1.165 | ~0.00001 | ~100 ticks — plausible |
| USDJPY.vx | 154.1–159.4 | ~0.001 | ~1 tick — marginal |
| XAUUSD.vx | ~2400 | ~0.01 | **below one tick — impossible** |
| BTCUSD.vx | 62675–81114 | ~0.01 | **10,000× below one tick — impossible** |

For gold and bitcoin the window is smaller than a single tick, so the match can
never succeed by construction. Combined with cause 1, the attribution bridge is
inert.

### Fix (in order)

1. **Per-strategy magic numbers.** Assign a stable, unique magic to each of the
   85 registered strategies and make `ensemble` an explicit composite of known
   members. Refuse to default: an unmapped strategy must raise, not fall back to
   `888888`. A silent default is what made 706 rows unattributable.
2. **Relative tolerance.** Replace the absolute band with a
   pip/digit-aware tolerance (e.g. `max(ticks*2, entry*1e-5)`), derived from the
   symbol's actual tick size rather than hardcoded.
3. **Write the ticket at send time.** The context should be stamped with the
   order ticket the moment the broker returns it, not reconstructed afterwards
   by fuzzy price matching. This is the only approach that is correct rather
   than merely better.

**Do not backfill.** The 167 `unknown` rows cannot be attributed after the
fact — the magic was never recorded. They stay `unknown`. Writing a guessed
strategy onto historical rows would be exactly the fabrication this audit
exists to stop.

---

## P1 — `engine/trading_loop.py` cannot import

`ImportError: cannot import name 'AutonomousAgent'`. The class was renamed to
`AutonomousPipeline`; this module was never updated.

**Already guarded** — `api/routes/trading.py:626-641` returns an honest 501
naming the real alternative. Verified by executing the guarded import.

Decision needed: **delete** the module, or **reimplement** `run_cycle` as a real
shim over `AutonomousPipeline`. Deleting is honest and cheaper; reimplementing
would restore an advertised endpoint, but only if the composite cycle is
genuinely wanted. It should not be reimplemented just to make a UI button
light up.

---

## P2 — Two parallel package trees

`quant_nanggroe/strategies/` and `quant_nanggroe/engine/strategy/` both exist;
the latter is a set of legacy shims that `importlib`-load originals from
`archive/` inside a bare `try/except: pass`.

Not broken — but the shims swallow exceptions silently, so a missing or broken
archive original degrades to a missing symbol with no signal. Fix: log on
failure rather than `pass`.

---

## P3 — Reachability of the 445 lazily-imported modules

445 of 454 non-boot modules import cleanly but nothing proves a user action can
reach them. That is a real question and it is **not answered** by importability.

Method when picked up: for each lazily-imported module, identify the calling
route or CLI verb, then confirm the route exists. A module reachable only from
a test is dead product surface.

---

## Explicitly NOT in this plan

- **Reopening the trading permission gate.** OOS PF 0.998969 vs 1.30 required;
  131 trades vs 200 required. Nothing here changes that.
- **Reconstructing the unmeasured rows — 364 of them, not 140.** They are
  unmeasured and stay unmeasured. The population splits into 224 that never
  produced a close deal at all and 140 that closed but were never priced; only
  the second group is the bulk-reconciliation artifact.
- **Clearing the level-3 kill switch.**
- **Backfilling `unknown`.** See P0.

## Sequencing note

P0 is the only item on this list that changes what the system can *know*, as
opposed to how honestly it reports what it does not know. The rest are hygiene.
If only one thing gets done, it is P0 — but P0 is an execution-layer change
that needs its own careful verification, not a docs commit.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
