# Q7 — Risk/execution parity and staged rollout

**Status: BLOCKED — not started; Q7.1 is not done**

This report replaces the 2026-11-29 stub that said "No Rust code exists". The
drawdown kernel exists, but no risk-authority or execution component has been
ported, so there is no risk/execution parity to report and no staged rollout to
authorize.

## Scope required by Q7.2

- `quant_nanggroe/engine/risk/` beyond `drawdown.py`:
  `trading_permission`, `manager`, `constants`, `kill_switch`, `checks`,
  `exit_manager`, sizing and portfolio limits.
- `quant_nanggroe/engine/execution/`: order gateway, pre-send gates, account
  policy, guards, reconciliation.
- A staged rollout that keeps Python authoritative until each unit passes
  parity, negative controls, benchmark, security review, and rollback.

## Current state

| Area | State | Evidence |
|---|---|---|
| Drawdown kernel | parity | `plan/reports/R1_DRAWDOWN_PORT.md` |
| Risk authority | Python | no Rust module |
| Execution gateway | Python | no Rust module |
| Broker adapter | Python / MT5X boundary | not ported |
| Staged rollout | none | no unit wired to Rust |

## Why it is blocked

1. **Q7.1 is not done.** Only the drawdown kernel has parity, and its benchmark
   is negative (ctypes path ~2.093x slower than Python). Plan Gate Q7 requires
   measurable benefit per migrated unit.
2. **No per-unit authorization.** Master plan §31 holds remaining `engine/risk`
   units in Python until the R1.1 independent review, founder acceptance of the
   mixed-runtime rollback policy, recorded baselines/replay fixtures, and
   explicit per-unit approval exist.
3. **Independent money-path review is absent.** The C ABI and the parity suite
   are self-reviewed. Q7.2 requires independent review of the money path.
4. **Disk.** 5.3 GB free is below the 6 GB compile gate.
5. **Capital.** NO-GO. No admitted strategy; no execution component can be
   staged live regardless of port status.

## Rollout rule if unblocked

Each unit: Python baseline → written contract → Rust implementation →
deterministic replay → property and negative tests → benchmark → security
review → canary → rollback verification. Python stays available until the
complete replacement passes. No silent fallback, no wholesale lift, no order
path change without the sanctioned execution gateway.

## Gate evidence

- Gate: Q7
- Result: FAIL
- Risk Rust modules: 0
- Execution Rust modules: 0
- Staged rollout: not started
- Blocking review: independent money-path review absent
