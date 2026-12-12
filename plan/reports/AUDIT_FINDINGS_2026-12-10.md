# Audit Findings Register — 2026-12-10

**Status:** evidence report. Not a plan of record, not an authorization, not a remediation claim. Accepted items must be entered into `plan/qna_plan.json` by the coordinator and validated with `plan/plan_lint.py`.

**Scope:** finalization audit supporting the `AGENTS.md` rewrite. Twenty-one distinct read-only specialists were engaged under §17. No builds, tests, graph regeneration, credential access, or state mutation were performed by the specialists.

**Authority:** capital remains **NO-GO**. Nothing in this report changes trading permissions, `tradable`, risk policy, kill-switch state, broker/account binding, or capital status.

---

## 1. Assignment registry

| Agent ID | Focus | Status |
|---|---|---|
| `SecuritySupplyAudit17` | Secrets handling, CI supply chain, workflow permissions | DONE |
| `MarketDataAudit17` | Market-data provenance and OOS data bypass | DONE |
| `BuildSlice2` | Python build, dependency manifests, version skew | DONE |
| `RustAudit17` | Rust workspace, crate kinds, test counts, disk gate | DONE |
| `DashboardAudit17` | Next.js routes, proxy, Electron wrapper | DONE |
| `ReleaseAudit17` | CI, compose, deploy path, release blockers | DONE |
| `TestSlice2` | Pytest configuration, fixtures, CI coverage | DONE |
| `StrategyAudit17` | Strategy registry, lifecycle, admission state | DONE |
| `AgenticAudit17` | Agent graph, tool boundaries, autonomy | DONE |
| `PyMigrationAudit17` | PyO3 adoption and silent fallbacks | DONE |
| `PortfolioAudit17` | Portfolio ports, optimizer dependency gap | DONE |
| `PerfRelAudit17` | Benchmarks, observability, health/readiness | DONE |
| `QuantAudit17` | OOS evidence, DSR/PBO, admission | DONE |
| `ExecutionAudit17` | Order path, bypass candidates, reconciliation | DONE |
| `InventoryAudit17` | Repository taxonomy and counts | DONE |
| `ApiAudit17` | API surface, auth, Rust proxy behavior | DONE |
| `RiskAudit17` | Kill switch, ceilings, account policy | DONE |
| `DocsSlice2` | Registers, plan, graph artifacts | DONE |
| `SrcSlice2` | CLI, LiveEngine, execution seams | DONE |
| `ConfigBuild` | Toolchain, env, manifests | DONE |
| `BacktestAudit17` | Look-ahead, CPCV/WF, cost model | DONE |

All 21 returned `DONE`; none were `BLOCKED`, `FAILED`, or `NOT_APPLICABLE`.

---

## 2. High-priority findings

### F-01 — Caller-asserted `reduce_only` can open risk under a halt

**Status:** FIXED 2026-12-10 — measured, not assumed. See evidence below.

**Severity:** P0 — risk/authority bypass candidate.

**Evidence (pre-fix):**
- `quant_nanggroe/connectors/mt5_broker.py:536,690,749` reads `reduce_only` from caller metadata.
- `quant_nanggroe/engine/execution/manager.py:665,755,929` propagates it from `order.metadata`.
- `quant_nanggroe/engine/execution/order_gateway.py:67-88`: at kill-switch LEVEL_1/2 the gateway only requires `can_hold_positions()`, so a caller-asserted reducing order can skip admission, edge, and size gates.
- Only `quant_nanggroe/api/routes/orders.py:89-124` verifies the claim against broker positions.

**Impact:** an opening order can be transmitted while trading is halted, bypassing admission and size authority. The Rust `qna-order-gateway` derives reduction from signed position (`rust/qna-order-gateway/src/lib.rs:77,103`); Python does not.

**Remediation applied:** `qna-risk-engine::verify_risk_reducing` is now the single proof, marshalled through the `qna_reduction` cdylib (`rust/qna-reduction-py`). The gateway (`_prove_risk_reducing`), `MT5Broker`, `MT5XBroker`, `ExecutionManager.execute_order`, and the API route all re-prove `reduce_only` against the live broker book. An unreadable book, missing native module, unknown side, oversize request, or same-direction claim is opening risk. A pending cancel is structurally risk-removing; an SLTP is allowed only when it attaches or tightens a stop on a matching ticket. Build the artifact with `scripts/build_reduction_bridge.py`; `--check` verifies it.

