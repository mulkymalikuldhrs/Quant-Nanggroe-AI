> **TIER 4 — register of defects and verdicts; every figure states how it was measured. Not a source of truth — a map to one.**

# Quant Nanggroe Algorithmics — SHIP_REVIEW.md — is this ready to ship?

> **Status note 2026-11-25:** The measurements in this report are tied to commit `6ea0a2bf` and are historical evidence, not a fresh audit of the current local `reconstruct_rust` worktree. Use `plan/UNIFIED_MASTER_PLAN.md` §§37–38 for the current audit sequence; re-run each relevant measurement before treating any figure as current. Capital remains NO-GO under `CANONICAL.md`.

> **Status note 2026-12-02:** Still NO-GO — this note changes no verdict and re-runs no measurement. Since `6ea0a2bf`, the dashboard request path was consolidated into one middleware gateway (`dashboard/src/proxy.ts`) and 105 per-route fetch proxies were deleted; `readiness` remains a deliberate local probe with a fail-closed `CAPITAL: NO-GO` fallback; kill-switch reads accept schema v2 (`global.status`) and legacy layouts, and unreadable state is reported unknown, never inactive. Evidence: `plan/reports/dashboard_gateway_consolidation.md`; `STATUS_INDEX.md` §20 records the change. The figures above remain the `6ea0a2bf` measurements and must be re-run before reuse.

> **Status note 2026-12-04:** Still NO-GO — this note changes no verdict and opens no admission gate. Two changes landed: the drawdown risk unit is now bound to Rust at ABI v2 with fail-closed null-handle behavior, but its measured FFI path is **2.093× slower** than Python (contract/testability only); and categorized logging (master plan §51) is live across backend, dashboard, and CLI, with retention/export/follow and a coverage gate. Neither can admit a strategy. The refreshed 115-strategy campaign passes the full gate **0 times**: best full PF is `elder_triple_screen` 2.659 on only 26 trades; best holdout Sharpe is `market_anomalies` 1.016, but its full-sample PF is 0.9037 on 268 trades. Evidence: `STATUS_INDEX.md` §22, `docs/LOGGING.md`, `docs/GAPS.md` G-105, `data/strategy_campaign/campaign.json`. The figures in the body above remain the `6ea0a2bf` measurements.

> **Status note 2026-12-11 — four claims below are retracted:** (1) "16 broken imports" / "16 phantom imports": `scripts/check_imports.py` exits **0** (`check_imports: clean -- no module imports an undefined package name`, run 2026-12-11); the claim is historical. (2) The 2026-10-23 correction line "Permission map now holds admitted strategies" is **false**: `data/trading_permission.json` has `"strategies": {}` and the registry holds 116 rows / 96 CANDIDATE / **0 admitted**. (3) The 723-row and 364-row journal populations are **not on disk**: the canonical `quant_nanggroe/data/qna_trade_journal.db` holds 146 rows (10 closed); `data/qna_trade_journal.db` is a 0-byte file. No document may quote 723/364-row P&L as current. (4) "83 of 85 registered strategies" is superseded: 116 registrations, all measured under evaluator v5 (`results/gate_status.json`, 2 screen passes, 0 admissible). Capital remains **NO-GO**; nothing here opens a gate.

**Question asked:** is this ready to ship as an autonomous quant / hedge fund?

**Verdict: NO. Not ready. Not close.**

Not ready to trade real capital. Not ready to be described as autonomous. Not
ready to be described as a hedge fund. The gap is not "a few bugs before launch"
— it is that the central claims of the product are either unmeasured or, in
several cases, fabricated by the code itself.

This verdict is built on measurements taken against commit `6ea0a2bf`. Each
figure states how it was measured. Evidence: [`docs/GAPS.md`](GAPS.md) ·
[`STATUS_INDEX.md`](../STATUS_INDEX.md) · [`CANONICAL.md`](../CANONICAL.md).

---

## 1. The three findings that decide it

### 1.1 No strategy has permission to trade, and none can earn it

