> **TIER 2 — policy; contains no measurements. Measured state lives in `TRUTH.md` (Tier 1).**

# CANONICAL.md — policy and constitutional limits

> **No P&L figure in this document may justify real capital.**

This file states **policy**: what the system is permitted to do, the limits that
bound it, and the fail-closed rule that governs every one of those limits.

It deliberately contains **no measurements**. Counts, balances, and performance
figures live in [`TRUTH.md`](TRUTH.md), which is generated from disk by
`scripts/verify_truth.py` and must never be hand-edited. If you want to know
what the system currently *is*, read `TRUTH.md`. If you want to know what it is
*allowed* to do, read this file.

**Authority order:** `TRUTH.md` (measured) → this file (policy) →
[`docs/AUTHORITY.md`](docs/AUTHORITY.md) → everything else (claim).
See [`docs/AUTHORITY.md`](docs/AUTHORITY.md) for the full table.

---

## 1. The fail-closed principle

**When a check cannot be completed, the system does not proceed. It denies.**

This is the single most important rule in this repository, and it is not
negotiable by an agent, a prompt, a configuration value, or a document.

Concretely:

- Any error resolving, parsing, or validating evidence produces **a denial with
  an explicit reason code** — never a raise-to-crash, and never an inferred
  permission. `quant_nanggroe/engine/risk/trading_permission.py:1-11` states this
  as the module's contract.
- **Absence of evidence is a denial, not a neutral.** An empty strategy map, a
  missing evidence file, or an unreadable journal blocks trading. It does not
  default to allow.
- **A component that cannot function must fail visibly, not silently degrade
  into a plausible-looking substitute.** `HedgeFundBridge.get_signal()` raises
  rather than returning a fabricated signal — that is the correct shape for
  this rule, and it is the correct shape precisely because it is inconvenient.
- **A gate that cannot fire is worse than an absent gate**, because it buys
  false confidence. Any new protection must be proven to fire on a
  deliberately-broken input before it is documented as present. Where this
  repository has a check that reads as present but is unreachable, it is
  recorded in [`docs/GAPS.md`](docs/GAPS.md) rather than in this file.

**Anti-goal.** The failure mode this rule exists to prevent: a stack that looks
armed, passes its checks, and quietly does nothing. `STATUS_INDEX.md` documents
several such cases found by measurement.

---

## 2. The trading permission gate

**This gate is SHUT. No strategy may trade real capital.**

A strategy is permitted to trade only if it appears in
`data/trading_permission.json` under `"strategies"` with evidence that clears
both floors. The map's contents are measured in `TRUTH.md`; policy is deny-by-default: an entry is evidence only when it has passed the v2 walk-forward gate, and entries lacking v2 evidence must not be treated as permission.

| Constant | Value | Location |
|---|---:|---|
| `MIN_OOS_PROFIT_FACTOR` | **1.30** | `quant_nanggroe/engine/risk/trading_permission.py:31` |
| `MIN_OOS_TRADES` | **200** | `quant_nanggroe/engine/risk/trading_permission.py:33` |
| `MAX_PLAUSIBLE_OOS_TRADES` | 1,000,000 | `trading_permission.py:36` |
| Evidence file | `data/trading_permission.json` | `trading_permission.py:74` (`PERMISSION_FILENAME`) |

Two properties are constitutional and must not be weakened:

- **These thresholds are constants in code.** They are deliberately *not*
  derived from `/api/risk-config`, which is writable at runtime. A safety
  threshold must not be movable by the same interface that moves the limits it
  guards (`trading_permission.py:8-11`).
- **Meeting the floors is necessary, not sufficient.** A 1.30 profit factor over
  200 trades is still not proof of an edge. The evidence file says so itself
  (`data/trading_permission.json`, `promotion_criteria.note`). Promotion is a
  human decision recorded against real out-of-sample evidence — never a
  configuration change, never a prompt, never an agent decision.

**Who may lift this gate:** the repository owner, explicitly, with the evidence
attached. **Who may not:** any agent, any model, any automated loop, and this
document.

