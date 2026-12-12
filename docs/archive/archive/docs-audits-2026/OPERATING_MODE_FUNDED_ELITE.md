ARCHIVED 2026-11-24 — superseded by CANONICAL.md

# Operating mode for Funded Elite Phase 1 (214157 / CHA16015279)

Date: 2026-10-01 · Repo: `D:\repositories\Quant-Nanggroe-AI-worktree`
Source of rules: `C:\Users\Hi\Desktop\Rules Funded Elite.txt`

> **Verdict in one line: QNA must never open a position on this account, and
> the repo as configured could not open one even if you wanted it to.** Both
> facts matter, and the second is not a safety property you should rely on.

> **UPDATE 2026-10-02 (a) — item 4 of section 7 is now IMPLEMENTED.** The hard
> interlock exists: `engine/execution/account_policy.py` denies the funded
> account by login (214157) *and* by server (`fundedelite`), and is enforced at
> three independent points. The statement in section 3 that there is "no
> identity check on the order path" is now **historical**. See section 8.
>
> **UPDATE 2026-10-02 (b) — no strategy claim is checkable, and the code now
> says so.** Section 9: 72.3% of the journal is collapsed attribution and only
> 4.4% of rows carry a genuine strategy name. This is **permanent**, not a
> defect awaiting a fix, and no strategy performance claim may be made from
> journal history.

---

## 1. Why QNA does not execute trades

Not a bug. A deliberate, documented denial.

`engine/risk/trading_permission.py:92-93` — `data/trading_permission.json`
carries `strategies: {}`, which returns `NO_STRATEGY_VALIDATED` for every
strategy. Measured:

```
ensemble   allowed=False reason=NO_STRATEGY_VALIDATED
smc        allowed=False reason=NO_STRATEGY_VALIDATED
anything   allowed=False reason=NO_STRATEGY_VALIDATED

OPEN RISK:          DENIED -> TradingPermissionDenied
risk-reducing:      ALLOWED -> RISK_REDUCING_PERMITTED
```

The gate is called at `connectors/mt5_broker.py:255`, immediately before
`order_send` at `:269`. The file's own `notes` field states the empty map is
intentional: `ensemble` has OOS PF **0.998969** against a required **1.30**, on
**131** trades against a required **200** (`MIN_OOS_PROFIT_FACTOR` :21,
`MIN_OOS_TRADES` :23).

Risk-reducing actions bypass it by design (`:167-175`). Closing and
tightening stops are never blocked — correct, since refusing to close would
trap the system in losing positions.

The execution path itself is real and wired: `MetaTrader5` 5.0.5735 installed,
`QNA_LIVE_TRADING=1` in `.env`, `order_send` genuinely reached. **Only** the
evidence gate stops it.

### One real defect on that path

`OrderRequest` (`api/schemas.py:84-93`) has **no `strategy` field**. So
`POST /api/trading/order` always submits `strategy_name=None`. Even with valid
OOS evidence in hand, the HTTP path could not name a strategy and would still be
denied. The autonomous pipeline supplies the name; the HTTP route cannot.

---

## 2. Rules that prohibit bot execution

From `Rules Funded Elite.txt`, quoted:

| Line | Rule | Why it forecloses QNA-as-executor |
|---|---|---|
| 140 | **"No bots or high frequency trading"** — *"High-frequency and ultra-short-cycle methods, including micro-scalping that targets tick-level moves or relies on execution timing, are not allowed and can end the account without warning."* | QNA is an automated MT5 client submitting orders on a timer. This is the direct prohibition. |
| 147 | **"One trader, one account"** — *"Account sharing, third-party management and passing services are prohibited."* | Automated management of the account is management by something other than the trader. |
| 142 | **"No latency arbitrage"** | Rules out any strategy that depends on the broker-vs-market price gap. |
| 138 | **Minimum holding time 3 minutes**, scalp = ≤180 s, **$150 scalp profit cap** then breach | QNA has no holding-time enforcement of its own. |
| 144 | **"No weekend trading"** — *opening or closing* Sat/Sun breaches, and a stop/TP filled over the weekend counts | QNA must never be left holding a position into Friday close without human action. |
| 136 | **No hedging, anywhere** | No same-symbol opposite-side concurrent positions. |