**Owner:** execution/risk. **Dependencies:** broker position read path, kill-switch semantics.

**Acceptance / negative control:** `tests/test_reduce_only_authority.py` — 13 controls. Proven under `QNA_LIVE_TRADING=0`:
- `test_claimed_reduction_with_empty_book_is_refused_under_halt`
- `test_same_direction_claim_is_refused_under_halt`
- `test_oversize_close_claim_is_refused_under_halt`
- `test_unreadable_book_is_refused_under_halt`
- `test_genuine_close_is_allowed_under_level_1`
- `test_genuine_close_is_refused_at_level_3`
- `test_missing_native_module_forces_opening_risk`
- `test_pending_cancel_survives_a_level_1_halt`
- `test_stop_tighten_is_allowed_under_level_1`
- `test_stop_widen_is_refused_under_level_1`
- `test_stop_on_a_missing_ticket_is_refused_under_level_1`
- `test_broker_action_constant_wins_over_the_mt5_default`

Result: `13 passed` on 2026-12-10.

**Amendment 2026-12-10 (found by the full suite):** the gateway hardcoded
`_TRADE_ACTION_REMOVE = 3` while the real MetaTrader5 constant is **8**
(`TRADE_ACTION_DEAL=1, PENDING=5, SLTP=6, MODIFY=7, REMOVE=8, CLOSE_BY=10`).
Every genuine pending cancel was therefore reclassified as opening risk and
refused at the gateway. Fixed: default corrected to 8 and the broker's own
`TRADE_ACTION_REMOVE` attribute wins when present, so a non-MT5 adapter is
compared against its own enum. The old control had pinned the wrong value;
it now uses 8, and a second control proves the broker constant overrides the
default. `tests/test_pending_orders_and_symbols.py` passes again (29 passed
across both files). Rust verifier: `cargo test -p qna-risk-engine` → 12 passed; `cargo clippy -p qna-risk-engine --all-targets -- -D warnings` clean.

---

### F-02 — Exchange adapter does not re-check account policy per send

**Severity:** P0 — account-identity containment.

**Evidence:**
- `quant_nanggroe/exchange/mt5_broker.py:342-357` evaluates account policy only at connect.
- `quant_nanggroe/exchange/mt5_broker.py:708-717` reads `account_info` only for login/risk selection and passes cached `self.account_type`; it does not compare live login/server to policy or the bound session.
- `quant_nanggroe/connectors/mt5_broker.py:715-724` and `connectors/mt5x_broker.py:650-665` do re-read and refuse on change.

**Impact:** a terminal switched after connect can trade an account the policy refuses; a stale DEMO type can unlock demo admission/edge relaxation. This is a candidate bypass, not a confirmed live incident.

**Remediation:** re-read live account identity immediately before send, evaluate `evaluate_account`, and refuse on change, unknown, or policy failure. Remove reliance on cached `account_type` for admission decisions.

**Owner:** execution/account policy. **Dependencies:** connector identity read, policy evaluator.

**Acceptance / negative control:** switch login/server after connect; send must be refused. Unknown account type must be refused, never treated as demo.

**Status:** FIXED 2026-12-10 — measured, not assumed. `exchange/mt5_broker.py`
gained `_assert_account_policy_at_send()`, called via `asyncio.to_thread`
immediately before `send_order_request`; it re-resolves the live login/server/
type, refuses unknown identity, evaluates `evaluate_account`, and passes the
live type to the gateway instead of cached `self.account_type`. Controls:
`tests/test_mt5_exchange_identity_gate.py::test_a_terminal_switched_after_connect_is_refused_before_send`
and `::test_an_unreadable_identity_at_send_is_refused` (6-file exchange batch:
88 passed).

---

### F-03 — `journal.broker_reconciled` is never set

**Severity:** P1 — performance evidence integrity.

**Evidence:**
- `quant_nanggroe/engine/agentic/autonomous.py:744` reads `journal.broker_reconciled`.
- `rg` finds no assignment anywhere.
- `quant_nanggroe/engine/journal_sync.py:934-1120,1813-1836` implements broker deal reconciliation: `history_deals_get`, pair by `position_id`, PnL = `profit + commission + swap`, `NULL` when close is unobserved.
- `quant_nanggroe/engine/execution/manager.py:264-286` files close fills without broker-native PnL as `UNRESOLVED`.

**Impact:** evolution remains proposal-only, which is safe, but journal-derived performance can never become authoritative. Admission and allocation must not use it.

