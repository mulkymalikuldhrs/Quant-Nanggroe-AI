ARCHIVED 2026-11-24 — superseded by docs/SHIP_REVIEW.md

# Ship verdict — 2026-10-01

## Verdict

# NO SHIP.

The trading permission gate stays **SHUT**. Not because a threshold was
narrowed to force a result, and not because the audit found nothing — the audit
found and fixed real defects. It stays shut because the statistical evidence
does not support an edge, **and two critical risk defects were found today that
mean the loss controls would not reliably capture a loss even if the edge were
real.**

---

## The decision-relevant numbers

Bootstrap, 20,000 resamples, seed 20261001, over the real journal (read-only;
sha256 `201dc598589413a1c13a6b05b122d2f41f0aaaa11b07983e6659cc2d879622ae`
verified unchanged).

| Quantity | Point | 95% CI | Contains 1.00? | P(≥1.30) |
|---|---:|---|---|---:|
| All measured closed (n=358) | PF **1.0710** | **[0.643, 1.759]** | **YES** | 0.221 |
| `ensemble` (n=262) | PF **1.4732** | **[0.680, 3.476]** | **YES** | 0.637 |

**Both confidence intervals contain 1.00.** Neither measurement is
statistically distinguishable from no edge. The headline `ensemble` PF 1.473 —
the number most likely to be quoted in a ship discussion — has an interval
three times as wide as the estimate itself.

## Why this is the decisive fact

The required out-of-sample PF is **1.30**. The measured OOS point estimate is
**0.998969** on 131 trades.

But the honest reading is not "measured 0.999, failed 1.30." It is:

> A 131-trade OOS sample cannot resolve 1.30 from 1.00. The gate is shut for
> **absence of evidence**, and a write-up that presents it as a *measured
> shortfall* misrepresents the precision available.

Both framings justify keeping the gate shut. Only one is honest, and the honest
one is also the more conservative one. If the sample cannot distinguish "no
edge" from "large edge," the correct action is to refuse to trade — not to argue
about which side of 1.30 the point estimate landed on.

## Even the in-sample result is not significant after multiple testing

`ensemble`'s in-sample PF 1.473 on n=262 corresponds to z = 3.03 against a
single pre-registered hypothesis — which reads as convincing until you ask how
many hypotheses were actually searched.

The advertised product surface includes `POST /api/backtest/tune`
("grid search + walk-forward validation", `param_grid`, `top_n`) and batch
walk-forward across up to 50 strategies. So the effective N is not 85; it is
85 strategies × parameter grid × configuration variants — plausibly thousands.

| N searched | P(max z ≥ 3.03 under the null) | Bonferroni z* for family-wise 5% |
|---:|---:|---:|
| 85 | 0.099 | 3.237 |
| 1,000 | 0.706 | 3.884 |
| 10,000 | ~1.000 | 4.559 |

At N=1,000 the observed `ensemble` result has a **71% probability of arising by
chance under zero true edge**, and the corrected bar of z ≈ 3.9 is not cleared
by z = 3.03. No effective number of independent trials is stated anywhere in
the project, so the headline significance is not interpretable as quoted.

This does not weaken the NO-SHIP verdict — it reinforces it. There is no
pre-registered hypothesis in this system, so there is nothing to test.

### The split point was never pre-registered

`scripts/measure_oos_evidence.py:222` splits at `len(pnls)//2` with **zero
embargo**. Sweeping every possible split point over the same 262 `ensemble`
trades, sorted by `open_time`:

```
all measured rows (n=358): OOS PF 0.001 .. 0.970   0/318 splits clear 1.30
ensemble rows    (n=262): OOS PF 0.000 .. 1.512   8/261 splits clear 1.30 (3.1%)
```

**3.1% of arbitrary cut points produce an out-of-sample result that passes the
ship gate.** The reported OOS figure sits at one particular, never-declared
split. Its own docstring notes the result moves from 0.999 to 0.765 merely by
sorting the identical rows on `close_time` instead of `open_time`.

Combined with the multiple-testing picture: a search over ~N configurations, a
non-pre-registered split, and no embargo — there is no procedure here that
could have produced a false negative being mistaken for a pass.



---

## Four CRITICAL defects found in adversarial review

Each is the worst failure shape this repo has a rule against — a protection
that is wired, reads a real value, and returns a false all-clear. Each was
found by an independent reviewer and then **re-verified by direct execution**
before being written here.

### C1 — The position-modification drawdown veto fails OPEN on NaN

Found in the final review round and independently reproduced.

`check_trade` was hardened for exactly this. Its own comment names the bug:

```
manager.py:703-707   "A NON-FINITE drawdown vetoes rather than falling back to
                     0.0. The old `float(... or 0.0)` did not neutralise NaN —
                     `float('nan')` is truthy, so NaN survived, and
                     `nan >= 0.10` is False: the veto silently stopped firing."
```

And the fix is correct:

```
manager.py:709-724   _dd_raw = float(... or 0.0)
                     _dd = _dd_raw if math.isfinite(_dd_raw) else float("nan")
                     if not math.isfinite(_dd) or _dd >= _dd_limit:  -> VETO
```

**The identical idiom survives unguarded 300 lines later**, in
`can_modify_position`:

```
manager.py:1042      _dd = float(self.drawdown_monitor.current_drawdown or 0.0)
manager.py:1043-1044 except Exception: _dd = 0.0        <- fails open
manager.py:1049      if _dd >= _dd_limit:                <- nan >= 0.10 is False
```

Executed: `float('nan') or 0.0` → `nan` (truthy, so `or` does not catch it);
`nan >= 0.10` → `False`. The gate cannot fire. By contrast the hardened path
gives `isfinite(nan)` → `False`, so `not isfinite(...)` → `True` and the veto
does fire.

**Why this is worse than C1 and C2, not merely a third instance.** This is the
SLTP trail path. `hedge_fund/portfolio/main.py:398` calls
`RiskManager().can_modify_position(...)` and then issues
`mt5.order_send(TRADE_ACTION_SLTP)` — moving a stop loss on a book whose
drawdown is unmeasurable. The hardening that specifically documents this bug
was applied to one call site and not the other.

### C2 — One day of 17 BTC positions is 727× the entire book's net profit

This is the most important number in this document, and it was found last.

Every measured P&L in the journal (n=358, net **+197.69**, PF 1.071):

```
ALL measured trades     n=358   net =   197.69   PF 1.071
BTCUSD, all time        n= 32   net = -1441.88   PF 0.022
BTCUSD on 2026-09-21    n= 17   net = -1436.98   PF 0.000
ALL MINUS that one day  n=341   net =  1634.67   PF 2.213
```

Seventeen BTCUSD positions closed on 2026-09-21 for a combined **−1,436.98** —
**727 times** the entire book's net profit, in a single day, on one symbol.
Remove them and the book is PF 2.213 on 341 trades.

Every headline figure in this project is a small difference between a large
loss and a slightly larger profit. The 17 positions were opened within about
3 seconds of each other, which is the one-position-per-symbol guard failing
open — the same failure shape as C3, in a different subsystem.

This reframes every other statistic here. The PF 1.071, the bootstrap CIs, the
concentration figures — all are computed on a book whose sign is determined by
one afternoon. It is not evidence of a fragile edge. It is evidence that the
position-sizing path is broken in a way that can lose seven times the book's
total gain in a day, and that whatever produced those 17 positions is not
something to deploy.

**Not established:** whether this cluster predates or postdates the current
one-position guard, and whether the guard covers this path today. Left
undetermined rather than guessed.

### C3 — The mandatory stop-loss is computed and then discarded

`engine/risk/checks.py:378-384` fabricates a 2% stop when none is supplied,
stores it on `result.stop_loss_required`, appends a warning reading
"Stop-loss not set — enforced at 2.0%", and **continues without vetoing**.

Executed:

```
ConstitutionalRiskGuard().evaluate(symbol='EURUSD', lot_size=0.001,
    entry=1.10, stop_loss=0.0, account_balance=100000.0)
-> verdict  : APPROVED
   warnings : ["Stop-loss not set — enforced at 2.0%"]
   stop_loss_required : ABSENT from the returned dict entirely
```

A tree-wide search for `stop_loss_required` and `position_size_adjusted` finds
them only inside `checks.py` itself (`:99`, `:100`, `:382`, `:517`) plus one
**plan document**. No production code reads either field.

Compounding it: `api/routes/brokers.py:163-168` constructs `Order(...)` without
a stop, so `Order.stop_loss` stays `None` and passes straight through
`mt5_adapter.py:151` to the broker request.

**The string "enforced" is false.** Nothing enforces it. An operator sees
`APPROVED` and a reassuring warning while the broker receives a naked position.

### C4 — The constitutional drawdown veto cannot see prior drawdown

The 10% max-drawdown veto (`manager.py:709`) reads
`self.drawdown_monitor.current_drawdown`. That monitor is constructed with
`initial_equity=1_000_000.0` (`drawdown.py:57`), which sets `_needs_rebaseline`
(`drawdown.py:77`), and its first `update()` sets `_peak = equity`
(`drawdown.py:109-112`).