| Gate | Required | Measured | Verdict |
|---|---:|---:|---|
| Out-of-sample profit factor | **1.30** | **0.999** | **FAIL** |
| Out-of-sample trade count | **200** | **131** | **FAIL** |
| Strategies admitted | ≥ 1 | **0** | **FAIL** |

Thresholds: `quant_nanggroe/engine/risk/trading_permission.py:21` and `:23`.
Evidence file `data/trading_permission.json` has `"strategies": {}` — empty on
purpose, which denies every strategy.

The best candidate fails walk-forward: **in-sample PF 1.587 / +450.07**,
**out-of-sample PF 0.999 / −0.19 on 131 trades**. Sorted chronologically by
**`close_time`** — that key is load-bearing: sorting by `open_time` instead gives
in-sample PF 1.633 and OOS PF **0.765**. All the profit is in the first half of
the sample. Reproduce with `python scripts/measure_oos_evidence.py`.

**This is not a near-miss.** A PF of 0.999 is a coin flip. The gate is not
failing narrowly; it is failing because there is no measured edge to gate.

### 1.2 83 of 85 registered strategies had never been measured (dated snapshot)

`@StrategyRegistry.register`: **87** decorators across **85** live files at this
review's commit. TRUTH.md reported **116 decorators / 114 live files** on
2026-12-10; use that generated count for current totals.
Direct journal query: only **`aroon` (8 rows)** and **`smc` (22 rows)** appear in
both the registry and the journal. Both samples are far too small to conclude
anything. `ensemble` (523 rows) is not a registry key, and **167 rows (23.1%)
are attributed to `unknown`** — genuinely unattributable.

**The strategy registry is a code inventory, not evidence of capability.** Any
document or presentation leading with "85 strategies" is describing files on
disk, not validated strategies.

### 1.3 The execution agent has no execution path

**This was the most serious defect in the repository. Its fabrication half is
now fixed; its execution half is not, and the fix must not be read as closing
it.**

**Was (closed):** `quant_nanggroe/agents/execution/agent.py` built an
`orders_placed` list from its own decisions and stamped every entry
`"status": "SUBMITTED"` with a current timestamp, calling no broker at all. It
reported orders as submitted that were never sent — violating `CANONICAL.md`
§5.1, and corrupting the record of what was traded.

**Now:** `orders_placed` is an empty list (`agent.py:147`); the output reports
`orders_placed: 0`, `broker_contacted: False`,
`execution_status: "NO_ORDERS_TRANSMITTED"` (`:172-174`). Decided-but-unsent
intentions are kept in a separate list that carries no status, id or timestamp.
Proof: `tests/test_execution_agent_order_truth.py` — **11 passed**, and 9 of 11
fail against the pre-fix agent.

**Still open:** closing the fabrication created no execution path. `graph.py`
still imports `ToolNode` and never wires it; the LLM path still sends no
`tools` key; `submit_order` remains a dead tool.

**So the agent is now *honest* rather than *capable*.** It accurately reports
that it placed nothing — a true description of a capability that does not exist.
That is a genuine improvement and it is not a trading capability.

---

## 2. The system cannot do the things it is named for

### 2.1 It is not autonomous

The product is an "autonomous hedge fund." Measured against that word:

- **The assistant is not an agent.** `api/routes/assistant.py:271-300` sends the
  model **no `tools` key** (`nim_provider.py:424-429`); the graph imports
  `ToolNode` (`agents/graph.py:48-51`) and never wires it into the compiled graph
  (`:200-240`). `POST /tools/{tool_id}/execute` returns
  `"executed": False` (`api/routes/tools.py:53-71`). The rule-based `/chat`
  handler *can* close positions (`assistant.py:136`), but only by regex matching
  a 7-entry hardcoded table (`:202-210`) — **a command parser, not an agent.**
- **No backend streaming reaches any client.** No SSE anywhere; the single
  WebSocket (`api/routes/ws.py:436`) carries five market/state channels and no
  assistant channel. Real SSE client code exists at
  `engine/nvidia_nim/client.py:509` with **zero callers**.