**Remediation:** set `broker_reconciled` only after reconciliation proves every relevant close against broker deals; keep unresolved rows unresolved. Do not set it on a successful API call alone.

**Owner:** journal/reconciliation. **Dependencies:** deal-sync completeness, unresolved-row policy.

**Acceptance / negative control:** a journal with one unobserved close must remain `broker_reconciled=False`; a fully reconciled fixture may become true. Test must prove the false case first.

**Status:** FIXED 2026-12-10. `EvolutionJournal.broker_reconciled` now reads the
canonical journal: true only when at least one close exists and no closed row
has `pnl IS NULL` or `outcome='unresolved'`. Controls:
`tests/test_evolution_broker_reconciled.py` (4 passed: empty ⇒ false, one
unmeasured close ⇒ false, unresolved outcome ⇒ false, open rows do not block).
Live journal measured 2026-12-10: 10 closed, 0 unresolved ⇒ true.

---

### F-04 — OOS producer computes signal and fill on the same bar

**Severity:** P1 — look-ahead / evidence invalidity.

**Evidence:**
- `scripts/build_oos_evidence_v2.py` (the only schema-v2 producer) computes a bar's signal from a window that includes that bar and enters at the same bar's close.
- `scripts/build_oos_evidence_v2.py:240` sets `wf_refit_per_fold=False`.
- Trade PnL is non-fractional; costs are `1bp + 3e-5` per side.
- Existing v2 files are all `GATE_FAILED`: 47, 120, 143 OOS trades.

**Impact:** positive OOS results from this producer are not admissible. The current 0/3 result is negative, but the producer remains invalid for future claims.

**Remediation:** shift signal availability to the next bar before entry, refit per fold, use fractional position PnL, and record the exact fill convention in the evidence. Re-run only after the provenance gate in F-05 passes.

**Owner:** backtest/quant evidence. **Dependencies:** F-05, schema-v2 contract, cost model.

**Acceptance / negative control:** a synthetic price series with a known one-bar edge must produce zero profit under the corrected producer; the same series under the current producer must show the leak. The leak test must fail on current code.

**Status: FIXED 2026-12-10** — the same-bar fill is removed in `simulate()`: a signal at bar `i` is carried as `pending` and filled at bar `i+1`'s open; after an exit the same pending rule re-arms. PnL is now fractional return (`exit/entry - 1`, sign-flipped for shorts) so profit factor is scale-free, and DSR consumes those returns directly. `execution_model` records `entry_convention: "next_bar_open"`, `signal_bar: "close_of_bar_i"`, `pnl_basis: "fraction_of_entry"`, `lookahead_guard: true`; `validate_evidence()` refuses any payload whose convention is not `next_bar_open`. Controls: `tests/test_oos_producer_lookahead.py` (a gap bar previously captured for free must enter at the gapped open and lose money) and `tests/test_evidence_v2.py::test_same_bar_fill_is_refused`. Measured after the fix: vol 154 trades PF 1.0040, hawkes 128 PF 0.9998, amihud 52 PF 1.1031 — 0/3 clear the 1.30 / 200-trade gate. `refit_per_fold` stays `False` because these three strategies are parameterless; the finding's "refit" item is not applicable and is documented in the evidence `refit_note`.

---

### F-05 — OOS data provenance is absent and the cache is partly synthetic

**Severity:** P1 — reproducibility/truthfulness.

**Evidence:**
- `scripts/build_oos_evidence_v2.py:58` reads gitignored `data/cached_ohlcv/BTC-USD_1h.tradeable.csv`.
- No provenance sidecar, sha256, or `audit_ohlcv` call on that path.
- Three fail-closed quality gates exist elsewhere: `quant_nanggroe/engine/data/authenticity.py:643` `audit_ohlcv`, `scripts/data_authenticity_gate.py`, `scripts/ingest_panel.py`.
- `scripts/fetch_real_ohlcv.py:105-109` injects random volume into the "observed" cache.

**Impact:** every OOS/admission number rests on data that cannot be independently reproduced or authenticated. The 2026-12-10 measurements are measurements, not proof.

**Remediation:** require a provenance sidecar with source, instrument, venue, timezone, timestamp convention, schema version, ingestion time, row count, and sha256; call `audit_ohlcv` before use; remove random-volume injection or mark the dataset synthetic and ineligible for admission.

**Owner:** market data. **Dependencies:** quality-gate API, dataset retention policy.

