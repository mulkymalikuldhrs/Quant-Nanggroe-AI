# T16.3 — Account-scoped kill switch (state v2)

- **Task**: `plan/qna_plan.json` T16.3 (W16)
- **Branch**: `reconstruct_rust`, HEAD `9ecd84bd`, dirty worktree (pre-existing `manager.py` edits preserved)
- **Date (UTC)**: 2026-11-26
- **Status**: done

## What changed

`quant_nanggroe/engine/risk/kill_switch.py` only:

| Piece | Change |
|---|---|
| State schema | `{"version": 2, "global": {...}, "accounts": {"<login>": {...}}}`; flat legacy read as the GLOBAL slice |
| `_normalise_state` | Migrates flat→v2 on read; preserves any pre-existing `accounts` |
| `KillSwitch.__init__(config, account=...)` | New scope; `account=None/0/""` = GLOBAL |
| `set_account(login)` | Post-construction scope change (broker identity arrives after `__init__`) |
| `_reconcile` | Applies only this slice + global/others; never clears an in-memory latch on a file edit |
| `_flush(clear_all_accounts=...)` | Read-modify-write: replaces only its own login, preserves siblings |
| `activate` | Escalation guard is per-slice; effective level = max(own, others) |
| `deactivate` | Clears only its own slice; global instance clears the board (operator reset) |
| `reset` | Same scoping; global path keeps approval gate for level 3 |
| `check_auto_activate` / `can_trade` / `can_hold_positions` | Use effective level, which includes global + own |
| `KillSwitchEvent` | New `account` field ("" = global); audit JSONL records it |

Rules enforced:

- **R1** keyless/legacy file = GLOBAL → halts every account.
- **R2** unreadable/corrupt file = GLOBAL fail-closed (existing behaviour, kept).
- **R3** unresolved login (`account=None`) sees global + every account entry → halts if any is halted.
- Scoping can only **narrow** a halt. A's halt never blocks B; B's level 3 is never downgraded by A.

## Tests

New `tests/test_kill_switch_account_scope.py` (9 + negative control):

1. A halt does not block B (asserts A *is* blocked — non-vacuous).
2. Keyless file halts A, B and unresolved.
3. Unreadable file halts A, B and unresolved.
4. Unresolved login halts on another account's halt.
5. A's activation neither downgrades nor is blocked by B's level 3.
6. Deactivate clears only A; event names A.
7. `_flush` preserves the sibling account.
8. Flat file migrates to v2 without losing the global halt.
9. Risk constants unchanged (`MAX_DRAWDOWN_PCT=0.1`, `DAILY=-0.016`, `WEEKLY=-0.024`).

Two contract tests updated for the v2 shape (they inspect the file directly):
`tests/test_kill_switch_severity.py` (weekly breach persistence) and
`tests/test_kill_switch_halt_visibility.py` (cross-process reset). Behaviour
asserted is unchanged; only the JSON path moved to `state["global"]`.

## Verification (executed)

```text
.venv\Scripts\python.exe -m pytest \
  tests/test_kill_switch_account_scope.py tests/test_kill_switch_severity.py \
  tests/test_kill_switch_api_fail_closed.py tests/test_kill_switch_halt_visibility.py \
  tests/test_kill_switch_reset_cannot_clear_level3.py \
  tests/test_kill_switch_basis_fail_closed.py \
  tests/test_auto_kill_requires_attribution.py tests/test_kill_switch_flatten.py -q
118 passed, 1 warning in 17.90s   (exit 0)
```

## Deferred (T16.4)

Binding `broker.login` into `KillSwitch.set_account()` on
`ExecutionManager.add_broker`/`set_kill_switch` is execution-routing work and
was intentionally left to T16.4. Until then every manager-owned switch stays
GLOBAL, i.e. over-broad but fail-closed — never narrower than before.

## Residual risk / known behaviour

- A running process keeps its in-memory halt after another process clears the
  file (pre-existing, pinned by `test_a_running_switch_latches_active_until_restart`). Safe direction; restart to converge.
- A GLOBAL deactivation clears every account slice (documented operator reset).
- `data/kill_switch_state.json` was not read or written; it remains the live
  keyless level_3 halt.
- `tests/test_entrypoint_kill_switch.py::test_the_manager_records_the_denial...`
  fails at HEAD's uncommitted `manager.py` live-quote guard
  (`LIVE_PRICE_UNAVAILABLE`), unrelated to the kill switch; not touched.