---

## 3. Constitutional risk limits

These bound the size of a loss. They do not make a losing strategy profitable —
a strategy that meets none of §2 may still never trade, and these limits only
apply to trades that have already been permitted.

**These are not one thing.** The tier is load-bearing, and the previous text
got it wrong in a way that mattered: it called a runtime-editable value
constitutional. Two tiers govern these limits, and the code says the same
(`constants.py:7`, `:17`).

### 3a. Constitutional — fixed policy ceiling, tightenable only

The four loss/risk ceilings. They come from the environment via Settings, and
the `le` bound on each Settings field is the **ceiling**: an operator or a
config file may set these lower at runtime; nothing below the Settings layer may
set them higher.

| Limit | Default | Default ceiling | Defined |
|---|---:|---:|---|
| Risk per trade | **0.5%** | 2.0% | `quant_nanggroe/config/settings.py:115-120` |
| Max daily loss | **2.0%** | 5.0% | `settings.py:121-126` |
| Max weekly loss | **3.0%** | 10.0% | `settings.py:127-132` |
| Max drawdown | **10.0%** | 20.0% | `settings.py:133-138` |
| Risk tier | `live` | `demo` \| `live` | `settings.py:139-142` |

Consumed as fractional constants at `quant_nanggroe/engine/risk/constants.py`:
`MAX_PER_TRADE` (`constants.py:177`), `MAX_DAILY_LOSS` (`constants.py:182`),
`MAX_WEEKLY_LOSS` (`constants.py:187`), `MAX_DRAWDOWN` (`constants.py:192`).

Backward-compatibility aliases (also in `constants.py`):
`MAX_RISK_PER_TRADE` (`constants.py:419`), `MAX_DAILY_LOSS_PCT` (`constants.py:411`),
`MAX_WEEKLY_LOSS_PCT` (`constants.py:412`), `MAX_DRAWDOWN_PCT` (`constants.py:413`).

**The ceiling is enforced, not merely declared.** `_CONSTITUTIONAL_CEILINGS`
(`constants.py:67`) reads each `le` bound off its Settings field
(`_settings_upper_bound`, `constants.py:45`) rather than restating it, so there
is no second copy to drift from the table above. It is applied on both paths
that can move a limit:

- the config-file reload — `_parse_limit` raises above the ceiling
  (`constants.py:244`), which abandons the whole file and leaves the previous
  limits in force, as it already did for NaN and negative values;
- the UI and config write path — `_coerce_override_value` rejects above the
ceiling (`quant_nanggroe/api/routes/risk_config.py:207`). That one function is
  reached by `PUT`, by a hand-edited `risk_config.json`, and by **every**
  per-symbol/per-strategy/per-regime override, so the ceiling cannot be slipped
  past by nesting a value under an override.


This is the `trading_permission.py:8-11` rule applied to the risk side: a safety
ceiling must not be movable by the same interface that moves the limits it
guards. The `ge`/`le` bounds in `settings.py` constrain the setting object; the
reload now constrains the file too.

### 3b. Operator-tunable — runtime configuration, not constitutional

| Limit | Default | Editable range | Defined |
|---|---:|---:|---|
| Max position size | 10% | 5%–50% | `constants.py:198` |
| Max leverage | 3x | 1–10x | `constants.py:203` |
| Max trades per day | 5 | 1–20 | `constants.py:208` |

These are exposure and throughput dials, not loss ceilings. No owner decision
and no `ge`/`le` bound backs them, so **calling them constitutional was never
true of them** and they are described that way nowhere now. They remain editable
through `/api/risk-config` in both directions, bounded by the route's own ranges
(`quant_nanggroe/api/routes/risk_config.py:114`) and the advisory UI guardrail
(`quant_nanggroe/api/routes/risk_config.py:74`). Tightening them is still
fail-closed and supported.

### 3c. Module constants — not live-editable at all

`MIN_RISK_REWARD = 2.0` (`constants.py:316`), `MAX_CORRELATED_POSITIONS = 3`
(`constants.py:318`), plus the per-asset, sector and concentration caps. `PUT`