**Acceptance / negative control:** a cache file without a valid sidecar or with a mismatched sha256 must be refused by the OOS builder. A synthetic-volume file must be labeled and refused for admission.

**Status: PARTIAL 2026-12-10** — the producer now requires a `<csv>.provenance.json` identity sidecar (`sha256`, rows, first/last bar, venue provenance, recorded_utc), refuses a missing sidecar or sha256 mismatch (`verify_provenance`), runs `audit_ohlcv` before building, and refuses to emit evidence when the audit returns `CORRUPT`. Controls: `tests/test_oos_provenance_gate.py` (absent sidecar, mutated file) and `tests/test_evidence_v2.py` (committed files refused for unproven data). Measured: `BTC-USD_1h.tradeable.csv` sha256 `9a2191f4…bdbe`, 17,317 bars, `audit_ohlcv` verdict **CORRUPT**, sidecar `venue_provenance: UNVERIFIED`, `admission_eligible: false`. Remaining: re-ingest the series with venue provenance and remove the random-volume injection in `scripts/fetch_real_ohlcv.py`; without that no v2 number is admission-eligible.

---

### F-06 — PBO has no producer; DSR is undeflated at three trials

**Severity:** P1 — admission gate cannot be evaluated.

**Evidence:**
- `quant_nanggroe/engine/backtest/psr.py:131-140`: `num_trials=3` maps to one effective independent trial, threshold `0.0`, so DSR equals PSR with no deflation.
- `quant_nanggroe/engine/backtest/cpcv.py:75-116`: CPCV splits exist, but `CPCVEvaluationResult` has no PBO field.
- No CSCV/PBO implementation found; `scripts/run_cpcv_validation.py` referenced by `strategy_allocation.py:7` does not exist.
- `scripts/build_oos_evidence_v2.py:216-218` omits PBO.

**Impact:** the admission gate cannot claim DSR/PBO satisfaction. "PBO 0" must never be reported; it is unmeasured.

**Remediation:** implement a PBO/CSCV producer over the recorded parameter grid, persist the result in schema v2, and compute DSR with an explicit independent-trial count. Until then, report both as `NOT_MEASURED` and keep admission blocked.

**Owner:** quant research. **Dependencies:** F-04, F-05, trial ledger.

**Acceptance / negative control:** a randomized strategy with no edge must produce PBO near 0.5 under the producer; a deterministic in-sample winner must not be reported as PBO 0. The current absence must fail the gate.

**Status: PARTIAL 2026-12-10** — `quant_nanggroe/engine/backtest/pbo.py` implements CSCV (`compute_pbo`: even blocks, all half-splits, IS-best OOS rank, PBO = fraction of logits ≤ 0) and fails closed on <2 configurations or a non-even block count. `deflated_sharpe_ratio` now accepts an explicit `num_independent_trials`; the producer passes 3 instead of letting the correlation shrink collapse 3 trials to 1. Controls: `tests/test_pbo.py` — a dominant edge gives PBO < 0.2, pure noise sits in [0.2, 0.8], a single configuration and odd blocks are refused, and an explicit 3-trial DSR is no larger than the 1-trial DSR. The three swept strategies are parameterless, so the producer records `pbo.status = NOT_MEASURED` with the reason rather than fabricating a matrix; the admission gate still refuses `PBO_REQUIRED`.

---

### F-07 — `pypfopt` is undeclared, so portfolio optimization is unreachable and tests are vacuous

**Severity:** P1 — truthfulness/technical debt.

**Evidence:**
- `quant_nanggroe/engine/portfolio/optimizer.py` imports `pypfopt` and raises `OptimizationError` when absent.
- `pypfopt` is absent from `pyproject.toml` and `uv.lock`.
- Existing optimizer tests pass without exercising the dependency.

**Impact:** agents and operators may assume portfolio optimization works. It does not in current environments.

**Remediation:** either declare and lock `PyPortfolioOpt` with a version pin, or remove the module from the claimed surface and replace vacuous tests with an explicit skip/fail. Do not let a test pass because the dependency is missing.

**Owner:** portfolio. **Dependencies:** dependency policy, lock regeneration.

**Acceptance / negative control:** a clean environment install must either import `optimizer.py` successfully or explicitly report `OptimizationError` as an expected unsupported capability; tests must not pass silently.

