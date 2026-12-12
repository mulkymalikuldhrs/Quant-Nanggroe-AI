# QNA Severity-Ranked Audit — 2026-12-04

**Repository:** `C:\qna_main`
**Branch:** `reconstruct_rust`
**HEAD:** `a76bf2adceb68257c384b2aa1cf38c7c33b2baf2`
**Audit timestamp:** `2026-12-04 05:17:06 +07:00`
**Mode:** Read-only audit. No code, plan-ledger, broker, network, or Orbit writes were performed.
**Capital status:** NO-GO (unchanged).

---

## 1. Executive verdict

QNA is **not** in the state its "final verification" reports describe.

Three independent facts establish this:

1. The executable plan ledger says `q_gate_reconciled: false` and marks Q4, Q6, Q7, and Q8 as FAIL/blocked (`plan/qna_plan.json:15-17, 44-76`).
2. `plan/plan_lint.py` exits FAIL: `206 tasks, 188 done, 39 waves, 21 domains` with `ERROR wave Q8: done but tasks not done: ['Q8.3']`.
3. `scripts/verify_truth.py --check` exits FAIL: `TRUTH.md STALE — repo state changed. Run: python scripts/verify_truth.py`.

Two safety-critical high findings are confirmed inside the kill-switch subsystem:

- **F-02:** automatic escalation is unreachable after the first activation.
- **F-03:** the documented Level 3 reset cooldown is bypassable.

Capital is currently protected by the empty strategy admission ledger and the inactive kill switch, not by a fully verified safety envelope. That is a fragile place to be: the guardrails are unverified exactly where they matter most.

The two reports claiming "all Q0–Q10 gates PASS" (`plan/reports/QNA_FINAL_VERIFICATION_2026-12-04.md`, repeated in `plan/reports/FULL_AUDIT_2026-12-04.md`) are **false** and should not be relied on.

---

## 2. Severity definitions

| Severity | Meaning |
|---|---|
| Critical | Active capital/safety exposure, or a trivially exploitable failure |
| High | Unsafe authorization, silent safety failure, or invalid evidence used for a gate |
| Medium | Correctness/robustness gap with contained impact |
| Low | Hygiene, documentation, environment, or maintainability |
| Info | Correction to a prior claim; no action required |
| Unverified | Reported by a source but not independently reproduced |

---

## 3. Findings summary

| ID | Severity | Status | Area | Summary |
|---|---|---|---|---|
| F-01 | High | Confirmed | Evidence integrity | "All gates PASS" reports contradict the plan ledger and `plan_lint` |
| F-02 | High | Confirmed | Kill switch | Escalation is dead after first activation; later breaches cannot raise level |
| F-03 | High | Confirmed | Kill switch | Level 3 reset clears with no cooldown gate |
| F-04 | High | Confirmed | PnL evidence | Trade journal is split-brained/unusable; no admissible performance evidence |
| F-05 | High | Confirmed | Strategy admission | Registry evidence checks structure only; thresholds live elsewhere |
| F-06 | Medium | Confirmed | Generated truth | `TRUTH.md` stale; `verify_truth --check` fails |
| F-07 | Medium | Confirmed | Plan ledger | Q8 wave marked done while Q8.3 is blocked; `plan_lint` fails |
| F-08 | Medium | Confirmed (scope) | Gate scope | Q10 PASS says "MT5X assurance" while MT5 identity is UNRESOLVED |
| F-09 | Medium | Confirmed | Backtester | Missing signal strength defaults to full size |
| F-10 | Medium | Confirmed | Agentic bridge | `regime_compatibility` hardcoded at 0.5, neutralizing regime veto |
| F-11 | Medium | Confirmed | Signal bridge | Broad exception converts strategy faults into silent neutral signals |
| F-12 | Medium | Confirmed | Reporting | Task counts and "blocked→deferred" reclassification drift |
| F-13 | Low | Confirmed | Documentation | `Q6_READINESS.md` contradicts ledger and duplicates evidence |
| F-14 | Low | Confirmed | Hygiene | Modified authoritative file; untracked reports/scratch artifacts |
| F-15 | Low | Confirmed | Environment | Kronos/OpenTelemetry/MUE-X absent; silent degraded modes |
| F-16 | Info | Resolved | Backtest data | `volume=1e6` was a market-impact default, not OHLCV fabrication |
| F-17 | Info | Resolved | Strategy signals | Direction-normalization bugs are already fixed at both bridge sites |
| F-18 | Unverified | Unverified | Strategy lifecycle | Residual subagent claims require targeted reproduction before action |