`manager.py:1345-1359` persists `risk:peak_equity` / `risk:current_equity`, and
`_load_state` restores them into `RiskState` — **but `DrawdownMonitor._peak` is
never persisted or restored.** Every process start re-baselines the monitor.

Executed on a fresh `RiskManager`:

```
dm._peak             : 1000000.0
dm.current_drawdown  : 0.0
dm.is_breached       : False
RiskState.peak_equity: 1479.05      <- a different store, holding a real peak
```

Two stores disagree by construction. The one the veto reads is the blind one.

**Why this is not theoretical:** the realized journal shows a peak-to-trough
drawdown of **−1,852.90** — roughly 18.5% of the 10,000 `STARTING_CAPITAL`
(`constants.py:279`), i.e. the book already ran to nearly **twice** the
constitutional 10% limit, while the monitor can report 0%. Any restart (crash,
deploy, watchdog restart via `qna.py:623`) silently forgets the loss.

### What these mean for the verdict

All four are independent, and they compose into a single failure path:

1. A position is opened with **no stop loss** (C3 — the stop is computed,
   labelled "enforced", and discarded).
2. It can be held through a drawdown the veto **cannot see** (C4 — the peak
   equity is never persisted, so every restart zeroes it).
3. Its stop can be moved on a book whose drawdown is **unmeasurable** (C1 — the
   NaN fail-open in `can_modify_position`, the same bug the hardening comment
   at `manager.py:703-707` was written to prevent).
4. And the sizing path has **already** put 17 same-symbol positions into one
   afternoon for −1,436.98 (C2), which is 727× the entire book's net profit.

Item 4 is the difference between a theoretical and an observed failure. The
other three describe ways a loss could escape the controls; the 17 BTC
positions are a loss that did, at a magnitude the controls demonstrably did
not constrain.

All four were live before this audit, and **none is fixed by anything in this
session**. They strengthen the NO-SHIP conclusion rather than complicate it:
even if the statistical evidence were favourable, the risk layer would not
currently capture the loss it exists to prevent.

---

## What this session added

Four findings that make the verdict harder to argue with, none of which soften it.

**1. Strategy attribution is structurally impossible.** 2,375 `signal_context`
rows carry **11** tickets. **0 of 723** trades have a counterpart within the
join's price band. The `_magic_map` (`autonomous.py:1297`) covers 4 names while
**0 of 85** registered strategies have a mapping, so 706 of 723 rows carry magic
`888888`; and `link_signal_to_ticket` (`journal_sync.py:291`) matches on an
absolute `ABS(entry_price - x) < 0.001`, which is below one tick on gold and
~10,000× below one tick on bitcoin.

Consequence: **the system cannot say which strategy produced a trade.** 78 of 85
registered strategies have never traded. Any claim about which strategy has an
edge is unverifiable by construction — not by sample size, but by missing
instrumentation.

**2. `unknown` is the largest losing bucket, and it is unattributed.** 167 rows
(23%), 65 measured, PF **0.866**, net **−229.21**. The only large bucket that
loses money.

**3. Win rate inverts the ranking.** `unknown`'s win rate (44.6%) *beats*
`ensemble`'s (37.0%) while its PF is far worse (0.866 vs 1.473). Ranking by win
rate selects the losing bucket. Averaging wins are smaller than averaging losses.

**4. Profit concentration — stated correctly, because the obvious framing is
wrong.** 5 trades of 262 produce **139.7%** of `ensemble` net P&L. Without them:
PF 0.812, net **−178.65**.

It is tempting to call >100% concentration a statistical anomaly. It is not.
Resampling 262 trades i.i.d. from the same empirical P&L pool (which preserves
the fat tails) produces a top-5 share above 1.397 in **31.9%** of 20,000 draws.
Fat-tailed trade P&L generates this routinely; it is not evidence of
cherry-picking, and presenting it that way would be an overclaim.

The damning fact needs no null model: **the same 257 remaining trades lose
money.** The fragility is a statement about robustness — the result is not
insensitive to five observations — not about statistical improbability.

## The 364 unmeasured exits — in two populations

Not repaired, and honestly not repairable. The population is **364**, and it is
two different failures, not one. `measure_oos_evidence.py:369-370` splits it:

- **224 rows: `close_time IS NULL`** — never produced a close deal at all.
- **140 rows: `close_time IS NOT NULL`** — closed, but MT5 never priced the
  exit. These 140 were written in a **two-minute window** (92 at 01:20, 48 at
  01:21 on 2026-08-08) while their open times span four days — one bulk
  reconciliation, not 140 trades.

