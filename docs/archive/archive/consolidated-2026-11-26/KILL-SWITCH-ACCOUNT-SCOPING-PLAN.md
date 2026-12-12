ARCHIVED 2026-11-26 — superseded by plan/UNIFIED_MASTER_PLAN.md §26/§30 and plan/reports/PLAN_CONSOLIDATION_AUDIT_2026-11-26.md (task T16.3)

> **⚠️ TIER 5 — read hearsay: a claim, not a measurement. Verify with `python scripts/verify_truth.py --check`; policy lives in `CANONICAL.md`.**

# Quant Nanggroe Algorithmics — Plan — account-scoped kill switch

**Status: PARTIALLY IMPLEMENTED.**

| Piece | State |
|---|---|
| Risk **equity/persistence** per-account | **DONE** — commit `b44b121c` |
| Kill switch per-account (the plan below) | NOT IMPLEMENTED — this document |
| Opsi A weekly conditional expiry | NOT IMPLEMENTED |

The equity half shipped first because the other two depend on it. Before this,
`_persistence` keys were FLAT (`risk:peak_equity`, no login), so a large
account running first wrote its peak and every smaller account that started
afterwards inherited it — reading a ~99% drawdown against its own equity and
tripping the constitutional limit before placing a single trade. Keys are now
`risk:<name>:<login>` when the login is known; `None` deliberately keeps the
flat key so existing installs resume and an unresolved identity never starts
from a clean-looking sentinel.

**Worth correcting in this plan:** it says the thresholds are the per-account
gap. They are not. `KillSwitchConfig` stores them as FRACTIONS and
`check_auto_activate` compares them against percentages of equity, so a 1.5%
daily limit is already $750 on a $50k account and $7,500 on a $500k one. The
threshold scaling the plan worried about was already correct; the equity STATE
was not. That part is now fixed.

The live halt in `data/kill_switch_state.json` is untouched and must stay that
way until an operator decides. This document is for review first.

## The problem, stated precisely

QNA is already account-aware at the broker boundary:

- `quant_nanggroe/connectors/mt5_broker.py:59-61` attaches to the
  **already-logged-in terminal account** and takes `login` from
  `mt5.account_info()`. `.env` is only a fallback (`:70-75`).
- `quant_nanggroe/engine/execution/account_policy.py` already denies by login
  AND by server, and honours a `QNA_TRADABLE_ACCOUNTS` allowlist.

The kill switch is the one layer that is **not** account-aware:

```
broker connect   ->  evaluate_account(login, server)   [account-aware]
order send       ->  KillSwitch.can_trade()            [ONE GLOBAL FILE]
```

So a loss on account A halts account B, C and D as well, with no per-account
reset. That is fail-CLOSED, which is the safe direction — but it is
over-broad, and it is why one account's problem becomes everyone's problem.

Note what this is **not**: it is not a fail-open. It never lets an order
through that should be blocked. Scoping per account can only ever *narrow* a
halt to the account that earned it. That is the key safety property below.

## Design

### State file shape

Single file, one JSON object, holding a per-account map. Backward compatible
with the current flat shape:

```jsonc
// current (live today — still readable, still treated as GLOBAL)
{"status":"active","current_level":"level_3","activated_at":"...","reason":"systemic"}

// new shape
{
  "version": 2,
  "global":  {"status":"inactive","current_level":"none", ...},
  "accounts": {
     "214157":  {"status":"active","current_level":"level_3","reason":"systemic", ...},
     "372044706": {"status":"inactive","current_level":"none", ...}
  }
}
```

Keyed by `login` (int, stringified), because that is the identity the broker
actually reports.

### The three rules that make this safe

**R1 — a halt with no account key is GLOBAL.**
The live file has no key. It must keep halting everything until an operator
clears it. This is the single most important rule: a missing key must never
mean "unknown, assume fine".

**R2 — an UNREADABLE file is GLOBAL and fails closed.**
`_ks_read` already returns `{"_fail_closed": True}` on corruption
(`kill_switch.py:57-59`). It must apply to every account, not just one.