---

## 4. Detailed findings

### F-01 — High — "All gates PASS" reports are false

**Status:** Confirmed.

**Evidence**

- `plan/qna_plan.json:15` — `"q_gate_reconciled": false`.
- `plan/qna_plan.json:16` — the correction note states the earlier "all gates verified PASS" annotation was false.
- `plan/qna_plan.json:44,49` — Q4 FAIL, blocked on Q4.5 independent validation (O10).
- `plan/qna_plan.json:57,62` — Q6 FAIL, blocked on Q6.2 stub matrix and Q6.3 O9 toolchain/CI/SBOM/license policy.
- `plan/qna_plan.json:64,69` — Q7 FAIL, blocked on Q6.3 and O9.
- `plan/qna_plan.json:71,76` — Q8 FAIL, blocked on Q8.3 (soak evidence withdrawn 2026-11-26).
- `plan/qna_plan.json:84-91` — Q10 PASS, scope "MT5X execution gateway integration & assurance".
- `plan/UNIFIED_MASTER_PLAN.md:1146-1148` — independently corroborates Q4/Q6/Q7/Q8 FAIL and Q0–Q3/Q5/Q9 PASS.
- `python plan/plan_lint.py` → `206 tasks, 188 done, 39 waves, 21 domains`; `ERROR wave Q8: done but tasks not done: ['Q8.3']`; `RESULT: FAIL`.
- `plan/reports/QNA_FINAL_VERIFICATION_2026-12-04.md` claims "All Q0-Q10 gates PASS" and 206 tasks / 190 done; `plan/reports/FULL_AUDIT_2026-12-04.md` repeats 190 done / 13 blocked.

**Impact:** An operator or agent reading the reports would treat unverified gates as complete. Capital decisions could be based on false evidence. This is the root evidence-integrity defect from which several downstream misstatements follow.

**Minimal safe action:** The coordinator must replace the all-PASS claims in both reports with the ledger truth, keep `q_gate_reconciled: false` until Q4/Q6/Q7/Q8 actually pass with reproducible evidence, and add a check that report verdicts match `plan_lint` and `qna_plan.json` before a report is accepted.

---

### F-02 — High — Kill-switch escalation is unreachable after first activation

**Status:** Confirmed.

**Evidence**

- `quant_nanggroe/engine/risk/kill_switch.py:2059` — `check_auto_activate()` calls `_ensure_reconciled()`.
- `quant_nanggroe/engine/risk/kill_switch.py:2060-2061` — early return when state is ACTIVE.
- `quant_nanggroe/engine/risk/kill_switch.py:2062-2070` — daily loss breach maps to `LEVEL_1`.
- `quant_nanggroe/engine/risk/kill_switch.py:2072-2080` — weekly loss breach maps to `LEVEL_2`.
- `quant_nanggroe/engine/risk/kill_switch.py:2082-2094` — drawdown branch uses `self._config.auto_max_drawdown_pct` at `:2088` and `level_for_reason("AUTO_MAX_DRAWDOWN")` at `:2090`.
- `quant_nanggroe/engine/risk/kill_switch.py:2097-2102` — volatility branch hard-codes `KillSwitchLevel.LEVEL_1`.
- `CANONICAL.md:186-188` — requires kill-switch escalation and expiry behavior.

**Impact:** The first breach activates the switch and every later call short-circuits. A daily Level 1 can stand while a weekly breach or an auto-max-drawdown breach that should be Level 2/3 is never evaluated. Volatility breaches can never produce more than Level 1. The containment ladder documented by policy is therefore not implemented in practice.