**Status: FIXED 2026-12-10** — `pyproject.toml` now declares an optional extra `portfolio = ["PyPortfolioOpt>=1.5"]` and includes it in `all`; the base install deliberately does not pull it. `tests/test_portfolio_optimizer_optional.py` replaces the vacuous coverage: disabling the optional import must raise `OptimizationError("pypfopt is not installed")`, and an insufficient universe must raise rather than return weights. No lock regeneration was run in this session (`uv lock` is required to pin the new extra before CI can install it).

---

### F-08 — `pre_send_gates.py` is dead code

**Severity:** P2 — misleading control surface.

**Evidence:** no importer; grep for `pre_send_gates|check_all_gates` returns only the file itself. `docs/GAPS.md:530` records it.

**Impact:** auditors may cite it as a live pre-trade control when it is not in any order path.

**Remediation:** either wire it into `order_gateway.send_order_request` with tests, or delete it and update references. Do not leave a second, unwired convention.

**Owner:** execution. **Dependencies:** none.

**Acceptance / negative control:** an order that violates a pre-send limit must be refused by the live gateway, or the module must be absent and no doc may cite it as live.

**Status: FIXED 2026-12-10 (retired)** — `quant_nanggroe/engine/execution/pre_send_gates.py` and its unit test (`tests/test_wave_e2_pre_send_gates.py`) were deleted. Its six checks are all enforced by `RiskManager` on the sanctioned path: margin level (T10 veto, `manager.py:800`), daily loss, position size, leverage, drawdown, and daily trade count (`manager.py:654/767`). `docs/GAPS.md` now records the retirement; no production module imported it, so no order path changed.

---

### F-09 — Rust execution/gateway crates are unwired

**Severity:** P2 — capability overclaim risk.

**Evidence:** `rust/qna-execution/src/lib.rs` is an in-memory ledger; `rust/qna-order-gateway/src/lib.rs` composes risk and ledger but has no broker, persistence, or reconciliation. No PyO3 `cdylib` bridge into the Python path. `rust/HANDOFF.md:50-70` records the same.

**Impact:** Rust execution is evidence/library only; it must not be described as the live path.

**Remediation:** keep it unwired until a documented bridge, kill switch, broker adapter, persistence, and reconciliation exist. Any wiring requires a negative control and founder authorization.

**Owner:** Rust/execution. **Dependencies:** F-01, F-02, `qna-broker` design.

**Acceptance / negative control:** with the bridge disabled, every order must still go through Python; with it enabled, the same gate refusals must hold.

**Status: ACCEPTED CONSTRAINT 2026-12-10** — no wiring change. `cargo test --workspace` passed (exit 0) and `rust/HANDOFF.md` states plainly that Rust execution is evidence-only and FastAPI still serves every route. Wiring the in-memory ledger into the live path before persistence, broker reconciliation, and an independent bridge review would replace a measured Python guard with an unmeasured Rust one; `AGENTS.md` §5 forbids that. G03/G04 stay FAIL until a Rust runtime exists and passes the same parity and negative-control gates.

---

### F-10 — CI does not run on the active branch; container health smoke is structurally red

**Severity:** P2 — release evidence gap.

**Evidence:**
- `.github/workflows/ci.yml` push trigger is `branches: [master]`; active branch is `reconstruct_rust`.
- CI container smoke runs `curl -fsS /health`; `/health` returns 503 while capital is NO-GO (`quant_nanggroe/api/app.py:759`).
- CI ignores `uv.lock` and installs Python 3.12 while the local venv is 3.11.15.

**Impact:** a green CI badge from another branch is not evidence for this worktree; the smoke job cannot pass without changing the capital state or the health contract.

**Remediation:** add the active branch to CI, separate liveness from readiness, and make the container smoke assert the documented 503/NO-GO contract rather than `curl -f`. Do not loosen `/health`.

**Owner:** release/CI. **Dependencies:** health contract decision.

**Acceptance / negative control:** CI runs on `reconstruct_rust`; the smoke test passes while `/health` intentionally reports 503/NO-GO, and fails if the endpoint silently returns 200.

**Status: FIXED 2026-12-10** — `.github/workflows/ci.yml` push trigger now includes `reconstruct_rust`, the matrix Python is `3.11` (matching the venv), and the container smoke is a negative control: it fails on `200`, and passes only on `503` with `"trading_permitted": false` in the body. The `/health` implementation was not touched.

---

### F-11 — `graph_filter.py --check` is not a valid gate command

**Severity:** P2 — plan evidence integrity.

**Evidence:** `scripts/graph_filter.py` has no argument parser; `--check` is ignored and the script mutates `graph.json`. `plan/qna_plan.json:702,4740,5320` invoke `graph_filter.py --check`.

