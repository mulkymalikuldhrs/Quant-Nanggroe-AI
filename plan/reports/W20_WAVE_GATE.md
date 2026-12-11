# W20 Wave Gate — GeneLoader sandbox hardening + copytrade guard completion

**Date:** 2026-11-29
**Branch:** `reconstruct_rust`
**Scope:** W20 tasks in `plan/qna_plan.json`: T20.1 (done, prior session), T20.2 (done, this session).
**Capital status:** NO-GO. Nothing admitted; no risk widened; observability/safety work only.

## T20.1 — GeneLoader sandbox: no exec_module of unverified gene files — DONE

Closed in a prior session; evidence `plan/reports/W18_T18.2_EVIDENCE.md`
(GeneLoader default-deny allowlist, isolated execution, no `exec_module` of
unverified gene files).

Re-verified this session:

```
pytest tests/test_gene_loader_sandbox.py -q
  → 9 passed (includes negative control
    test_malicious_gene_excluded: a gene importing broker/execution/
    permission code is refused, not executed)
```

## T20.2 — Copytrade guard inputs: real account state and mandated-SL propagation — DONE

### Checklist item 1: real account state wired into copytrade guards

Implemented in T19.3 (per-leg gating); confirmed present this session in
`execute_order_copytrade` (manager.py ~:1355): each leg's `check_trade` is
called with the leg's REAL resolved `account_balance` (via
`broker.get_account()`), and a `VETOED` verdict vetoes that leg only
(`COPYTRADE_LEG_VETOED` audit), not the broadcast.

### Checklist item 2: risk-mandated SL propagation to each clone (this session)

**Gap closed:** the leg's `check_trade` verdict may carry
`stop_loss_required_pct` (RiskGate sets it when the order carries no stop —
risk/checks.py MANDATORY_STOP_LOSS_PCT path). The copytrade path read the
verdict only for veto and then submitted clones with NO stop: clones traded
stop-less while the audit said risk was enforced.

**Fix** (`quant_nanggroe/engine/execution/manager.py`, per leg, after the
verdict, before clone submit):

- Mandate present + not reduce-only + directional → derive the stop price
  from the clone's entry and side (`entry ∓ entry × pct/100`), write both
  `stop_loss` and `stop_price` on the CLONE (per-leg independence preserved;
  no mutation leaks across legs).
- No entry price (stop distance unmeasurable) → leg REJECTED
  `STOP_LOSS_UNPRICABLE`, no broker submit — matches `execute_order`'s
  refusal-not-guess policy.
- Derived stop non-positive → leg REJECTED `STOP_LOSS_NON_POSITIVE`.
- Reduce-only (close) legs never get an invented stop.
- All three refusals emit `COPYTRADE_LEG_VETOED` audits and veto only that
  leg.

### Tests (`tests/test_copytrade_account_controls.py` — 7 cases)

Pre-existing (T19.3): `test_zero_balance_veto_blocks_broadcast` (the ledger's
named negative control), `test_each_leg_is_vetted_by_its_own_risk_manager`,
`test_account_scoped_halt_blocks_only_that_leg`,
`test_disconnected_leg_still_skipped`.

New (this session, written RED first — pre-fix failures: clones carried
`stop_loss=None`; unpricable leg was broadcast FILLED):

- `test_mandated_sl_is_applied_to_each_clone` — every broker clone carries
  the mandated 2% stop at `entry × (1 − pct/100)` for BUY, on both
  `stop_loss` and `stop_price`.
- `test_mandated_sl_unpricable_leg_is_vetoed_not_broadcast` — negative
  control: no entry price → both legs REJECTED `STOP_LOSS_UNPRICABLE`,
  neither broker received an order.
- `test_mandated_sl_leaves_reduce_only_legs_alone` — close clone carries no
  invented stop.

### Verification (executed, exit 0)

```
pytest tests/test_copytrade_account_controls.py -q -p no:cacheprovider
  → 7 passed (RED pre-fix: 2 failed for the right reasons)
pytest tests/ -q -k "copytrade or execution" -p no:cacheprovider
  → 75 passed, 2 skipped
pytest tests/test_gene_loader_sandbox.py tests/test_copytrade_account_controls.py -q
  → 16 passed
compileall quant_nanggroe/engine/execution/manager.py → OK
```

## W20 verdict

Both W20 tasks DONE with executed acceptance commands, negative controls
passing (malicious gene excluded; zero-balance leg blocked; unpricable leg
blocked; stop-less-clone path eliminated), and evidence at stable paths.
Wave gate: **PASS**.