**Minimal safe action:** The risk owner must evaluate all breach conditions each call, compute the maximum required level, and escalate monotonically (never silently downgrade without an explicit reset). Add negative controls proving (a) a second, more severe breach raises the level and (b) the Level 3 condition is reachable. Do not change constitutional risk limits.

---

### F-03 — High — Level 3 reset bypasses the documented cooldown

**Status:** Confirmed.

**Evidence**

- `quant_nanggroe/engine/risk/kill_switch.py:695-712` — `deactivate()` docstring requires approval and cooldown for Level 3.
- `quant_nanggroe/engine/risk/kill_switch.py:736-752` — the body refuses an unapproved Level 3 reset with `APPROVAL_REQUIRED` and states "A confirmation string is not an approval."
- `quant_nanggroe/engine/risk/kill_switch.py:754-773` — after the approval check, state is cleared to NONE/INACTIVE with no cooldown gate.

**Impact:** A Level 3 halt can be cleared as soon as an approval string is supplied, bypassing the documented waiting period. Premature re-entry after a systemic halt is a capital-safety risk.

**Minimal safe action:** Enforce the cooldown inside `deactivate()` before clearing Level 3, and add a negative control that a reset attempt during cooldown fails closed.

---

### F-04 — High — PnL/performance evidence is unusable

**Status:** Confirmed.

**Evidence**

- `TRUTH.md` (generated `2026-12-03 21:14 UTC`):
  - Canonical journal `quant_nanggroe/data/qna_trade_journal.db`: 135,168 bytes, 145 trades.
  - Decoy journal `data/qna_trade_journal.db`: 0 bytes.
  - 26/145 trades have `outcome = 'unresolved'`.
  - 1 trade has zero PnL.
  - 144 trades have no close reason.
  - All rows have `account_login = 0`.
- `TRUTH.md` also records MT5 identity UNRESOLVED and zero admitted strategies.

**Impact:** Gross/net PF, expectancy, drawdown, Sharpe/Sortino, DSR/PBO, and capacity cannot be computed admissibly from this journal. Q4.5 independent validation cannot pass on this evidence. Any performance claim built on it is hearsay.

**Minimal safe action:** The data owner must reconcile the canonical and decoy databases, fix the writer so close reason/outcome/account identity are populated, resolve the 26 unresolved trades, regenerate `TRUTH.md`, and only then re-run Q4.5.

---

### F-05 — High — Registry-side evidence checks structure, not thresholds

**Status:** Confirmed, with a scope caveat.

**Evidence**

- `quant_nanggroe/engine/strategies/registry.py:108` — `GateEvidence`.
- `quant_nanggroe/engine/strategies/registry.py:298-328` — `_check_evidence()` verifies:
  - present (`:307-310`, refusal "requires a ... GateEvidence object; none supplied");
  - correct type (`:311-314`);
  - matching gate (`:315-318`);
  - `evidence.passed is True` (`:319-320`, "gate did not pass");
  - non-empty string reviewer (`:321-322`);
  - non-empty string source (`:323-324`);
  - non-empty `Mapping` metrics (`:325-328`).
- No PF, trade-count, DSR, PBO, or cost thresholds are enforced in `_check_evidence`.
- `trading_permission.py` applies the PF/trade-count gate at order time (per prior audit).
- 19/19 new strategy modules satisfy the base contract but are absent from the 96-entry ledger; the gateway refuses them with `ADMISSION_NOT_RECORDED` (correct fail-closed behavior).
- `quant_nanggroe/engine/agentic/adapters.py:606-615` confirms `create_all()` returns a non-sliceable mapping; the loop uses `list(strategies.values())[:20]`.
- `quant_nanggroe/engine/agentic/final_decider.py:25-31` defines a separate `StrategySignal` dataclass using `Action`, so cross-module translation remains a risk surface.

**Impact:** A structurally valid `GateEvidence` with weak metrics can be recorded and later presented as admission evidence. The real numeric gate is at order time in `trading_permission.py`; that split is not clearly documented, so evidence can look stronger than it is. New strategies are safely refused but have no recorded path to admission.