**Why the tier multiplier is not applied to these.** `constants.py:42-45`: the
constitutional hard limits stay absolute regardless of tier. A demo or lenient
profile must not be able to loosen the ceiling that protects real capital.

---

## 4. Kill switch

Three levels, defined at `quant_nanggroe/engine/risk/kill_switch.py:126-128`:

| Level | Meaning | Line |
|---|---|---:|
| `level_1` | Block new positions | `kill_switch.py:126` |
| `level_2` | Close all positions | `kill_switch.py:127` |
| `level_3` | Full shutdown | `kill_switch.py:128` |

Rules:

- **`level_3` requires approval to deactivate** —
  `level_3_requires_approval: bool = True` (`kill_switch.py:199`), enforced at
  `kill_switch.py:725`. Deactivating a full shutdown is not an automated action.
- **`level_2` carries a longer cooldown** — `level_2_cooldown_minutes: int = 60`
  (`kill_switch.py:198`).
- **`level_1` is scoped to the trading day and may auto-expire**;
  `level_2`/`level_3` drawdown and systemic halts **must not**
  (`kill_switch.py:454-458`). A systemic halt is not cleared by the calendar.
- **An active halt is an operator decision to clear.** A documentation or
  refactoring pass must never clear one. Current state is in
  `data/kill_switch_state.json`.

**`level_2` fires.** Activation of `level_2` or `level_3` calls
`flatten_open_positions` directly (`kill_switch.py:703-704`), so "close all
positions" is executed, not merely announced.

An earlier revision of this file stated that `level_2` was "specified but not
implemented" and cited `kill_switch.py:626` and `:786` as proof that nothing
closed positions. Both citations were wrong: `:626` is a docstring separator
and `:786` is an explanatory comment inside `flatten_open_positions` itself.
The missing call was implemented (`docs/GAPS.md` G-11, RESOLVED), and this file
went on asserting the defect as current policy. That is §1's failure mode in
the document meant to prevent it: a constitutional file that reads as
authoritative while stating something the code contradicts.

---

## 4a. Account identity on the order path

**Policy.** QNA must never place an order against an account it has not
positively identified, and must never trade the funded account at all — not
analysis of its live balance included on any automated path.

**Why it is policy and not a setting.** The account identity check was removed
on 2026-08-20 by the mandate to *"trade whatever account is already logged into
the MT5 terminal"*, which fixed wrong-account trades and replaced the check with
nothing. Measured afterwards: login `214157` had **two references in the entire
codebase**, both in its own ledger row. A safety property that depends on an
operator remembering to check a gate is not a safety property.

**How it is enforced.** `engine/execution/account_policy.py`, fail-closed, at
three independent points:

| # | Location | Why there |
|---|---|---|
| 1 | `builder.py` `partition_accounts` | before any broker is constructed |
| 2 | `builder.py` `evaluate_account` | covers the config-yaml fallback |
| 3 | `mt5_broker.py` `place_order` | **survives a caller that bypasses the builder** |

Point 3 is the one that matters. A check at the factory catches today's callers;
a check at `order_send` catches tomorrow's, including code added by someone who
never read the factory.

**Standing rules.**

- The built-in deny of login `214157` and server substring `fundedelite` is
  **not** configuration. It has no environment override.
- **An allowlist entry never lifts a deny.** `QNA_TRADABLE_ACCOUNTS` cannot
  re-enable a denied account. The refusal reason says so explicitly.
- The server deny is **substring and case-insensitive**, so a re-registered
  login under a new number is still caught.
- With nothing configured, **no account is tradable** and an explicit
  `logger.error` names `QNA_TRADABLE_ACCOUNTS`.

`GET /api/accounts/ledger` returns `tradable`, `policy_status` and
`policy_reason` per row. A control the operator cannot see is a control they
cannot verify.

---

## 4b. Prop-firm evaluation rules

**Policy.** The evaluation rules of a funded account — no weekend holding, a
minimum holding time, no hedging, a scalp-profit cap, a per-symbol daily risk
cap, a static drawdown floor, a daily loss cap — are **constraints on what QNA
will recommend, never advisory**. A setup that violates one is not printed.

