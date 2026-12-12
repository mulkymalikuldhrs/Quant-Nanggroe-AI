# Execution safety re-verification — 2026-12-11

Read-only specialist audit (`ExecutionSafetyAudit`) re-verified against
`reconstruct_rust`; the coordinator then applied the `reduce_only` publication
fix and reran the narrow suites. Capital remains **NO-GO**.

Branch `reconstruct_rust`. No build, no `cargo`; disk headroom below the 6.0 GB
compile gate (ADR-0009).

## Status summary

| # | Claim (2026-12-10 wording) | Status 2026-12-11 | Evidence |
|---|---|---|---|
| 1 | Caller-asserted `reduce_only` skips admission/edge/size gates | **CLOSED** | `engine/execution/order_gateway.py:638-651` |
| 1a | `MaxPositionGuard` read the raw caller flag | **FIXED this window** | `engine/execution/manager.py:703-708`, `:976-999`; `tests/test_reduce_only_provenance.py` |
| 2 | `exchange/mt5_broker.py` does not re-check identity per send | **PARTIAL** — `place_order` checks (`:734-745`); cancel/modify/close do not (`:821`, `:962`, `:1044`) | `exchange/mt5_broker.py` |
| 3 | `pre_send_gates.py` is dead code | **RETIRED** — module absent, no importer | `rg pre_send_gates` |
| 4 | `journal.broker_reconciled` never assigned | **PARTIAL** — live `@property`, weak predicate | `engine/evolution/evolution_journal.py:233-269` |
| 5 | Rust execution crates unwired | **UNCHANGED** | `rust/qna-execution`, `rust/qna-order-gateway` |

## 1. `reduce_only` — bypass closed, publication fixed

`order_gateway.send_order_request` (`:638-651`) replaces the caller's flag with
`_prove_risk_reducing` **before** the kill-switch, permission, admission, and
size gates. `REMOVE` is exempt by design; `SLTP` requires
`_prove_sltp_tighten`; everything else requires `verify_risk_reducing` against
the live book. The Python proof delegates to the Rust `qna-reduction-py` module
and denies every request when the native module is absent.

Residual defect found by the audit and fixed here: `execute_order` kept the
proven verdict only in a local variable, while `MaxPositionGuard.check`
(`guards/max_position.py:53-59`) reads `order.metadata["reduce_only"]`. An
unproven `True` therefore measured `|current - order|` instead of
`|current| + |order|` and could pass an opening order the size guard should have
blocked.

Fix:

- `manager.py:703-708` — after the pre-guard proof, publish
  `order.metadata["reduce_only"] = _risk_reducing` when the caller claimed it.
- `manager.py:976-999` — the kill-switch proof re-uses the saved
  `_reduce_claimed` (not the possibly-rewritten metadata) and publishes the
  second proven verdict.
- `execute_order_copytrade` forces the proven `False` before `_run_guards`,
  matching its documented "treat every request as opening risk" contract.

Negative control and positive control: `tests/test_reduce_only_provenance.py`.

- Empty book + claim `True` → guard sees `False`, broker receives `False`.
- Patched verifier returning `True` → guard sees `True`, broker receives `True`.

Verification run 2026-12-11: `2 passed`; related suites
(`test_aggregate_risk_limits`, `test_kill_switch_flatten`,
`test_broker_kill_switch_gate`, `test_config_auth_and_exit_exemptions`,
`test_close_path_outcome`, `test_copytrade_account_controls`) `62 passed`.

## 2. MT5 identity continuity — OPEN (closed 2026-12-12; text below preserved)

**Update 2026-12-12:** the code now calls
`_assert_account_policy_at_send()` at `cancel_order:813`,
`modify_position:960`, and `close_position:1000` before every
`send_order_request`; `_resolve_policy_identity` re-reads the live session and
refuses unknown identity. A negative control was added in
`tests/test_mt5_exchange_identity_gate.py::test_a_policy_refusal_blocks_cancel_modify_and_close`
and the file passes 10/10. The paragraphs and line table below are the original
2026-12-11 evidence and are retained, not deleted.