A breach is not a warning. Per the dashboard text: **"once flagged profit
passes the cap the account is breached"**, and `can end the account without
warning`. This is not a risk to be managed; it is the account.

---

## 3. The repo is wired to a different broker entirely

| | QNA expects | Funded Elite account |
|---|---|---|
| Account | `372044706` (`live_mode_guard.py:36`) | `214157` / `CHA16015279` |
| Server | `ValetaxIntl-Live2` (`:37`) | Funded Elite MT5, `c`-suffixed |
| Symbols | `EURUSD.vx`, `GBPUSD.vx` | `EURUSDc`, `GBPUSDc`, `XAGUSD`, `XAUUSD` |

Zero references to `214157`, `CHA16015279`, or "Funded Elite" anywhere in the
repo. `LiveModeGuard.verify()` would return
`allowed=False, reason='Account mismatch: expected 372044706, got 214157'` —
**but it has zero callers** outside its own module and `risk/__init__.py`. It is
never invoked on the order path.

`connectors/mt5_broker.py:44-62` is the real problem: it **adopts whatever
account is already logged into the terminal**, with no identity check on the
order path (`account_info()` appears only in `get_balance` :298 and
`get_equity` :346). So the identity protection exists in an unwired class and
does not exist where it would matter. Under the current shut gate this is
harmless. Any change that opens the gate inherits the risk.

`resolve_symbol()` cannot address those symbols either. Its suffix probe
(`mt5_broker.py:139-144`) only generates `.`-suffixed candidates, so on a
`c`-suffixed terminal it finds none and falls through to the bare base name
(`:160`). Measured against a cent-account snapshot it returns `EURUSD` when the
terminal holds `EURUSDc` — and `symbol_select` at `:196` would then raise
`MT5 symbol unavailable: EURUSD`. Fail-closed, which is right, but it means the
connector does not work with this broker at all.

---

## 4. QNA does not model prop-firm rules at all

| Rule | Status in repo |
|---|---|
| Weekend block | `utils/time.py:59` implements it — **zero callers**. Never runs. |
| Min holding time | **No enforcement anywhere.** |
| Hedge detection | **None.** |
| Scalp cap | **None.** |
| Per-symbol daily risk | **None.** |

The weekend check is the instructive one: it was written, it is correct, and
nothing calls it. A protection that reads as present but cannot fire is worse
than an absent one.

---

## 5. The limits are looser than the prop firm's

This is the most dangerous finding, and it is a live risk right now.

At $10,000 starting balance, converting QNA's percentage constants to dollars:

| Constant | Value | In dollars | Prop firm | Verdict |
|---|---:|---:|---:|---|
| `MAX_DRAWDOWN_PCT` | 10.0% | **$1,000** | **$600** | **LOOSER — QNA would keep trading after the account should close** |
| `MAX_DAILY_LOSS` | 2.0% | $200 | $300 | tighter |
| `KILL_SWITCH_DAILY_PNL` | −1.6% | $160 | $300 | tighter |

QNA's daily-loss guards are stricter than the prop firm's. But its **maximum
drawdown limit is $400 looser**. A configuration tuned for a self-funded
account would let the drawdown run to −10% when the account closes at −6%.

Against today's dashboard this is not hypothetical: balance $9,904 with
**$1,126.55 total risk** booked across the day, against a $600 static buffer.

---

## 6. Current status of the account

From the dashboard text:

- Balance **$9,904.28**, equity $10,038.81, today **−$95.72** (20 trades)
- Profit target $11,000 — **$1,096 to go**
- Buffer to static max loss ($9,400): **$504**
- Daily floor $9,700 — **$204 of room left**
- **0 of 3 minimum trading days** — a day counts only if it closes ≥ $100 in
  profit
- Scalp profit so far: $0 of $150
- Trader profile reads "Swing Trader, 30% hit rate, average hold 57 minutes"

Two observations that are arithmetic, not opinion:

1. **$204 of daily room against a $1,096 target.** The account needs 5.4× what
   remains of today's risk budget to reach target on any single day — and only
   a day ending ≥ $100 in profit counts toward the 3 required days. At 30% win
   rate the fastest path is more qualifying days, not a bigger day.
2. **Risk booked today far exceeds what the Live rules allow.** Daily stats
   show GBPUSDc $423.55, XAGUSD $300.80, EURUSDc $280.00, XAUUSD $122.20 —
   the Live per-symbol cap is $200 in a day, and GBPUSDc is 2.1× that. This
   matters *even for manual trading*, because it is the rule the next phase
   enforces.

---

## 7. The correct operating mode

**QNA as analysis and decision-support. You place every order.**

What QNA may do:

- Fetch and cache market data from the terminal you already have open.
- Compute confluence, structure, session context, ATR-based levels, R:R.
- Surface candidate setups with the reasoning attached.
- Journal and post-mortem the trades you actually took.
- Enforce the *decision* rules for you: refuse to flag a setup whose planned
  hold is under 3 minutes, whose planned risk exceeds $200 per symbol per day,
  or whose entry would land in a weekend.

What QNA must never do:

- Call `order_send`, `close`, or any modify function.
- Hold credentials for `214157`, or log into that account programmatically.
- Run unattended across a Friday close.

### The distinction that matters

The rules prohibit **automated execution**, not automated analysis. You remain
the trader who decides and clicks. That is exactly the "genuine discretionary
trading" the minimum-trading-days rule requires, and it is the only reading
under which using QNA here is compliant.

If you want that, the work is real and specific:

1. A **read-only** market-data connector for the Funded Elite symbols, with the
   account identity pinned and *asserted*, never adopted.
2. A **prop-rules module** — weekend block, 3-minute hold floor, $150 scalp
   cap, $200 per-symbol daily risk, $600 static / $300 daily loss — enforced as
   constraints on what QNA will *recommend*. Never advisory, never a warning
   banner; a setup that violates them is not printed.
3. Correction of `MAX_DRAWDOWN_PCT` to 6% for this account's risk envelope.
4. A **hard interlock** so no code path in the repo can reach `order_send` with
   this account configured — the guarantee that survives future edits, because
   it does not depend on remembering to check a gate.

Item 4 is the one that makes this safe to keep building on. Today the only
thing preventing a stray order is a data file. That is one careless edit away
from a live order on an evaluation account.

---

## What was verified, and how

- Gate behaviour: executed `trading_permission` and
  `enforce_trading_permission` directly. Output quoted above.
- Order path: read `connectors/mt5_broker.py:185-283` end to end.
- Schema gap: read `api/schemas.py:84-93` — no `strategy` field.
- Identity adoption: read `connectors/mt5_broker.py:44-62, 296-347`; grepped
  `account_info()` in that file — two hits, both balance/equity getters.
- Guard unwired: grepped `LiveModeGuard` across `quant_nanggroe/` — two files,
  neither on an order path.

---

## 8. The account interlock (implemented 2026-10-02)

Section 7 item 4 asked for *"a hard interlock so no code path in the repo can
reach `order_send` with this account configured — the guarantee that survives
future edits, because it does not depend on remembering to check a gate."*

That interlock is now `engine/execution/account_policy.py`.

### The defect it closed

The standing user mandate of 2026-08-20 is *"trade whatever account is already
logged into the MT5 terminal."* That mandate fixed a real problem — orders were
landing on a stale config-yaml account — but it removed the config check
**without adding an identity assertion**. `build_execution_manager` wired every
discovered account as a **live primary broker with an empty password**, and
`MT5Broker.connect()` adopts whatever account the terminal is logged into.

Measured before the fix: login `214157` had **exactly two references in the
entire codebase**, both inside its own row in `data/account_ledger.json`.
Nothing in the order path knew it existed. Logging the terminal into the funded
account was sufficient for QNA to trade it.

`LiveModeGuard` — the class that *did* implement the check, returning
`allowed=False, reason='Account mismatch: expected 372044706, got 214157'` — was
still unwired. It remains so; the policy module supersedes it rather than
resurrecting it.

### How the policy decides

Three statuses: `TRADABLE`, `ANALYSIS_ONLY`, `UNKNOWN`. **Fail-closed** — an
account whose status cannot be determined is not tradable. Layers, most
specific first:

1. `QNA_ANALYSIS_ONLY_ACCOUNTS` / `QNA_ANALYSIS_ONLY_SERVERS` — explicit deny
2. `QNA_TRADABLE_ACCOUNTS` — explicit comma-separated allowlist
3. Built-in default deny: login `214157` **and** server substring `fundedelite`

Two properties that matter more than the mechanism:

- **An allowlist entry does not lift a deny.** Adding `214157` to
  `QNA_TRADABLE_ACCOUNTS` to "fix" a refusal is refused, with a reason saying
  so. An allowlist that quietly overrides a deny list is how a funded account
  starts trading "by accident, because someone added it to the list".
- **The server deny is substring and case-insensitive.** A funded account
  re-registered under a *new login* on the same server is still caught.
  Exact-match would be defeated by the `-Demo` suffix brokers actually use.

With nothing configured, **no account is tradable** and the operator gets an
explicit `logger.error` naming `QNA_TRADABLE_ACCOUNTS`. The previous
behaviour — no policy means trade it — was the defect.

### Where it is enforced — three independent points

| # | Location | Scope |
|---|---|---|
| 1 | `builder.py` — `partition_accounts(discovered)` | every discovered terminal, before any broker is constructed |
| 2 | `builder.py` — `evaluate_account(int(login), _cfg_server)` | the config-yaml fallback, a second entry point |
| 3 | `mt5_broker.py` `place_order` — before `order_send` | the last gate; survives a caller that skips the builder |

Point 3 is the one that makes the guarantee survive future edits. `place_order`
is a broker method, so any path that constructs an `MT5Broker` directly —
bypassing the builder entirely — still hits it.

### The operator can see it

`GET /api/accounts/ledger` now returns `tradable`, `policy_status` and
`policy_reason` per row. Without this the funded account appears as an
ordinary ledger entry, and *"present but deliberately not tradeable"* is
indistinguishable from *"tradeable"* — which is what a silent money bug looks
like from the outside.

### Verified

Five scenarios, measured: unconfigured (nothing wired), allowlist of the three
prop accounts (those three wired, funded refused), funded login added to the
allowlist (still refused), funded server under a new login (refused), and the
`place_order` gate ordering. Mutations **13/13** then **5/5** caught.

### What this does NOT do

This is an account-identity control, not a prop-rules engine. Section 4's list
is unchanged: no weekend block, no minimum-hold enforcement, no hedge
detection, no scalp cap, no per-symbol daily risk. Those are items 2 and 3 of
section 7 and are still outstanding. The interlock guarantees QNA cannot trade
the funded account at all; it does not make QNA a compliant trader on it,
because QNA is not a trader on it under any circumstance.


---

## 9. Strategy attribution: what the journal can and cannot prove (2026-10-02)

Not a prop rule, but it gates every claim QNA makes from its own history, so it
belongs beside the rest of this file.

### The contradiction

Two functions read the same 723-row journal and made opposite claims.
`get_journal_stats` carried the comment *"'ensemble' is a real, profitable
strategy - NOT an attribution failure."* `strategy_scorecard.compute_all_strategies`
reported *"341 of 358 measured rows carry the historical default magic 888888;
the per-strategy split cannot be trusted, and neither can this total."*

Measured, the scorecard was right:

```
rows in the 'ensemble' bucket          523  (72.3% of 723)
of those, carrying magic 888888        523  (100.0%)
rows carrying a distinguishing magic     0
rows with a genuine strategy:symbol comment   32  (4.4%)
```

`888888` was the fallback of `_magic_map.get(name, 888888)` for **81 of 85**
registered strategies. The bucket was never an ensemble result — it was the
absence of one, wearing the most popular name.

### The number that overstated trust

`attributed_trades = total - unknown_attr` counted all 523 collapsed rows as
attributed, reporting **556/723 (76.9%) attributable** when the truth is **33
(4.6%)**. Overstated by roughly 17x.

The 440 rows whose comment is the literal `'qna'` are a pre-fix *default* for
unattributed orders, not a strategy name.

### Current state

`get_journal_stats` reports `collapsed_attribution`, `collapsed_pct` and
`attributable`, and the three buckets partition exactly:
`167 unknown + 523 collapsed + 33 attributed = 723`. The key
`ensemble_trades` was **renamed** rather than merged away — a key named for a
strategy is itself the assertion, whatever its value. `attributable` is a
**majority** test, matching the scorecard's own rule that a portfolio cannot be
more attributable than its least attributable part.

Forward attribution is correct and verified round-tripping through
`_attribute_strategy`: `ensemble`→888888, `smc`→2708173, `aroon`→2292837,
`kaufman`→2577400, `brand_new_thing`→2864947.

**This is not repairable.** The 341 measured rows carrying the legacy magic
cannot be attributed retroactively; the data to do it does not exist. That is
permanent, and the correct state is to disclose it — which is now what the code
does. **No strategy performance claim may be made from journal history**, for
this account or any other.

Commit `7115c5b8`. 7 tests, mutations 5/5 caught with 2 deliberately absent
(one mutates a comment, which no behavioural suite can catch and which
asserting on source text is the anti-pattern this repo forbids; the other was a
duplicate).
---

## What was verified, and how (2026-10-01)

- Weekend check orphaned: grepped `is_market_open` repo-wide — one hit, its own
  definition.
- The symbol-resolution question is settled, and the answer is **no** — see
  section 3. Measured, not inferred: `resolve_symbol()` returns bare `EURUSD`
  against a cent-account snapshot holding `EURUSDc`, so the connector cannot
  address this broker's symbols. Any read-only connector built here needs
  `c`-suffix handling that does not exist yet.
<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