**Why they are vetoes and not warnings.** The firm closes the account rather
than complaining. A warning is a control the system is free to ignore, and this
repo has already shipped one exactly like that: `utils/time.is_market_open`
implemented the weekend check correctly, was correct, and had **zero callers**
— and was unreachable at its own default, since `MarketType.CRYPTO` sets
`weekends=True` and the guard reads `not schedule["weekends"]`.

**Where they live.** `engine/risk/prop_rules.py`, invoked from
`ConstitutionalRiskGuard.check_trade` as Check 8, before the approval.

**Four rules that are not negotiable:**

1. **An envelope may only tighten, never loosen.** Where the prop envelope binds
   more strictly than a constitutional constant, the envelope governs and the
   refusal says so. `MAX_DRAWDOWN_PCT` was **not** edited to achieve this; a
   test pins it at `0.1`. Amounts are **dollars**, not percentages — a
   percentage limit silently loosens against a fixed dollar floor as the
   balance falls.
2. **Fail closed.** A rule that cannot be measured **blocks** and names itself.
   An unmeasured input is not a compliant input.
3. **Not-applicable is not unmeasured.** Each rule declares a lifecycle stage.
   Min-hold and scalp-cap govern an *exit*; evaluating them at entry would make
   the holding time of an unopened position "unknown", and fail-closed would
   then refuse every order forever — a deadlock wearing a safety badge. A rule
   at the other stage reports "not applicable", which is a third state
   distinct from both "passed" and "could not measure".
4. **Unconfigured means inert, not passing.** With no
   `QNA_PROP_ENVELOPE`, the rules are dormant and `/health` reports
   `prop_rules.configured: false` in those words. A malformed value disables
   the **whole** envelope, because a half-parsed one can only ever be looser
   than intended.

**Known incomplete — do not read as enforced.** As of `5afb4e0b` the module is
proven but **dormant**: no envelope is configured, and the EXIT-stage rules have
no caller on any position-closing path. Only the five ENTRY-stage rules fire
today. `/health` is the authority on what is live.

---

## 5. What the system must never do

These are prohibitions, not aspirations. Each has broken at least once in this
repository's history.

1. **Never fabricate, simulate, or mock a trade signal.** Fail closed instead.
   `HedgeFundBridge.get_signal()` is the reference implementation.
2. **Never place a real order without passing §2.** The empty permission map is
   a denial, not a default.
3. **Never write a trade outcome that was not observed.** The journal schema has
   no honest "unknown," and its absence caused exits to be booked as zero-P&L
   losses. A missing valuation must be recorded as unresolved, never as `0.0`.
4. **Never report a performance figure that no command reproduces.** If a number
   cannot be regenerated from the tree, it does not belong in a document — and
   especially not in one that reads as authoritative.
5. **Never let an agent widen a limit, disable a gate, or clear a halt.**
6. **Never treat "the dashboard renders" as "the system works."** Several UI
   surfaces in this repo display hardcoded values that no backend call backs.
7. **Never document a capability that is dead, stubbed, or unreachable.** Every
   such case is a line item in [`docs/GAPS.md`](docs/GAPS.md), not a feature
   list.
8. **Never let an allowlist override a denylist for a safety-critical
   account.** "Someone added the funded login to the allowlist to fix a
   refusal" is the realistic failure mode, so the deny wins and the reason
   says so. This generalises: a safety denial is not a default that
   configuration may override.
9. **Never ship a rule that cannot fire, and never let a rule's *name* carry a
   claim it does not support.** `ensemble_trades` was a bucket of 523 rows —
   100.0% of them carrying the legacy default magic for 81 of 85 registered
   strategies — reported under a key that read as a strategy result. Two
   separate failures: the arithmetic counted unattributable rows as attributed,
   and the *key name* asserted what the value did not. Renaming the key, not
   just correcting the value, is what stopped the claim.