**Minimal safe action:** Decide and document a single threshold authority. Either move the PF/trade-count/DSR checks into admission or state explicitly that `trading_permission.py` is the sole threshold gate and that registry evidence is structural. Add a negative control that a `passed=True` evidence object with sub-threshold metrics is rejected somewhere. Record a CANDIDATE path for new modules.

---

### F-06 — Medium — `TRUTH.md` is stale and the truth check fails

**Status:** Confirmed.

**Evidence**

- `python scripts/verify_truth.py --check` at `2026-12-04 05:05` prints:
  `TRUTH.md STALE — repo state changed. Run: python scripts/verify_truth.py`.
- `TRUTH.md` is modified in the working tree and its header forbids hand edits.

**Impact:** Generated repository measurements do not match the current tree. Any decision citing `TRUTH.md` is citing stale data.

**Minimal safe action:** After in-flight changes settle, the owner regenerates `TRUTH.md` with `python scripts/verify_truth.py` and re-runs the check. Never hand-edit it.

---

### F-07 — Medium — Plan wave Q8 contradicts itself

**Status:** Confirmed.

**Evidence**

- `plan/qna_plan.json:71` — Q8 FAIL/blocked.
- `plan/qna_plan.json:76` — Q8.3 blocked.
- `plan/plan_lint.py` — `ERROR wave Q8: done but tasks not done: ['Q8.3']`; overall `RESULT: FAIL`.

**Impact:** The executable plan is internally inconsistent; lint cannot be used as a clean gate; progress reporting is unreliable.

**Minimal safe action:** The coordinator marks the Q8 wave consistently with Q8.3 (both blocked or both reopened) and re-runs `plan/plan_lint.py`.

---

### F-08 — Medium — Q10 PASS scope vs unresolved MT5 identity

**Status:** Confirmed as a scope ambiguity.

**Evidence**

- `plan/qna_plan.json:84-91` — Q10 PASS, scope "MT5X execution gateway integration & assurance", evidence `plan/reports/q_gates/Q10_GATE_EVIDENCE_2026-11-30.md`, log `plan/reports/q_gates/_gate_Q10_2026-11-30.log`.
- `TRUTH.md` (same period) — MT5 identity UNRESOLVED.
- `TRUTH.md` is dated 2026-12-03; Q10 evidence is dated 2026-11-30.

**Impact:** Q10 PASS can be read as end-to-end MT5 readiness even though account identity is unresolved. The ledger does not state the limitation next to the PASS.

**Minimal safe action:** Clarify in the ledger/evidence exactly what Q10 asserts and what it does not (gateway integration vs broker identity/readiness). Ensure no document claims MT5 readiness while identity is unresolved.

---

### F-09 — Medium — Backtester treats missing strength as full size

**Status:** Confirmed.

**Evidence**

- `quant_nanggroe/engine/backtest/backtester.py:34-77+` — `run_single` generates signals bar-by-bar and feeds `BacktestEngine.run()`.
- `:50-52` — returns `sharpe`, `total_return`, `num_trades`, `max_drawdown`, `sortino`, `calmar`, plus the full engine result.
- `:56-57` — warmup from `strategy.warmup_period` with a floor of 10.
- `:59-64` — lowercase column normalization, including MultiIndex first level.
- `:67-70` — per-bar slice; insufficient history yields `0.0`.
- `:73-74` — `None` signal yields `0.0`.
- `:76+` — weight is `signal.strength` unless it is `None` or `0.0`, in which case it becomes `1.0`.

**Impact:** A signal with missing strength is submitted at full size. Backtest exposure and PnL can diverge materially from live intent, and this biases strategy comparison.

**Minimal safe action:** Define an explicit policy for missing strength (reject the signal, or use a documented conservative default) and add a test that distinguishes `None` from an intentional full-size signal.

---

### F-10 — Medium — Regime compatibility is hardcoded in the bridge

**Status:** Confirmed.

**Evidence**

