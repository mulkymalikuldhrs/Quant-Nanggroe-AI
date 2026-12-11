ARCHIVED 2026-11-24 — superseded by CANONICAL.md

⚠️ TIER 5 — read hearsay; CANONICAL.md is authoritative

# Risk Constants — Verified, With a Retraction

**Date:** 2026-09-28
**Sources:** `quant_nanggroe/engine/risk/constants.py`, `quant_nanggroe/config/settings.py`,
`quant_nanggroe/engine/risk/manager.py`. All values read from source, not from memory.

## RETRACTION — "runtime uses 2% daily / 10% weekly" was WRONG

I have repeated that claim all session. It is false on the weekly figure.

| Limit | SOUL.md (constitution) | Code default | Verdict |
|---|---:|---:|---|
| Daily loss | **2%** | **2.0%** (`settings.py:121`) | **AGREES** (was 1% — see below) |
| Weekly loss | 3% | **3.0%** (`settings.py:127`) | **AGREES** |
| Max drawdown | 10% | 10.0% (`settings.py:133`) | **AGREES** |

**CORRECTION.** An earlier revision of this file claimed "There is no 10%
weekly limit. The code says 3%." That was wrong. The 10% weekly limit is real
and is supplied by `config/risk_config.json`, not by `settings.py`. See the
override section below.

### The real risk state: a live override file supersedes the constitution

`config/risk_config.json` (mtime 2026-09-25) exists and `constants.py:42-64`
`_reload_from_risk_config()` reads it at import and **overwrites the
constitutional settings**, then re-derives the kill-switch thresholds from the
overridden values. Verified by running `scripts/verify_risk_constants.py`
against the real package.

| Limit | `settings.py` (constitution) | `config/risk_config.json` | **Effective at runtime** | Kill threshold (0.8x) |
|---|---:|---:|---:|---:|
| Per trade | 0.5% | 0.5% | 0.5% | — |
| **Daily** | 2.0% | **2.0%** | **2.0%** ✅ agrees | **-1.6%** |
| **Weekly** | 3.0% | **10.0%** | **10.0%** ⚠️ 3.3x looser | **-8.0%** |
| **Drawdown** | 10.0% | **15.0%** | **15.0%** ⚠️ 1.5x looser | **12.0%** |

**The daily limit the owner set to 2% is correctly in force** — the override file
agrees with it, so no conflict exists on daily loss.

**Weekly and drawdown are NOT in agreement.** The constitution says 3% / 10%; the
override says 10% / 15%, and the override wins at runtime, silently, on import.
The weekly kill switch therefore trips at **-8%**, not the -2.4% the constitution
implies — a 3.3x wider loss band before the breaker fires.

**Correction to an earlier error in this document.** A previous revision stated
"There is no 10% weekly limit. The code says 3%." That was wrong, and it was my
error: I had read `settings.py` and treated it as the effective value, without
checking the override that runs after it. The 10% weekly limit is real. This
document retracts that retraction.

**Unresolved and requiring an owner decision:** either the override file is
brought in line with the constitution (weekly 3%, drawdown 10%), or the
constitution is amended to match it. Not changed unilaterally — this is a risk
policy decision, and it is wider than the daily-limit question that was asked.
`GET/PUT /api/risk-config` writes this same file, so the value is editable at
runtime by the same interface that reads it.

### The daily mismatch is RESOLVED — owner set it to 2% (2026-09-28)

`SOUL.md` declared 1% daily while the code enforced 2.0%. That was the one
genuine mismatch. **The owner has now set the constitutional daily limit to
2%**, so the constitution and the code agree. No code change was required: the
enforced value was already 2.0%, and `config/risk_config.json` independently
sets `maxDailyLoss: 0.02` — the two agree, so the decision is in force.

**This was a loosening, and the record says so plainly:** daily loss exposure
doubled relative to the previous constitution. Because the kill-switch
thresholds are derived as `0.8 x` the limit, the daily breaker moved with it:

| Threshold | At 1% daily | **At 2% daily** |
|---|---:|---:|
| `KILL_SWITCH_DAILY_PNL` | -0.8% | **-1.6%** |
| `KILL_SWITCH_WEEKLY_PNL` | -2.4% | -2.4% (unchanged) |
| `KILL_SWITCH_DRAWDOWN_PCT` | 8.0% | 8.0% (unchanged) |