**R3 — an account key that cannot be resolved is GLOBAL.**
If the broker has not reported a login (terminal not logged in, `login == 0`),
the caller has no identity to check against. Fail closed globally rather than
skip the gate — same reasoning as `plan/archive/docs-audits-2026/REVIEW_2026.md:290-293`.

### Where the change lands

| Site | Change |
|---|---|
| `KillSwitch.__init__` `:307` | accept `account: int \| str \| None = None`; store `self._account` |
| `_reconcile` `:456` | read v2 shape; apply `global` always, apply `accounts[self._account]` if present |
| `_flush` `:527` | write v2 shape, preserving other accounts' entries |
| `can_trade` `:1471` | `global` inactive AND (no account key OR this account inactive) |
| `can_hold_positions` `:1480` | same scoping |
| `check_auto_activate` `:1353` | pass `account` through to the event |
| `activate` `:565` | stamp `account` on the event and on the persisted entry |
| `deactivate` `:668` | with `account` set, clear only that account; without, clear all |

`configure_kill_switch_file` (`:108`) is unchanged — still one shared file, so
the cross-process convergence the repo fought for is preserved.

### Call sites that must pass the account

| Caller | Account source |
|---|---|
| `connectors/mt5_broker.py:204` | `self.login` — already resolved from the terminal |
| `engine/execution/manager.py:418` | needs the login threaded in from the broker |
| `builder.py:70-72` | builds the switch before the broker exists — must stay global until set |
| `engine_production_bridge.py:348`, `live_engine.py:533` | same ordering problem |

**This is the real work.** `ExecutionManager` builds its `KillSwitch` in
`__init__`, before any broker is attached. The account identity is not known
until the broker connects. So the switch must be **settable after
construction** (`set_account()`), or the order must change. That ordering
constraint is the main risk in this plan and it needs to be handled
explicitly, not assumed away.

### The escalation guard

`activate` at `:599-620` has an escalation-only rule: a lower level can never
downgrade a higher shared level. With per-account scoping this becomes
**per-account** — account A going level_1 must not be blocked by account B
sitting at level_3, and must not downgrade B either. The existing single-level
comparison has to become a per-key lookup.

## What I will NOT do

- **Not touch `data/kill_switch_state.json`.** It holds a live level_3 halt.
  Under R1 a keyless file keeps halting everything, so the code change is
  compatible with the file as it stands.
- **Not widen, narrow or reinterpret any risk limit.**
- **Not open the trading permission gate.** It stays `strategies = {}`.
- **Not delete the audit trail.** `deactivate()` must record which account was
  cleared and why, same as today but per-account.

## Tests that must exist before this ships

1. **A halt on account A does not block account B.** The core property.
2. **A keyless file halts every account** (R1).
3. **An unreadable file halts every account** (R2).
4. **An unresolved login halts everything** (R3).
5. **Per-account escalation:** A at level_1, B at level_3 → B stays level_3,
   A's activation does not downgrade B.
6. **Per-account deactivate clears only that account**, and the audit entry
   names it.
7. **`_flush` preserves sibling accounts.** A round-trip through the file must
   not wipe B because A was written.
8. **Round-trip compat:** the live flat file still parses and still halts.
9. **`MAX_...` limits unchanged** — a snapshot assertion that the risk
   constants did not move, since this change must not be able to alter limits.

Each mutation-proved, per repo practice.

## Open questions for the operator

1. **Should a `level_3` on one account still flatten positions on the others?**
   Default answer: no — flatten is account-scoped, because flattening B's
   book because A tripped is the same over-broad harm as blocking B. But it is
   a policy call, not a technical one.
2. **The live level_3 halt.** Under R1 it keeps blocking everything after this
   change. Clearing it is an operator decision
   (`CANONICAL.md:184`), not part of this work.
3. **Is per-account granularity wanted at level_1 too?** Level_1 is a
   daily-limit breach and already auto-expires at the day boundary
   (`kill_switch.py:495-507`). Scoping it is arguably more valuable than
   scoping level_3, and cheaper.
<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