10. **Never enforce identity at only one layer.** Identity checked at the broker
    factory is bypassed by the first caller that constructs a broker another
    way. The lowest layer that opens risk is the one that must refuse.
11. **Never treat "the code exists" as "the control works."** Each of the
    following was present, correct, tested, and inert: the weekend check (zero
    callers, unreachable at its own default), `LiveModeGuard` (zero callers), a
    hedge rule whose triggering state was unreachable by construction. A
    protection that reads as present but cannot fire is **worse than an absent
    one**, because it is a comment about safety that an operator will trust.

12. **Never treat "nothing imports it" as "it is dead."** This is the exact
    inverse failure of #11, and it is how a live module gets deleted. A module is
    reachable here through at least five mechanisms, and an import scan sees
    one: relative imports and package re-exports; registry decorators;
    string-keyed `importlib` dispatch; string registries mapping a name to a
    dotted path; and paths assembled at runtime from config. A tool that reports
    a module as unreferenced has established *only* that no `import` statement
    names it. Before deleting anything, the caller has to be demonstrated
    absent by other means, and the reasoning recorded in
    [`docs/GAPS.md`](docs/GAPS.md).

    Note the symmetry with #11. A control that looks present but cannot fire is
    dangerous; a capability that looks dead but is live is equally dangerous.
    Both are resolved by the same discipline — prove the behaviour instead of
    inferring it from structure.

---

## 6. Change policy for this file

- This file is **hand-written** and must **agree with the code it describes**.
  Every value above carries a `file:line`. If the code changes, this file is
  wrong until it is updated in the same change — that is the point of citing
  lines.
- **`TRUTH.md` must never be hand-edited.** It is generated; a hand edit is
  destroyed by the next `python scripts/verify_truth.py`.
- Numbers do not live here. If you find a performance figure in this file, it is
  a bug in this file — move it to `TRUTH.md` and cite the command that
  produces it.
- The ship verdict is in [`docs/SHIP_REVIEW.md`](docs/SHIP_REVIEW.md). The gap
  register is [`docs/GAPS.md`](docs/GAPS.md).
---

## Appendix A: Tier-5 doc retraction register

| File | Contradiction |
|---|---|
| [`docs/archive/retracted-tier5/FINAL_STATUS_REPORT.md`](docs/archive/retracted-tier5/FINAL_STATUS_REPORT.md) | Asserted "ALL 10 CRITERIA SATISFIED" and "LIVE ON REAL CAPITAL" while §2 states gate is SHUT; claimed kill-switch active and MT5 connected (canonical: level 0 inactive, IPC initialize:false). |
| [`docs/archive/retracted-tier5/CONFIG.md`](docs/archive/retracted-tier5/CONFIG.md) | Claimed "$1M capital, 7 strategies" while §2 states 0 strategies admitted; claimed risk limits contradicting §3a ceilings. |
| [`docs/archive/retracted-tier5/DEPLOY.md`](docs/archive/retracted-tier5/DEPLOY.md) | Instructed starting server/daemon and "all 15 endpoints return 200" while §2 states gate is SHUT and §1.3 requires fail-closed denial. |
| [`docs/archive/retracted-tier5/QUICKSTART.md`](docs/archive/retracted-tier5/QUICKSTART.md) | Instructed `python qna.py --mode auto` implying live automated trading while §2 states gate is SHUT. |

Remaining Tier-5 docs at root carry a `⚠️ TIER 5` banner and are read-hearsay; see §Authority order above.
## CORRECTION 2026-10-23
- Permission map is no longer empty; contents measured in TRUTH.md. Gate remains SHUT pending v2 evidence and account identity.

## 7. Current measured state

Pointer only. All measurements live in `TRUTH.md`, generated by
`python scripts/verify_truth.py`. No figures are restated here.

## 8. Documentation governance

New files under `docs/` require a `.gitignore` whitelist entry. Strikes are
preserved with dated corrections; nothing is silently overwritten.

<!-- Session 2026-10-28: Docs updated per session changes -->


<!-- Updated 2026-10-30 02:07:44 -->

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:18:18 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