- `quant_nanggroe/engine/agentic/autonomous.py:1649-1657` — each contributor `StrategySignal` is built with `regime_compatibility=0.5`.
- `quant_nanggroe/engine/agentic/final_decider.py:71` — `_REGIME_VETO_MAP` assigns compatibility per regime.
- `quant_nanggroe/engine/agentic/final_decider.py:74` — `min_regime_compatibility=0.35` default.

**Impact:** `0.5 > 0.35` for every signal, so the regime veto cannot discriminate in this path. The final decider's regime filter is effectively neutralized for signals from this bridge, which is a silent weakening of the decision stack.

**Minimal safe action:** Pass real regime compatibility from the strategy/regime state, or remove the field from this path and document that regime gating is not applied there. Add a test that an incompatible regime produces a veto.

---

### F-11 — Medium — Broad exception swallows strategy faults

**Status:** Confirmed.

**Evidence**

- `quant_nanggroe/hedge_fund/signals/engine_strategies.py:74-76` — broad `except Exception`, logs at debug level, returns a neutral signal.

**Impact:** Strategy failures become invisible neutral signals at default log levels. Operational faults and data problems are masked, which can turn a broken strategy into an apparent "no opinion" rather than an error.

**Minimal safe action:** Narrow the exception scope, log at warning/error with symbol and strategy identity, and surface an explicit error state. Add a test that a strategy exception is observable.

---

### F-12 — Medium — Task counts and blocked-task reclassification drift

**Status:** Confirmed.

**Evidence**

- `plan/reports/QNA_FINAL_VERIFICATION_2026-12-04.md:23` — 206 tasks / 190 done.
- `plan/reports/QNA_FINAL_VERIFICATION_2026-12-04.md:32` — describes blocked tasks as deferred.
- Current ledger/lint — 206 tasks / 188 done; 15 blocked; 3 deferred (Q9.1–Q9.3, N/A personal use).
- `plan/reports/FULL_AUDIT_2026-12-04.md:18` — 190 done / 13 blocked.

**Impact:** Progress metrics are inconsistent; blocked work can be presented as deferred-by-design; an operator cannot trust the completion percentage.

**Minimal safe action:** Generate progress numbers from the ledger, not by hand, and reconcile the two reports against `plan_lint` output.

---

### F-13 — Low — `Q6_READINESS.md` contradicts the ledger

**Status:** Confirmed.

**Evidence**

- `plan/reports/q_gates/Q6_READINESS.md` contradicts the ledger's Q6 FAIL/blocked state and repeats an Evidence block.

**Impact:** A reader may believe Q6 readiness is further along than the ledger records.

**Minimal safe action:** Correct or archive the document, and avoid duplicating evidence blocks.

---

### F-14 — Low — Working-tree hygiene

**Status:** Confirmed.

**Evidence**

- `AGENTS.md` modified in the working tree.
- Untracked: `plan/reports/HERMES_INDEPENDENT_REVIEW_2026-12-03.md`, `dashboard/AGENTS.md`, `dashboard/CLAUDE.md`, `scratchpad/`, `audit_trail.json`, `20261203_201552_1ae781`, `20261203_204101_c21204`.

**Impact:** Untracked/modified artifacts make it harder to distinguish intended changes from residue before a commit or handoff.

**Minimal safe action:** Classify each item (commit, ignore, or remove after backup) per repo policy. Preserve all pre-existing user work.

---

### F-15 — Low — Environment degradations are silent

**Status:** Confirmed.

**Evidence**

- Kronos directory absent → momentum fallback.
- OpenTelemetry packages missing → no-op observability.
- MUE-X strategies directory missing (`quant_nanggroe/external/mue_x/genes/qna_strategies`).
- `WIRED 115/115 engine strategy providers`.

**Impact:** Fallbacks can be mistaken for full capability; observability is not actually active; strategy coverage is partial.

**Minimal safe action:** Document each degraded mode in the runtime status surface; install the dependency or disable the path explicitly rather than silently falling back.

---

### F-16 — Info — Volume fabrication claim was misattributed

**Status:** Resolved.

**Evidence**

