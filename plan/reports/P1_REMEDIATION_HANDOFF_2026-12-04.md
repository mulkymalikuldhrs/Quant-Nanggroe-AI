# P1 Remediation Handoff (from Full Audit 2026-12-04)

- Date: 2026-12-04 (WIB audit report received)
- Status: **handoff draft; no code changed by this pass**
- Scope: convert reported P1 findings into ordered remediation items with acceptance tests and closure evidence.
- Evidence baseline: external audit report provided by user; local static/source spot-check only where noted. Each item requires independent reproduction on current HEAD before closure.
- Guardrails: no live trading, no broker credentials/funded accounts, no permission/ledger/risk-limit changes, no kill-switch reset. Preserve dirty worktree.

## Priority Order (execute in this order)

| Order | P1 | Why first | Blocks |
|---:|---|---|---|
| 1 | P1.3 Backtest accounting | Corrupts edge/admission evidence; all strategy decisions depend on it | Q4 evidence, any admission |
| 2 | P1.1 LLM provider test override (W26) | Security boundary; small, isolated fix | Q6/Q8 security confidence |
| 3 | P1.2 Kill-switch escalation/reset policy | Safety boundary fail-closed behavior | live/paper safety signoff |
| 4 | P1.5 Non-finite equity false-safe drawdown | Risk boundary must reject invalid inputs | risk kernel parity/signoff |
| 5 | P1.4 Journal/account identity reconciliation | Data integrity; needs broker evidence, can run in parallel after 1-4 code fixes | Q4/Q8 evidence |

## P1.1 — LLM provider test endpoint accepts request URL/key override (W26 violation)

**Reported finding (external):** `ProviderTest` accepts `base_url`/`api_key` from request; admin can test arbitrary endpoint/key; contradicts W26 ("test only stored provider config, no arbitrary request URL/key override"). Local LLM via stored config remains allowed.

**Targets (verify):** `quant_nanggroe/api/routes/llm_providers.py`, `quant_nanggroe/llm/provider_settings.py`, `tests/test_llm_provider_settings.py`.

**Remediation:**
- Remove request-level `base_url`/`api_key` override from test payload/model/handler path.
- Test endpoint loads provider config + stored credential by provider id/name only; never uses caller-supplied secret/URL.
- Keep ADMIN authz on write/test endpoints; preserve masking of secrets in read responses.
- Return clear 4xx for missing stored config/credential; no outbound probe when unauthorized/invalid.

**Acceptance tests (add/adjust):**
- `test_llm_provider_test_rejects_request_url_override` (or schema rejects field).
- `test_llm_provider_test_rejects_request_api_key_override`.
- `test_llm_provider_test_uses_stored_config_only` (mock probe; assert called with stored URL/key, not payload values).
- `test_llm_provider_test_non_admin_denied_and_no_probe`.
- `test_llm_provider_put_post_requires_admin` (existing/strengthen).
- Regression: stored local-LLM provider (localhost/private URL from stored config) still testable by ADMIN.

**Closure evidence:**
- Diff shows no request credential/URL fields accepted by test route.
- Pytest target(s) pass with captured output.
- Negative control proves unauthorized request triggers no probe and mutates no config.
- Code review note confirming W26 decision satisfied.

## P1.2 — Kill-switch escalation + reset/cooldown policy ambiguity

**Reported finding (external):** `check_auto_activate()` returns early when already `ACTIVE`, so worse breach after first activation is not escalated by that path. `reset()` has Level 3 approval gate but can clear halt before cooldown after approval; `deactivate()` checks cooldown.

**Targets (verify):** `quant_nanggroe/engine/risk/kill_switch.py`, kill-switch tests/state fixtures.

**Remediation (requires explicit policy choice, default proposed fail-closed):**
- Define policy in code/docs: *severity is monotonic upward while active; Level 3 reset requires approval AND cooldown elapsed (or explicit emergency-reset command with separate audit event + reason + operator identity).*
- Remove/replace early-return so active state still evaluates incoming breach and escalates to higher severity when warranted; never de-escalate automatically.
- Emit audit event on escalation (`from_level`, `to_level`, trigger, timestamp, evidence).
- Make `reset()` and `deactivate()` consistent with chosen policy; if emergency reset exists, name it explicitly and require stronger evidence than normal reset.

**Acceptance tests:**
- `test_kill_switch_escalates_when_already_active` (LEVEL_1 active + severe breach => LEVEL_2/3 as policy defines).
- `test_kill_switch_no_deescalation_when_active`.
- `test_level3_reset_blocked_during_cooldown_even_with_approval` (or emergency-reset test if policy chooses that route).
- `test_level3_reset_requires_approval`.
- `test_deactivate_and_reset_policy_consistent`.
- Negative control: malformed/missing state file fails closed (no trade permission).

**Closure evidence:**
- Policy decision recorded (CANONICAL/AGENTS/ADR as appropriate) and matches implementation.
- Pytest pass + negative controls.
- Temporary-state reproduction from audit no longer reproduces.

## P1.3 — Backtest accounting untrustworthy

**Reported finding (external):** one round-trip recorded as two trades (`exit_reason="open"` entry record + close record). Forced close uses raw close price (no adverse slippage), exit commission recorded but not deducted from cash on forced-close path, equity curve recorded before forced close. Entry commission potentially double-counted in net stats. Baseline config reports commission/slippage values different from effective values.