- **The hedge-fund vote is wired, but abstains.** `get_signal()` runs a real
  weighted vote across the real registry (95 providers) and returns
  `available=False` with a reason when it cannot vote, so an inert source can
  never read as a neutral verdict. The hardcoded dashboard card claiming
  "providers: 10 / weighted_vote" was deleted. The registry is also resolved at
  API startup, so the bridge health component reports HEALTHY rather than a
  permanent DEGRADED. Measured state is in `TRUTH.md`; see `docs/GAPS.md`
  §G-06/G-07/G-10 (all RESOLVED).

**"Autonomous" and "hedge fund" are both, currently, aspirational.**

### 2.2 A live risk control does not run on the trading path

The COT position guard (`engine/risk/cot_position_guard.py:146`) has exactly one
call site: `engine/agentic/autonomous.py:2549`, inside `run_batch()`. The
default daemon runs `candle_scheduler.py:704` → `pipeline.run()`, which contains
**zero** COT references.

**In the default configuration the COT position guard never executes.** A
protection that reads as present but cannot fire is worse than an absent one,
because it buys false confidence.

### 2.3 The tree contains broken imports of its own modules

~~`python scripts/phantom_gate.py` exits **1** on **16 phantom first-party module
imports** — modules this project imports that do not exist on disk. No install
fixes them.~~ **SUPERSEDED — measured 2026-10-28.**

**CORRECTION 2026-10-28:** `python scripts/phantom_gate.py` now reports
**99 phantom module names across 1236 files, 294 orphans, baseline 99, new 0,
resolved since baseline 0** — and the first-party module scan reports **0 phantom
first-party module names**. The 16-then-15 count in the older text was the
first-party scan before G-03 was resolved; that scan is now clean, and the 99
figure is the accepted baseline of third-party/known names, not a defect.
**This is the gate starting to work, not breaking.** It previously skipped any
import whose top-level package was in `LOCAL_ROOTS`, so
`from quant_nanggroe.<nonexistent> import X` passed silently. That blind spot is
closed and these are now real findings. **A red phantom gate means the tree
contains broken references — silencing it by editing the baseline would hide
the defect.**

Consequences include four silently-dead branches in `qna.py`
(`pipeline.factory`, lines 873/951/967/1096 — all fall back without traceback)
and a registered route that always returns `selected: []`
(`api/routes/strategies.py:124`). Both are recorded in [`docs/GAPS.md`](GAPS.md)
§G-03 (RESOLVED: dead branches deleted) and §G-04/G-05.

---

## 3. What is genuinely solid

An honest review states this too, and it is not nothing:

- **The compile gate passes** — `python scripts/quality_gate.py`: 974 files,
  0 failures.
- **The test suite passes** — 480 passed, 3 skipped, 0 failed.
- **The permission gate works exactly as designed.** It is fail-closed, the
  thresholds are hard-coded constants rather than runtime-writable config, and
  it denied everything when the evidence was absent. **This is the single best
  piece of engineering in the repository, and it is why this review can be
  written from measurements instead of guesses.**
- **The kill switch is real.** `flatten_open_positions`
  (`kill_switch.py:927`) genuinely closes positions at market, is wired at
  `:630`, is idempotent, and — importantly — reports `positions_open = None`
  (**UNKNOWN**) rather than `0` when the broker is unreachable, so a dead broker
  cannot render a clean account.
- **The documentation work in this cycle is real.** The authority order is now
  explicit, and the gates are reproducible.

**None of this constitutes evidence of trading performance**, and that
distinction is the entire point of this review. A green test suite says the code
runs as written. It says nothing about whether the strategy makes money, because
no strategy has been shown to.

---

## 4. What would have to be true to change the verdict

In order. Each is a precondition, not a nice-to-have.

1. **Stop fabricating — DONE (fabrication half only).** The agent reports
   `NO_ORDERS_TRANSMITTED` instead of inventing `SUBMITTED` orders, pinned by
   `tests/test_execution_agent_order_truth.py` (11 passed). **This does not close
   the execution-agent gap** — see item 2.