`exchange/mt5_broker.py` `place_order` re-reads live login/server and calls
`evaluate_account` per send. The risk-reducing sends do not:

| Method | Line | Behaviour |
|---|---|---|
| `cancel_order` | 821 | `risk_reducing=True`, no `evaluate_account` |
| `modify_position` | 962 | `risk_reducing=True`, no `evaluate_account` |
| `close_position` | 1044 | `risk_reducing=True`, no `evaluate_account` |

No bound login/server is stored, so a terminal login switch mid-session is not
detected on those three sends. This conflicts with the absolute `ANALYSIS_ONLY`
prohibition in `engine/execution/account_policy.py`.

Remediation must not trap open risk: a close refused after a login switch is an
uncontrolled loss. The design decision is therefore explicit — refuse
**opening** sends always, and for risk-reducing sends either (a) allow only when
the current account is the same identity and otherwise require operator
confirmation while recording an audit event, or (b) route all sends through a
bound-identity adapter that re-resolves per call. Owner: founder decision on
policy (a) vs (b). Acceptance: negative control showing a login switch refuses
or flags each of the three sends, with the close path still able to reduce a
proven position under an authorized identity.

## 3. `pre_send_gates` — retired

The module is absent from the worktree and has no importer. It must not be cited
as a live control anywhere.

## 4. `journal.broker_reconciled` — live, too weak

`EvolutionJournal.broker_reconciled` is a `@property` (`:233-269`) and the
canonical journal currently satisfies it (146 rows, 10 closed, 0 unresolved),
which lets `autonomous._run_evolution_cycle` report `applied=True`. But the
predicate is `pnl IS NOT NULL ∧ outcome != 'unresolved'`:

- it does not require the `broker_deal` provenance tag;
- it accepts `pnl = 0` that the same module's docstring calls "not a measured
  result";
- 6 of 10 closed rows have an empty `close_reason`.

Journal-derived performance therefore remains non-authoritative for admission.
Remediation: require a broker deal id/tag and a non-zero realized PnL, or keep
the admission gate closed on journal evidence explicitly. Acceptance: a test
proving a row with `pnl=0` and no deal tag does not satisfy the property.

## 5. Rust execution crates — updated 2026-12-11

`qna-execution` and `qna-order-gateway` remain in-memory libraries. A new
`qna-runtime` crate now composes them with `qna-risk-engine`,
`qna-strategy`, and a `BrokerAdapter` boundary: signal → request → risk →
gateway → broker, with broker state written back through
`OrderGateway::apply_broker_state` and kill-switch state read from an
independent `KillSwitchSource` per order. The only adapter is
`SimulatedBroker`; it never touches a venue. There is still no PyO3 bridge and
no connection to the Python order path, so the Python sanctioned path above is
unchanged. Verification in `C:/qna_rust`: `cargo test --workspace --offline`
180 passed, `cargo clippy -D warnings` clean, `cargo fmt --check` clean.
`GET /api/rust-health` is the only Rust-served route (503, capital NO-GO); all
recorded paths still proxy to Python.

## 6. Adapters outside the sanctioned chain — OPEN

- `exchange/alpaca_broker.py` — permission check only; no kill switch, no size
  gate.
- `engine/execution/brokers/vibe_broker.py` — paper-only behind
  `QNA_ALLOW_PAPER=1`.

Raw `mt5.order_send` inventory in tracked Python: **zero**
(`scripts/order_send_gate.py` `ALLOWED={}`). The wire calls live in the
gitignored `external/mt5x` vendored repo, behind MT5X's own gate stack.

## Standing constraints

- Capital **NO-GO**; trading permission map `"strategies": {}`.
- Nothing here commits, pushes, or authorizes live execution.
