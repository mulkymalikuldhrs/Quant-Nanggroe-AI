# T16.4 — Multi-account execution routing, per-account risk, journal tagging

- **Task**: `plan/qna_plan.json` T16.4 (W16)
- **Branch**: `reconstruct_rust`, HEAD `9ecd84bd`, dirty worktree (pre-existing manager.py live-quote/contract-size edits preserved)
- **Date (UTC)**: 2026-11-26T09:09Z
- **Status**: done

## What changed

### Routing — `engine/execution/base.py`, `engine/execution/manager.py`

| Piece | Behaviour |
|---|---|
| `Order.account_login: int = 0` | New trailing field; 0 = unspecified (all existing positional construction unchanged) |
| `ExecutionManager._route_order` | An order with `account_login > 0` is routed **only** to a connected broker whose `login` equals it; otherwise `RuntimeError` — never re-routed to another book |
| Untagged orders | Legacy primary/symbol routing unchanged; when the chosen broker reports a login, the manager adopts it (`order.account_login` filled) for the rest of the path |
| `MT5ExecutionBroker.login` | New property; the adapter previously exposed the login only inside `name` (`mt5-<login>`), so routing could not match it |

### Per-account kill switch

`ExecutionManager._kill_switch_for(login)`:

- login 0 → the manager's GLOBAL switch (unchanged).
- login > 0 → cached `KillSwitch(config=<same>, account=login)`; reuses the
  injected switch when it is already scoped to that login; returns `None`
  (fail-closed) when no switch is attached.
- Global slices still apply to every scoped switch, so a systemic halt is not
  narrowed away.

`execute_order` resolves `risk_manager` / `kill_switch` from the order's login
before the equity snapshot, then re-resolves from the routed broker when the
order did not name one. All kill-switch and risk checks in the path use those
locals; the audit row carries `account_login`.

### Per-account risk — `engine/execution/manager.py`, `engine/execution/builder.py`

- `register_account_risk_manager(login, rm)` + `_risk_manager_for(login)`:
  an order routed to a login is checked against that account's `RiskManager`
  (constructed with `account=login`, so its persisted equity keys are
  `risk:<name>:<login>` — already per-account since the T16.1/T16.3 work).
- Fallback to the default manager only when no scoped manager is registered;
  that can over-block, never widen.
- `builder._wire_account` registers a `RiskManager(account=login)` per wired
  terminal and seeds `peak_equity/current_equity` from that terminal's
  `account_info()`. Without seeding, the constructed 1,000,000 sentinel reads
  as a ~99% drawdown and the account would trip its own kill switch on the
  first order. The MT5 handle is also attached for realized-P&L reads.

### Journal tagging — `engine/journal_sync.py`

- `trades.account_login INTEGER DEFAULT 0` in the DDL + idempotent ALTER for
  existing journals + `idx_trades_account`. Legacy rows stay 0 (unknown).
- `sync_mt5_deals` writes the terminal's login on insert; on update it only
  fills a row whose login is still 0 (`CASE WHEN account_login > 0 THEN
  account_login ELSE ? END`) so a better-informed writer is never overwritten.
- `record_open(..., account_login=0)` / `record_close(..., account_login=0)`
  tag new rows; `record_close` fills only rows still at 0.
- Pre-fetched deal batches (the daemon path) initialise the login to 0 before
  `if deals is None:` — without that, the later reference raised `NameError`
  per deal and silently dropped every row.

## Verification (executed)

```text
.venv\Scripts\python.exe -m pytest tests/test_multi_account_execution.py -q
8 passed

.venv\Scripts\python.exe -m pytest \
  tests/test_multi_account_execution.py tests/test_close_path_outcome.py \
  tests/test_journal_row_identity.py tests/test_journal_single_source.py \
  tests/test_journal_unresolved.py tests/test_mandated_stop_loss.py \
  tests/test_broker_order_route_uses_execution_manager.py tests/test_copytrade.py -q
72 passed

.venv\Scripts\python.exe -m pytest \
  tests/test_kill_switch_account_scope.py tests/test_kill_switch_severity.py \
  tests/test_kill_switch_halt_visibility.py tests/test_kill_switch_api_fail_closed.py \
  tests/test_kill_switch_reset_cannot_clear_level3.py tests/test_broker_accounts.py \
  tests/test_account_toggle_api.py tests/test_account_policy.py \
  tests/test_entrypoint_kill_switch.py tests/test_execution_hooks.py \
  tests/test_exit_wiring.py -q
163 passed, 1 failed (pre-existing, see below)

.venv\Scripts\python.exe scripts/check_imports.py   -> clean
.venv\Scripts\python.exe plan/plan_lint.py          -> PASS
```

New `tests/test_multi_account_execution.py` (8 tests):

1. Order naming A routes to A's terminal; B to B's.
2. Disconnected account A's order is refused (`RuntimeError`), not re-routed to B.
3. Untagged order keeps legacy primary routing.
4. **Negative control**: A halted at level_1 → A's order returns `None` and
   never reaches A's broker; B's order fills. (Asserts A's denial, so B's
   success cannot be vacuous.)
5. Each account is checked by its own `RiskManager` (`risk_a.calls`,
   `risk_b.calls`).
6. `register_account_risk_manager(0, rm)` raises.
7. `record_open`/`record_close` persist `account_login`.
8. A legacy journal without the column is migrated; legacy rows stay 0.

## Known failure (not caused by this change)

`tests/test_entrypoint_kill_switch.py::test_the_manager_records_the_denial_distinctly_for_its_consumers`
fails at the uncommitted `manager.py` live-quote guard
(`RISK_VETOED / LIVE_PRICE_UNAVAILABLE`), which pre-dates T16.3/T16.4. The
stub broker has no `get_current_price`, so the order is blocked before the
permission-denial path. Reported, not papered over.

## Residual risk / follow-up

- The equity snapshot block runs before routing when the order is untagged, so
  a broker-derived login uses ks values from the default manager for that one
  call. Tagged orders (the multi-account path) are unaffected. No capital
  authority is granted; capital remains NO-GO.
- Per-account flatten through one `ExecutionManager` uses the manager's MT5
  handle; true per-terminal flatten belongs to the T16.5 adapter work.
- `RiskManager` itself was not modified: per-account state already keys on
  `_account`, and selection by login is enforced in the manager.