2. **Give the execution agent a real route to a broker.** `ToolNode` is imported
   but never wired, the LLM path sends no `tools` key, and `submit_order` is a
   dead tool. Either wire one or record that the agentic path does not trade.
   **Still fully open** — an agent that honestly reports placing nothing is not
   an agent that can place something.
3. **Give the risk control a real path.** One scheduler entry point, or the COT
   guard on both paths. A risk system that skips a control in the default
   configuration is not a risk system.
4. **Measure the strategies.** 83 of 85 have never produced a row. Strategies
   without out-of-sample evidence should be visibly quarantined, not counted as
   capabilities.
5. **Fix the 16 phantom imports**, and stop falling back silently in `qna.py`.
6. **Decide the hedge-fund bridge — DONE (wired, not deleted).** Real weighted
   vote over 95 providers, explicit `available=False` abstention, honest health
   probe, hardcoded dashboard card removed. See `docs/GAPS.md` §G-06/G-07/G-10.
7. **Fix the journal integrity defect — PARTLY DONE.** The honest `unresolved`
   state shipped (G-16) and `TRUTH.md` now counts the unmeasured population by
   exit EVIDENCE rather than by the `outcome` label — 364 rows, not the 140
   that the old label-keyed count reported. The two `qna_trade_journal.db` files
   are still separate and remain the open half.
8. **Add a session-boundary flatten.** The kill-switch flatten is reactive; there
   is no end-of-day discipline.
9. **Then, and only then, re-run walk-forward** on clean data and see whether
   any strategy clears PF 1.30 over 200 out-of-sample trades.

**Steps 2-8 are engineering hygiene, not strategy work.** They must land before
the walk-forward result means anything, because until they do the guard coverage
is unknown and the journal still contains unmeasured exits.

---

## 5. Direct answers

**Is this ready to trade real capital?**
**No.** The permission gate is shut, the kill switch is **INACTIVE**
(`data/kill_switch_state.json`: `level:0, is_active:false`), ⚠️ **CORRECTION (2026-10-15):**
an earlier revision of this line said `level_3`, activated 2026-09-30 — that state
is stale. The `level_3` state was a one-time weekly halt from the September drawdown
that **tripped**; it has since reset to `level_0`. See `STATUS_INDEX.md` §4 and
`docs/verdicts/TRADING_CAPITAL_VERDICT.md` for the 2026-10-15 verification against the canonical
tree. MT5 account identity is unresolved. The code enforces this; the correct
action is to leave it enforced.

**Is there a validated edge?**
**No.** Best measured candidate: OOS PF 0.999 against a 1.30 requirement, on
half the required sample size. `edge` — a strategy previously reported with
Sharpe 11.16 — exists in no database and no module.

**Is it production-ready?**
**No.** It contains 16 broken imports of its own modules, a live risk control
that does not run on the default path, a dead subsystem advertised as working,
and an agent that fabricates order confirmations.

**Could it be?**
Yes, and the foundations are not bad — the risk gates are real, the fail-closed
discipline is mostly right, and the tests pass. But "could be" is a multi-month
engineering project that starts with item 1 of §4, not a configuration change.
It is not a launch checklist.

---

## 6. How to re-check this verdict

Every claim here is reproducible. Run:

```bash
python scripts/measure_oos_evidence.py    # OOS PF, trades, realized book, sort key
python scripts/phantom_gate.py            # exit 1 = 16 phantom first-party imports
python scripts/quality_gate.py            # compile gate
python scripts/verify_truth.py            # regenerate the SSOT (TRUTH.md)
python scripts/verify_truth.py --check    # exit 1 if TRUTH.md is stale
```

The verdict changes when the **measurements** change, not when a document does.
If you find a number here that no command reproduces, that is a defect in this
document — see [`docs/AUTHORITY.md`](AUTHORITY.md) for which file to trust.
## CORRECTION 2026-10-23
- Permission map now holds admitted strategies; capital remains NO-GO until v2 evidence and account identity pass.


<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