**Impact:** a plan task can claim a graph check that did not validate anything and mutated an artifact as a side effect.

**Remediation:** replace the acceptance command with `graph_gate.py` plus `check_graph_report.py`, and make any mutation explicit.

**Owner:** docs/tooling. **Dependencies:** plan task edit, `plan_lint.py`.

**Acceptance / negative control:** the corrected command sequence exits non-zero on a deliberately broken graph and does not silently mutate `graph.json` during a check.

**Status: FIXED 2026-12-10** — `scripts/graph_filter.py` gained an explicit `--check` that computes the filter in memory, reports prospective counts, and writes nothing (verified: `graph.json` mtime unchanged across a `--check` run); mutation remains the no-flag default. `plan/qna_plan.json` and `plan/UNIFIED_MASTER_PLAN.md` already carry `graph_gate.py` + `check_graph_report.py` rather than `--check`. Measured chain on 2026-12-10 after a full rebuild: `graphify update . --force --no-cluster` exit 0; filter `34755` nodes / `71076` edges, no archived paths; `graph_gate.py` **6/6 passed**, exit 0; `check_graph_report.py` PASS (`report==artifact: 34755 nodes · 71076 edges · commit a372ad98`).

---

## 3. Verification traps to keep visible

- `pypfopt` tests can pass vacuously; see F-07.
- `pre_send_gates.py` unit tests prove only dead code; see F-08.
- On-disk OOS evidence predates schema v2 and lacks `permission_entry`, `trade_list`, DSR, and PBO; `promote_strategy.py:205` refuses it with `EVIDENCE_SCHEMA_V2_REQUIRED`.
- PBO has no producer; DSR at three trials is plain PSR.
- CI's `/health` smoke is structurally red while capital is NO-GO.
- `graph_filter.py --check` was not a check before 2026-12-10; the command now computes in memory and writes nothing.
- Register counts conflict across `TRUTH.md`, `STATUS_INDEX.md`, and `docs/`; verify against code, not prose.
- `TRUTH.md` itself reports `docs/: 47 on disk`, which is false (at least 223 `.md` under `docs/`); do not inherit that count.

---

## 4. Recommended next-phase ledger entries

The coordinator should assign IDs and add these to `plan/qna_plan.json`; this report does not edit the ledger.

| Proposed title | Acceptance |
|---|---|
| Derive risk-reducing status from broker position | Negative control: opening order with `reduce_only=True` refused under LEVEL_1/2 |
| Re-check account identity/policy per send in exchange adapter | Terminal switch after connect refused; unknown type refused |
| Set `journal.broker_reconciled` only on complete deal reconciliation | Unobserved close keeps flag false |
| Correct OOS producer causality and refit | One-bar-edge synthetic series earns zero |
| Require OOS dataset provenance sidecar and sha256 | Missing/mismatched sidecar refused |
| Implement PBO/CSCV producer and deflated DSR | Randomized no-edge strategy reports PBO near 0.5 |
| Resolve `pypfopt` dependency or remove claimed surface | Clean install imports or explicit unsupported status; no vacuous pass |
| Wire or delete `pre_send_gates.py` | Live gateway refuses a limit violation, or module and references removed |
| Add active branch to CI and fix health smoke contract | CI runs on `reconstruct_rust`; 503/NO-GO contract asserted |
| Replace `graph_filter.py --check` acceptance command | Broken graph fails; check does not mutate silently |

---

## 5. Standing statement

Capital remains **NO-GO**. No strategy is admitted. No OOS evidence is independently reproducible. PBO is unmeasured. Broker reconciliation is not authoritative. No agent, specialist, or coordinator may change permissions, risk limits, kill-switch state, broker binding, or capital status.

**Disposition 2026-12-10:** F-01, F-02, F-03, F-04, F-07, F-08, F-10, and F-11 are FIXED with the controls listed above; F-09 is an accepted constraint (Rust execution stays unwired by design until a bridge, persistence, reconciliation, and founder cutover authorization exist). F-05 and F-06 remain PARTIAL: the cache dataset audits **CORRUPT**, so the producer refuses to emit admission evidence, and PBO is **NOT_MEASURED** because the three swept strategies form no parameter grid. Measured after the F-04 fix: 154 / 128 / 52 trades, net PF 1.004007 / 0.999842 / 1.103129, **0 of 3** clear the PF ≥ 1.30 and ≥ 200-trade bar. No gate moves without the measurement it names.