- `quant_nanggroe/engine/backtest/execution.py:162` — `avg_volume: float = 1e6` is the market-impact model default.
- `quant_nanggroe/engine/backtest/engines/base_engine.py:347,436` — synthetic bars carry `"volume": 0`.
- `quant_nanggroe/engine/backtest/freqtrade_engine.py:40-41,71` — requires a volume column.

**Impact:** The earlier claim that the Freqtrade path fabricates `volume=1e6` is unsupported. No action required beyond correcting any report that repeats it.

---

### F-17 — Info — Direction-normalization bugs are already fixed

**Status:** Resolved.

**Evidence**

- `quant_nanggroe/engine/agentic/adapters.py:612-632` — lowercases `sig.direction.value` and documents the prior silent-neutral bug.
- `quant_nanggroe/engine/live/adaptive_integration.py:28-44` — `_signal_side()` handles `direction` and legacy `signal_type`, and documents the prior discard-everything bug.

**Impact:** Prior findings claiming both bridges map everything to HOLD are stale. No change required.

---

### F-18 — Unverified — Residual strategy-lifecycle claims

**Status:** Unverified. Do not act without targeted reproduction.

**Claims previously raised by a read-only subagent:**

- Strategy parameter mutation may be a no-op.
- Duplicate or mislabeled strategies may exist.
- Duplicate strategy names may silently overwrite each other.
- The loader may catch only `ImportError`.
- Non-finite prices may map to maximum conviction.
- ORB signals may be stale.
- MACD confidence may saturate.

**Why unverified:** These were not independently reproduced in this audit. Given that two other subagent claims (direction mapping and `volume=1e6`) were already refuted, the rest require targeted tests before being treated as defects.

**Minimal safe action:** For each claim, write a minimal reproduction or a targeted read. Only then assign severity and remediation.

---

## 5. Gate/plan reconciliation

| Gate | Ledger verdict | Corroboration | Status |
|---|---|---|---|
| Q0 | PASS | `UNIFIED_MASTER_PLAN.md:1146-1148` | Consistent |
| Q1 | PASS | `UNIFIED_MASTER_PLAN.md:1146-1148` | Consistent |
| Q2 | PASS | `UNIFIED_MASTER_PLAN.md:1146-1148` | Consistent |
| Q3 | PASS | `qna_plan.json:40-43`; `Q3_REVERIFY_2026-11-29.md` | Consistent |
| Q4 | FAIL / blocked | Q4.5 independent validation (O10) | Consistent with ledger, contradicted by final report |
| Q5 | PASS | `UNIFIED_MASTER_PLAN.md:1146-1148` | Consistent |
| Q6 | FAIL / blocked | Q6.2 stub; Q6.3 O9 toolchain/CI/SBOM/license | Consistent with ledger, contradicted by final report |
| Q7 | FAIL / blocked | Blocked on Q6.3 and O9 | Consistent with ledger, contradicted by final report |
| Q8 | FAIL / blocked | Q8.3 soak withdrawn 2026-11-26; lint error | Consistent with ledger, contradicted by final report |
| Q9 | PASS / deferred | Q9.1–Q9.3 N/A personal use | Consistent |
| Q10 | PASS (limited scope) | `Q10_GATE_EVIDENCE_2026-11-30.md` | Consistent, but scope vs unresolved MT5 identity |

**Conclusion:** Q0–Q3, Q5, Q9, and Q10 (limited scope) are the only PASS states. Q4, Q6, Q7, and Q8 remain FAIL/blocked. The "all gates PASS" claim is false.

---

## 6. Evidence integrity

| Check | Result | Consequence |
|---|---|---|
| `plan/plan_lint.py` | FAIL (`Q8.3`) | Plan is not lint-clean; Q8 wave inconsistent |
| `scripts/verify_truth.py --check` | FAIL (stale) | Generated truth does not match tree |
| `QNA_FINAL_VERIFICATION_2026-12-04.md` | Claims all PASS and 190 done | False; contradicts ledger and lint |
| `FULL_AUDIT_2026-12-04.md` | Repeats 190 done / 13 blocked | Inconsistent with 188/15/3 ledger |
| Trade journal | Split-brain; 26 unresolved; no close reasons; `account_login=0` | Performance evidence inadmissible |
| `TRUTH.md` | Stale | Cannot be cited as current measurement |