Only the 140-row half supports the bulk-reconciliation story. An earlier
version of this section headed the section "The 140 unmeasured exits" and
attached that analysis to the whole population, silently dropping the 224. The
code that wrote them no longer exists. The fix prevents recurrence; **it does
not repair history.**

`sum(pnl)` over the 364 unmeasured rows is exactly **0.0**, so they do not move
the profit factor in either direction. Any claim that they inflate or deflate
the PF is false.

## What the audit did fix

Real defects, verified by execution rather than inspection:

- One entry point. `run_qna.sh`, `launch.sh`, `launch.bat`, `Dockerfile CMD` and
  `pyproject.toml:117` all invoke `qna.py`.
- **445 of the 454** modules that looked dead import cleanly when called. Of
  the 9 that do not, exactly **one** is a real defect (`trading_loop.py`, stale
  `AutonomousAgent` rename) and it is already guarded with an honest 501 naming
  the real alternative. **Zero silently-broken capabilities** — *in the import
  graph; see C1–C4 for what execution inside the risk layer revealed.*
- ~~A dashboard page calling a route that does not exist~~ — **this was my own
  error, twice.** `83683dda` "fixed" a typo by repointing the page from
  `/api/trade-history` (which exists as a Next.js handler) to
  `/api/trading/history` (which does not), turning working code into a 404.
  Caught in the final review and reverted in `b18500bf`.
- **An unmeasured portfolio rendering as `$0.00`.** The backend returns a
  zero-filled object from a bare `except Exception`, so `total_value: 0.0` means
  either a dead ExchangeManager or a genuinely empty account. Verified live:
  `broker-account` reported **$10,234.60** while `summary` reported **0.0** at
  the same instant. Now renders `—`.

**None of this is evidence of an edge.** The audit fixed protections that could
not fire and data that was misrecorded. It did not produce, and was not
attempting to produce, a validated trading signal.

## What would change this verdict

Not a code change. Evidence — and four risk-layer fixes:

1. **Fix all four criticals.** A stop loss that is applied rather than
   discarded (C3); a drawdown monitor that persists its peak (C4); a
   position-modification veto that cannot pass on NaN (C1); and a position
   sizer that cannot open 17 same-symbol positions in three seconds (C2).
   Until all four are closed the risk layer is decorative, and the fourth is
   not theoretical — it already cost 727× the book's net profit in one day.
2. **Attribution that works** — per-strategy magic numbers, no silent default.
   Until a trade traces to the strategy that produced it, no strategy claim is
   checkable, and the 17 BTC positions cannot be attributed to anything.
3. **A pre-registered OOS fold large enough to resolve the question.** 131
   trades cannot; the CI at 131 still spans both 1.00 and 1.30. The split
   point must be fixed and declared before the run, with an embargo.
4. **An edge that survives its own loss cluster.** Every headline number here is
   a near-cancellation between one −1,436.98 afternoon and a +1,634.67 rest of
   book. Removing that afternoon yields PF 2.213 — and removing 5 profitable
   trades yields PF 0.812. A book whose sign flips on either one of those is
   not a measurement of anything.

## Confidence

**High** that the gate must remain shut. Both CIs contain 1.00; the OOS point
estimate sits at 1.00; the split point was never pre-registered and 3.1% of
arbitrary splits pass; the in-sample edge does not survive multiple-testing
correction and does not survive removing five trades; 78 of 85 strategies have
never traded; and four independently-verified critical defects mean the loss
controls would not fire as designed — one of which has already produced a loss
727× the book's total gain.

**Low** confidence in any statement about *which* strategy might work — the
system cannot currently attribute a trade to a strategy.

## Honest limits of this verdict

- The bootstrap assumes i.i.d. trades. Real trades are serially correlated and
  the journal contains at least one bulk event, so these intervals are
  **optimistic**. A cluster-robust interval would be wider, not narrower.
- The OOS figures (PF 0.998969, 131 trades) were **not recomputed** this
  session; they are carried from `scripts/measure_oos_evidence.py` and the
  README. I verified the README's realized-book table reproduces exactly, but I
  did not independently re-derive the OOS split.
- The 445 lazily-imported modules were shown to be *importable*, not
  *reachable from a user action*. Reachability remains undetermined — and C1/C2
  are a reminder that importability is not the same as correctness.
- C1 and C2 were verified by direct execution of the guard objects and by
  reading the exact lines. Neither was verified against a **live broker
  session**, which is forbidden. Whether a real MT5 account would in fact
  accept a naked order is therefore unverified.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
