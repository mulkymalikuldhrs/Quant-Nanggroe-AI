> **ARCHIVED WAVE1_COUNCIL_REPORT.md — do not act on this file at the repo root.**
>
> Agent round report. No successor.
>
> Moved by the 2026-10-02 repo classification. It was reachable from
> nothing: no doc linked to it, no code named it, no script read it.
> Content is preserved verbatim below. Original path: `WAVE1_COUNCIL_REPORT.md`.

---

# WAVE 1 — COUNCIL REPORT (Adversarial Audit of 2026-09-28 Changes)

**Date:** 2026-09-28 · **Mode:** DIRECT EXECUTION (delegation unavailable) ·
**Scope:** the trading permission gate + `/health` semantics changes committed `a5b43372`, `23838d54`, `44414d1b`, `b1721d3a`

> ## ⚠️ PROVENANCE — READ FIRST
>
> The council was dispatched as 3 subagents (`deleg_4e240439`: Agent #9 Execution
> Trader, #20 Security Auditor, #10 Risk Manager). **All three failed** with
> `Custom endpoint didn't respond in time on any of 3 attempts` / `Connection
> error` after ~360s each, having produced **zero tool calls and zero findings**.
> Confirmed at batch completion: `status=failed, api_calls=1` for all three — that
> single call was the failed kickoff itself, so no tool was ever invoked.
> Live transcripts: `cache/delegation/live/deleg_4e240439/task-{0,1,2}.log` (10 lines each).
>
> This is the **19th consecutive** agent failure on provider `kc/kilo-auto/free`
> (18 in the pre-audit fleet, 3 here). Per the skill's Mode B recovery rule, the
> analysis was executed directly in-session against real files.
>
> **The finding below is stronger than a subagent report would have been**: it was
> reproduced by a runnable script committed to the repo, not asserted by a model.
> Per the skill's verification protocol, a batch returning results is
> "unfiltered self-report" — a failing batch is worth less, and this one is
> reproducible on demand via `scripts/fuzz_trading_permission.py`.

---

## Scan coverage (proving the gap was searched, not assumed)

```
order_send / order_check call sites, whole tree : 10 (6 files)
  connectors/mt5_broker.py            :262   GATED (opens)
  exchange/mt5_broker.py              :543   GATED (opens)
  hedge_fund/multipair.py             :198   GATED (opens)
  hedge_fund/execution/orders.py      :209   GATED (opens)
  engine/risk/cot_position_guard.py   :213   ungated — closes positions
  exchange/mt5_broker.py              :608   ungated — TRADE_ACTION_REMOVE (cancel)
  exchange/mt5_broker.py              :739   ungated — TRADE_ACTION_SLTP
  exchange/mt5_broker.py              :792   ungated — close_position(), DEAL
  hedge_fund/portfolio/main.py        :367   ungated — TRADE_ACTION_SLTP
  hedge_fund/portfolio/main.py        :376   ungated — TRADE_ACTION_SLTP

place_order / submit_order / execute_order defs : 55 across 14 files
kill-switch expiry logic      : engine/risk/kill_switch.py:335-363
evidence file tracked in git  : data/trading_permission.json (git ls-files, in HEAD)
adversarial fuzz inputs       : 26 (scripts/fuzz_trading_permission.py)
```

**Only matches / false positives ruled out:** `place_order` is `@abstractmethod`
in BOTH `connectors/broker_base.py:42` and `exchange/base.py:245`, so there is no
shared implementation to hook and the 55 definition sites are not 55 live paths.
`TRADE_ACTION_DEAL` is used for BOTH opening and closing, so MT5 action type
alone cannot classify a site — each was classified by reading its enclosing
function. `exchange/mt5_broker.py:792` is a `DEAL` but is a **close**; treating
the action enum as a proxy would have gated a close and risked trapping the
system in a losing position.

---

### 9. Execution Trader
**Finding:** No bypass exists — the gate covers all four position-opening paths, and the six risk-reducing paths are correctly left open.
**Evidence:** The 10 `order_send` sites above, each classified by reading its enclosing function. `exchange/mt5_broker.py:543` (opens) is gated at line 538, immediately before the send; `exchange/mt5_broker.py:792` (`close_position`) is deliberately ungated.
`ponytail:` The absence of a single choke point is real — `place_order` is abstract in both broker ABCs, so 14 files call order methods independently. The gate lives at the terminal sink because there is nowhere cheaper to put it.

### 20. Security Auditor
**Finding:** The "fail-closed" gate granted trading permission on five malformed evidence files — NaN and Infinity profit factors, `version: true`, `oos_trades: 1e300`, and the padded string `" 1.4 "`.
**Evidence:** `quant_nanggroe/engine/risk/trading_permission.py` (pre-fix) used `float(raw_pf)` / `int(raw_n)` then compared directly. `nan < 1.30` is `False` in Python, so the threshold passed. `payload.get("version") != 1` did not reject `True` because `True == 1`. Reproduced: `scripts/fuzz_trading_permission.py` reported `FAIL-OPEN ATTACKS THAT SUCCEEDED (5)`, exit 1.
`ponytail:` 14 unit tests and 6 wiring mutations were green while the gate was defeatable five ways. The tests measured the cases I thought to write, not the cases an attacker would try.

### 10. Risk Manager
**Finding:** No defect — removing the local `AUTO_EXPIRED` block from `/health` did not remove the only expiry mechanism, but introduced a narrow stale-file reporting window.
**Evidence:** `engine/risk/kill_switch.py:351-363` auto-expires a stale `level_1` and calls `self._flush()` with the comment "Persist the expiry so every proc sees one truth." `can_trade()` at `kill_switch.py:687` calls `_ensure_reconciled()`, and every real money path calls it (`multipair.py:160`, `orders.py:172`, `main.py:344`). `is_active()` (`:274`) is a bare property and does not reconcile — which is exactly why `/health` should read the file, not the object.
`ponytail:` Residual risk is LOW and fail-closed: the stale file is only rewritten when a trade is *attempted*, so `/health` can report `degraded` indefinitely if no order is ever placed. The previous code hid this by self-healing locally, which meant the reporter could contradict enforcement.

### CORRECTION 2026-09-28 (phantom-import audit) — 3 of these 4 are live, 1 is dead

The scan above lists four `order_send` call sites and gates all four. Re-checking
**reachability** rather than mere presence:

| Sink | Live direct importers | Status |
|---|---:|---|
| `connectors/mt5_broker.py:262` | 3 (`engine_production_bridge.py`, `engine/execution/builder.py`, `engine/execution/brokers/mt5_adapter.py`) | **LIVE** |
| `exchange/mt5_broker.py:543` | 2 (`api/routes/market.py`, `exchange/factory.py`) | **LIVE** |
| `hedge_fund/execution/orders.py:209` | 2 (`hedge_fund/execution/__init__.py`, `hedge_fund/portfolio/main.py`) | **LIVE** |
| `hedge_fund/multipair.py:198` | 1 (`hedge_fund/hedge_fund.py`) | **DEAD** |

`multipair.py` cannot import: `hedge_fund/__init__.py:5` states *"Legacy mtf.py /
multipair.py are excluded (they import E:/trading deps)"*, and its line 20-21
import `mtf_framework` (not installed) and `risk_module` (absent from
`hedge_fund/tools/`, which contains `risk_guard.py`, not `risk_module.py`). Its sole
importer `hedge_fund/hedge_fund.py` is itself unimportable, and nothing imports
`hedge_fund.py` — a dead island.

The `multipair` hits in `engine/agentic/autonomous.py:1079,2009` and
`engine/journal_sync.py:23,30` are **journal key strings** (`"hedge_fund_multipair"`),
not code imports.

**So the correct statement is: 3 live position-opening sinks are gated, plus 1 dead
sink gated in source for defence in depth.** My earlier phrasing — "four gated
position-opening sinks" — overstated the live surface. The gate work is unaffected
and correct; the characterisation was not. Gating `multipair.py` remains right so
that the module cannot become a live bypass if `mtf_framework` is ever installed.

---

## Verified state after the fix

| Gate | Result |
|---|---|
| `scripts/fuzz_trading_permission.py` | **26/26 denied, exit 0** (was 5 fail-opens, exit 1) |
| `test_trading_permission_fuzz.py` | 13 passed |
| Mutation: neuter `isfinite` guard | 3 failed → reverted → 13 passed |
| Full python suite | **106 passed, 3 skipped, 0 failed** |
| `GET /health` (live) | `halted_no_validated_edge`, `trading_permitted: false` |
| Journal | 723 trades — unchanged, no order placed |

## Severity table

| Category | Critical | High | Medium | Low |
|---|---|---|---|---|
| Risk control (money path) | 0 | **1** (5 gate fail-opens, fixed) | 0 | 1 (stale-file reporting) |
| Execution / bypass | 0 | 0 | 0 | 0 (searched, none found) |
| Documentation | 0 | 0 | 0 | 0 (105 live docs verified prior session) |

## Top 5 actions

1. **Re-enable delegation or pin a working provider** — 19 consecutive agent failures; the council is unauditable without it.
2. **Add the fuzzer to CI** — `scripts/fuzz_trading_permission.py` is a runnable security check that no test suite currently runs.
3. **Pause the autonomous maintenance loop** — it committed in-flight work under its own message this session.
4. **Add a health-reconcile call in the API lifespan** — closes the stale-file window where `/health` can report `degraded` with no order ever attempted.
5. ~~**Resolve 1% vs 2.0% daily loss**~~ — **DONE 2026-09-28: owner set 2%.** Constitution and code now agree. This was a loosening; the derived daily kill threshold moved from −0.8% to −1.6%.

---

## Self-Evolution Committee (#51–53, executed directly — delegation dead)

**#51 Skill Auditor.** The council's value came entirely from direct execution this cycle. The skill's `Mode A`/`Mode B` split correctly predicted "slow ≠ broken", but it lacks a **Mode C: provider confirmed dead across N attempts with zero tool calls in the transcript**. The tell is a 10-line transcript with no tool invocations. Add: *"if 3 consecutive tasks fail with 0 tool calls, stop dispatching and execute directly — do not wait for the batch to 'complete'."*

**#52 Loop Optimiser.** The 50-agent wave is the wrong instrument for auditing a change already in the working tree. Every finding here came from a *script*, not an agent. Add a fast path: *"for changes authored in the current session, prefer a runnable adversarial script over an agent — it produces reproducible evidence and cannot hallucinate a path."*

**#53 Gap Analyst.** No agent covers **adversarial input validation of JSON-config-driven safety gates**. Agent #20 caught a real bug class, but by luck of scope, not by design. Add a role: **Config Gate Auditor — "your fail-closed path is only as good as your worst-typed input; fuzz it."**

---

## Post-report finding (2026-09-28, after the owner set daily = 2%)

Resolving the 1%-vs-2% question exposed a larger problem that the earlier
"verification" had missed. `scripts/verify_risk_constants.py` — loading the real
package, not by path — shows:

| Limit | `settings.py` | `config/risk_config.json` | Effective | Kill (0.8x) |
|---|---:|---:|---:|---:|
| Daily | 2.0% | 2.0% | 2.0% | −1.6% |
| **Weekly** | 3.0% | **10.0%** | **10.0%** | **−8.0%** |
| **Drawdown** | 10.0% | **15.0%** | **15.0%** | **12.0%** |

`constants.py:42-64` reads `config/risk_config.json` at import and overwrites the
constitutional settings, then re-derives the kill thresholds from the override.
The weekly circuit breaker therefore permits a 10% loss before tripping, not the
2.4% the constitution implies.

**This corrects an error already in the record.** `RISK_CONSTANTS_VERIFIED.md`
previously stated "There is no 10% weekly limit. The code says 3%." That was
wrong — I had read `settings.py` and treated it as the effective value without
checking the override that runs after it. The 10% weekly limit is real.

**Method lesson (the same class as the fail-open findings):** the first version
of the verification script loaded `constants.py` by path to avoid a pandas
import. That broke the `get_settings()` call and reported weekly 0.1 / drawdown
0.15 — wrong numbers that were indistinguishable from the real ones. It was
fixed to import the real package, and the failure is documented in the script's
docstring so it is not repeated. A verification script that silently measures the
wrong thing is worse than no script.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