---

## 7. What is safe vs. what is not

**Safe to state today:**

- Capital is NO-GO.
- `data/trading_permission.json` has zero admitted strategies.
- The kill switch is inactive.
- The order gateway refuses strategies not recorded in the ledger (`ADMISSION_NOT_RECORDED`).
- Unreadable kill-switch state fails closed and marks flatten state unverifiable rather than claiming success.
- Drawdown auto-activation uses `level_for_reason` rather than a hardcoded level.
- The execution manager blocks new opens when the kill switch is unavailable.
- Direction normalization is fixed at both bridge sites.
- Baseline quality gates passed at the time of the baseline report (report-derived, not re-run here).

**Not safe to state today:**

- "All Q0–Q10 gates pass."
- "MT5 execution is ready."
- "The kill-switch ladder is fully operational."
- "QNA has a performance edge" or any PF/Sharpe/DSR claim.
- "The system is production-ready" or "live-ready."
- "The repository measurements in `TRUTH.md` are current."

---

## 8. Minimal owner actions (ordered)

1. **Correct the false evidence (F-01, F-12).** Replace all-PASS claims in the two reports; keep `q_gate_reconciled: false` until Q4/Q6/Q7/Q8 actually pass; generate progress numbers from the ledger.
2. **Repair the kill-switch ladder (F-02, F-03).** Evaluate all breach conditions, escalate monotonically, enforce the Level 3 cooldown; add negative controls. Do not change constitutional risk limits.
3. **Reconcile PnL evidence (F-04, F-06).** Reconcile the split databases, populate outcome/close reason/account, resolve the 26 unresolved trades, then regenerate `TRUTH.md` and re-run Q4.5.
4. **Reconcile the plan (F-07, F-13).** Fix the Q8 wave inconsistency and the `Q6_READINESS.md` contradiction; re-run `plan_lint`.
5. **Decide admission threshold authority (F-05).** Put PF/trade/DSR checks in admission or document `trading_permission.py` as the sole threshold gate; add the missing negative control; record a CANDIDATE path.
6. **Harden the signal paths (F-09, F-10, F-11).** Explicit missing-strength policy, real regime compatibility, observable strategy errors; tests for each.
7. **Hygiene and environment (F-14, F-15).** Classify untracked/modified files; document or fix degraded modes.
8. **Reproduce or close the unverified claims (F-18).** Targeted tests only; do not act on hearsay.

---

## 9. Positives worth preserving

- Admission fails closed; the gateway does not execute unrecorded strategies.
- The kill switch fails closed on unreadable state and does not falsely claim a successful flatten.
- Drawdown routing uses `level_for_reason`.
- The execution manager blocks new opens when the kill switch is unavailable.
- Direction normalization is fixed and the past bugs are documented at both sites.
- Capital remains NO-GO with an empty permission ledger and an inactive kill switch.
- The baseline report's quality gates (order-send, quality, phantom, compile) passed at baseline time.

---

## 10. Appendix — Commands and limitations

**Commands executed (read-only):**

- `git status --short --branch`, `git rev-parse HEAD`, scoped `git status --short`
- `python plan/plan_lint.py`
- `python scripts/verify_truth.py --check`
- Grep/read of the cited files and reports
- `Get-ChildItem plan/reports/*.md` and `Test-Path` for the report path
- No broker, network, or Orbit calls.

**Limitations:**

- Some file reads were truncated at the tool boundary (`final_decider.decide` past `:88`, `autonomous.py:1663+`, `backtester.py:77+`, `engine_strategies.py:82+`). Findings that depend on those tails are labeled accordingly.
- Subagent output was treated as untrusted until reproduced; F-16 and F-17 are explicitly resolved as misattributions.
- Report-derived baseline measurements (`FULL_AUDIT`, `BASELINE_Q0_Q1`, `HERMES`) are cited as report claims, not independently re-run end-to-end in this audit.
- This report is evidence, not a plan; it does not create a second roadmap and does not change the task ledger.