**Targets (verify):** `quant_nanggroe/engine/backtest/engine.py`, `quant_nanggroe/engine/backtest/portfolio.py`, `quant_nanggroe/engine/backtest/metrics.py`, baseline/spec/config wiring, backtest tests.

**Remediation:**
- Separate position lifecycle events from completed-trade records; only completed round-trips count as trades for stats (or mark event type explicitly and filter metrics).
- Ensure PnL/commission accounting is single-source: entry commission applied once, exit commission applied once; net/gross defined and tested.
- Forced liquidation must use same fill/price model as normal exits: adverse slippage + commission deducted from cash + equity updated after close.
- Equity curve sampled after portfolio state is final for the bar/close event.
- Baseline/spec explicit values must not be overwritten by market defaults when user/spec provided them; add config-resolution test.
- Add invariants: `cash + position_value == equity`; `sum(trade_commissions) == reported_commissions`; no open "trade" counted in closed-trade stats.

**Acceptance tests:**
- `test_round_trip_produces_one_completed_trade`.
- `test_open_position_record_not_counted_as_completed_trade`.
- `test_entry_commission_not_double_counted`.
- `test_forced_close_applies_slippage_and_commission_to_cash`.
- `test_equity_curve_after_forced_close_matches_final_equity`.
- `test_baseline_explicit_fees_not_replaced_by_market_defaults`.
- Synthetic reproduction from audit re-run as regression fixture (deterministic prices).

**Closure evidence:**
- Repro script/pytest shows before/after expected values (trade count, net PnL, cash, equity, fees).
- Metrics definitions documented (gross/net/trade count).
- No change to live trading paths; backtest-only scope proven by tests.

## P1.4 — Trade journal not a performance source of truth

**Reported finding (external):** 145 records (112 open, 26 unresolved, 7 measurable outcomes), 138 no exit price, 144 no close reason, 145 no account login; root 0-byte DB exists; canonical is `quant_nanggroe/data/qna_trade_journal.db`.

**Targets (verify):** journal schema/write/read/reconciliation code, `quant_nanggroe/data/qna_trade_journal.db`, root `data/qna_trade_journal.db`, `TRUTH.md` generation inputs.

**Remediation:**
- Mark unresolved/incomplete records explicitly; exclude from performance metrics by default.
- Reconcile exits/account identity only from broker/deal evidence (MT5 deals/history export or adapter logs) with provenance fields (`source`, `reconciled_at`, `account_login`, `deal_id`/ticket).
- Quarantine/remove ambiguity of empty root DB (document canonical path; prevent accidental writes to wrong DB).
- Add integrity report command/test: counts by status, missing fields, duplicate tickets, unknown outcomes.

**Acceptance tests:**
- `test_journal_metrics_ignore_unresolved_records`.
- `test_journal_requires_provenance_for_reconciled_exit`.
- `test_canonical_journal_path_selected` / no writes to empty root DB.
- `test_reconciliation_does_not_guess_exit_or_identity` (negative control).

**Closure evidence:**
- Read-only reconciliation report artifact (counts before/after, records changed, evidence source per changed record).
- `TRUTH.md` regenerated only if measurement changed and command captured.
- No fabricated fills/PnL; unresolved remains unresolved when evidence missing.

## P1.5 — Non-finite equity yields false-safe drawdown

**Reported finding (external):** Python and Rust drawdown monitor treat `NaN` equity as `drawdown=NaN`, `is_breached=False`.

**Targets (verify):** Python drawdown monitor, `rust/qna-risk-core` drawdown kernel, `rust_drawdown.py` bridge, parity tests.

**Remediation:**
- Fail closed on non-finite inputs (`NaN`, `inf`, `-inf`) in both Python and Rust: reject update / mark breached-or-invalid per policy, emit reason code, no "safe" result.
- Bridge must propagate invalid-input error/status; callers must treat as DENY.
- Add input validation at upstream boundary where equity is sourced.

**Acceptance tests:**
- `test_drawdown_rejects_nan_equity_python`.
- `test_drawdown_rejects_inf_equity_python`.
- Rust unit test for NaN/inf input returns error/invalid state.
- Parity test: Python and Rust agree on non-finite handling.
- Negative control: non-finite input cannot produce `is_breached=False` healthy result.

**Closure evidence:**
- `cargo test --offline` + Python parity/targeted pytest outputs.
- Repro from audit no longer returns false-safe.

## Cross-cutting Closure Rules (Definition of Done per P1)

- Reproduce on current HEAD first; attach command, exit code, timestamp, artifact path.
- Add/keep a negative control proving the unsafe behavior is rejected.
- No weakening guards to pass tests.
- Update `docs/GAPS.md` / task ledger only through coordinator-owned files/process; do not hand-edit generated `TRUTH.md` except via generator.
- Minimal diff, one writer per file, preserve unrelated dirty files.

## Suggested Owner Split (non-binding)

- Code owner: executor (OMP/authorized agent) per file-scope tasks.
- Evidence owner: independent verifier reruns acceptance commands and confirms artifact.
- Policy owner (P1.2 reset/cooldown): founder decision if policy changes.

## Open Questions for Coordinator/Founder

1. P1.2: Is Level 3 "emergency reset" allowed to bypass cooldown with explicit approval+audit event, or must all resets obey cooldown?
2. P1.3: Canonical definition of "trade count" (completed round-trips only?) and net vs gross metrics for admission gates?
3. P1.4: Which broker/account evidence source is authoritative for reconciling the 145 journal records (MT5 deal history export, live adapter logs, both)?