The daily circuit breaker now permits roughly twice the daily loss before
trips. Weekly and drawdown controls are untouched.

**Still not fixed, and still true:** `GET /api/risk-config` writes these limits
at runtime and the kill-switch thresholds are re-derived from them
(`constants.py:54-64`). A safety threshold is therefore movable by the same
interface that moves the limit it guards. Reconciling the numbers did not
address that.

## The kill switch that fired is NOT the constitutional limit

`manager.py:1410-1413`:

```python
if weekly_loss_pct >= abs(_risk_constants.KILL_SWITCH_WEEKLY_PNL):
    self.kill_switch.activate(
        level=KillSwitchLevel.LEVEL_2,
        reason="AUTO_WEEKLY_LIMIT",
        trigger=KillSwitchTrigger.WEEKLY_LOSS_EXCEEDED,
        auto_activated=True,
    )
```

This snippet is quoted as it read when the bare `activate("AUTO_WEEKLY_LIMIT")`
form was live. It was **corrected**: a bare string in the `level` slot is read
as the level, so the weekly breach was recorded at LEVEL_1 — the only level
that auto-expires at the day boundary — and the halt silently cleared
overnight. Use `level_for_reason(reason)` from `engine/risk/kill_switch.py` for
the canonical mapping (daily→1, weekly→2, drawdown→3, unknown→3).

`KILL_SWITCH_WEEKLY_PNL` is **0.8 x** the constitutional maximum
(`constants.py:136`). The design is deliberate — a comment at `manager.py:1400`
states the intent: fire the switch *before* the hard limit is reached.

| Threshold | Value |
|---|---:|
| `MAX_WEEKLY_LOSS` (hard limit) | 3.00% |
| `KILL_SWITCH_WEEKLY_PNL` (early warning) | **2.40%** |
| `MAX_DAILY_LOSS` (hard limit) | 2.00% |
| `KILL_SWITCH_DAILY_PNL` (early warning) | 1.60% |
| `MAX_DRAWDOWN_PCT` | 10.0% |
| `KILL_SWITCH_DRAWDOWN_PCT` | 8.0% |

**So the switch that halted the fund fired at 2.4% weekly — before the 3%
constitutional limit was ever breached.** The system was more conservative than
its own constitution, not less.

This materially weakens the "risk drift" alarm I have been raising. The fund did
not exceed its constitution; it halted early, by design. I was wrong to present
this as an active live-money exposure.

## What the real remaining issue is

One genuine mismatch: **`risk_max_daily_loss` defaults to 2.0% against a
constitutional 1%.** On a day where the system loses between 1% and 2%, it would
be trading outside its constitution without tripping anything.

Mitigating: the daily kill switch fires at 1.6%, still above the constitutional
1%. So the daily exposure genuinely exceeds the constitution in the 1.0%–2.0%
band.

**Not changed.** This is live money and altering a risk constant is a
constitutional decision, not a code fix. The user must choose which is
authoritative — the document or the default.

## Live-editability (a separate concern)

`constants.py:54-64` reloads these from the UI on every use:

```python
globals()["MAX_DAILY_LOSS"] = float(data.get("maxDailyLoss", MAX_DAILY_LOSS))
...
globals()["KILL_SWITCH_WEEKLY_PNL"] = -0.8 * float(globals()["MAX_WEEKLY_LOSS"])
```

**The kill-switch threshold is derived from a value settable through
`/api/risk-config`.** Someone with UI access can raise `maxWeeklyLoss` and the
kill switch moves out with it, proportionally. No persisted
`data/risk_config.json` was found, so the defaults are in force right now.

This is a design risk worth a decision: a safety threshold should not be
freely movable by the same interface that moves the limit it derives from.

## Also worth noting

`manager.py:1405` reads constants via `_risk_constants` at point of use rather
than an import-time binding, with a comment explaining that import-time
bindings go stale after `reload_risk_constants()`. That is correct and
deliberate — the live-edit path would otherwise be silently ignored.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:18:18 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
