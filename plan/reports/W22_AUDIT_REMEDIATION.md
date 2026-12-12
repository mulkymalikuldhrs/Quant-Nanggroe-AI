# W22 audit remediation — P1-09, P1-10, P1-11, P1-14, P1-17

Date: 2026-12-02
Branch: `reconstruct_rust`
Scope: five open P1 findings from `plan/reports/FULL_AUDIT_2026-12-01.md`.
Capital status: **NO-GO**. No permission, risk-policy, kill-switch, account-binding, or `tradable` change was made.

## Summary

| Finding | Status | Enforcement now |
| --- | --- | --- |
| P1-09 two lifecycle stores | Fixed | `StrategyLifecycleManager` is the only disable store; the `__disabled__` parameter sentinel is deleted |
| P1-10 unpinned evolution config + remote risk thresholds | Fixed | Config path is repo-anchored; `POST /api/evolution/config` is ADMIN-only, allowlisted, and rejects risk thresholds |
| P1-11 evolution drawdown from P&L ratio | Fixed | Drawdown gate reads `DrawdownMonitor.current_drawdown` through an injected provider; unmeasured never fires |
| P1-14 plaintext credential disclosure | Fixed | `GET /api/credentials` returns presence/last-4 metadata; file is 0600 on POSIX; omitted secrets survive PUT |
| P1-17 phantom slice orders | Fixed | `/trading/slice-order` requires a role and returns 501; it never reports `pending` |

## P1-09 — single strategy lifecycle store

**Evidence before:** `quant_nanggroe/engine/evolution/strategy_disabler.py` wrote `__disabled__` into evolved parameters while `StrategyLifecycleManager` kept a separate JSON state. A strategy could be disabled in one store and viable in the other.

**Change:**
- `strategy_disabler.py` delegates disable/enable to `StrategyLifecycleManager`, refuses names with no lifecycle record, and returns `True` only when state actually changed.
- `strategies/registry.py` no longer reads or writes the `__disabled__` sentinel. `_instantiate`, `create_all`, and `viable_strategies` refuse non-ACTIVE persisted records. Names with no record remain viable, preserving first-run behavior.
- `tests/test_demotion.py`: the old sentinel test is replaced by `test_legacy_sentinel_no_longer_disables`; added `test_persisted_kill_is_honored_without_manager_argument`.
- New `tests/test_strategy_disabler_lifecycle.py` covers persist/disable/enable, unknown-name refusal, and no-op return values.

**Negative control:** `tests/test_strategy_disabler_lifecycle.py::test_disable_refuses_unknown_strategy_without_lifecycle_record`.

## P1-10 — evolution config authority

**Evidence before:** `evolution_config.py` resolved `data/evolution_config.json` from the process CWD, and any authenticated caller could POST arbitrary keys, including `drawdown_trigger`, `max_drawdown_allowed`, `min_sharpe`, and `min_win_rate`.

**Change:**
- `_DEFAULT_PATH` is anchored to the repository root.
- `POST /api/evolution/config` calls `_require_admin` and only accepts `_WRITABLE_KEYS`: operational cadence/flags and `update_weights`.
- `_coerce` enforces the default value's type; unknown keys and every risk threshold return HTTP 400.
- New `tests/test_evolution_config_authority.py` covers ADMIN enforcement, allowlist, type coercion, and risk-key rejection.

**Negative control:** `tests/test_evolution_config_authority.py::test_risk_threshold_key_is_not_writable`.

## P1-11 — equity drawdown trigger

**Evidence before:** `evolution_scheduler.py` divided cumulated P&L by its own peak and compared that ratio to `drawdown_trigger`. A profitable account giving back earnings could report a large “drawdown”; the real account equity was never read.

**Change:**
- `_pnl_drawdown_ratio` is deleted. `EvolutionScheduler` accepts `drawdown_provider: Callable[[], float | None] | None`.
- The gate compares the provider's fraction (0.08 = 8%) with `drawdown_trigger / 100.0`, clamps at 1.0, and treats `None`, negative, NaN, malformed, or raising providers as **unmeasured**: no fire, reason says `equity drawdown unavailable`.
- Callers inject the real value:
  - `engine/agentic/autonomous.py` reads `self._em._risk_manager.drawdown_monitor.current_drawdown`.
  - `hedge_fund/portfolio/main.py` adds `_current_equity_drawdown()` using `ExecutionManager.get_risk_manager().drawdown_monitor.current_drawdown`.
- New `tests/test_evolution_drawdown_trigger.py` covers above/below trigger, unavailable, raising, malformed, and the negative control where all P&L is positive but equity is 8% down.
- `tests/test_evolution_reads_real_journal.py` drops the three P&L-ratio tests and pins that a P&L give-back alone no longer fires.

**Negative control:** `tests/test_evolution_drawdown_trigger.py::test_positive_pnl_with_deep_equity_drawdown_still_triggers`.

**Limitation:** the gate is inert until an EvolutionScheduler caller supplies a provider. That is deliberate: an absent measurement must not become a fabricated zero. Both known callers now supply one.

## P1-14 — credential disclosure

**Evidence before:** `GET /api/credentials` returned stored API keys, broker passwords, exchange secrets, and LLM keys in plaintext to any authenticated admin session.

**Change:**
- `credentials.py` masks `apiKeys`, `brokers`, `exchanges`, and `llmKeys`: secret fields are removed and replaced by `has_<field>` plus `<field>_last4`.
- `PUT` restores a stored secret when the incoming item omits that field, because the UI now receives metadata rather than the secret.
- `_save` creates the file with `os.open(..., 0o600)` and enforces 0600 on POSIX.
- `dashboard/src/app/settings/page.tsx` treats `key`, `password`, and `secret` as optional, shows last-4 placeholders, and never sends a masked placeholder back as a new secret.
- `tests/test_api_fail_open.py` asserts raw secrets are absent from the GET body, omitted secrets survive a masked round-trip, and POSIX permissions are 0600.

**Negative control:** `tests/test_api_fail_open.py::test_get_credentials_never_returns_raw_secret`.

**Decision:** no separate reveal endpoint was added. The audit suggested one with audit logging; until such an endpoint has its own authorization and audit design, returning presence metadata is the safer complete fix.

## P1-17 — phantom slice orders

**Evidence before:** `/trading/slice-order` returned `status: "pending"` and scheduled nothing.

**Change:** the route now calls `require_role(http_request)` and raises HTTP 501 with `Order slicing is not implemented; no slices were scheduled`. No state is written.

**Negative control:** `tests/test_slice_order_unimpl.py::test_slice_order_never_returns_pending_status` asserts the response never contains `pending`; a VIEWER token receives 403.

## Verification

All commands executed on 2026-12-02 in `C:/qna_main`.

| Command | Result |
| --- | --- |
| `.venv/Scripts/python.exe -m pytest tests/test_evolution_drawdown_trigger.py tests/test_evolution_reads_real_journal.py -q -p no:cacheprovider` | 32 passed |
| `.venv/Scripts/python.exe -m pytest tests/test_demotion.py tests/test_evolution_config_authority.py tests/test_slice_order_unimpl.py tests/test_api_fail_open.py tests/test_evolution_drawdown_trigger.py -q -p no:cacheprovider` | 47 passed, 1 skipped |
| `.venv/Scripts/python.exe -m pytest tests/test_autonomous_evolution_wiring.py -q -p no:cacheprovider` | 4 passed |
| `PYTHONPATH=. .venv/Scripts/python.exe scripts/check_imports.py` | clean |
| `.venv/Scripts/python.exe plan/plan_lint.py` | PASS, 0 errors, 7 warnings (mapping/checklist only) |
| `cd dashboard && npx tsc --noEmit` | exit 0 |
| `rg -n '__disabled__' quant_nanggroe/engine` | no matches |

Pre-existing unrelated modifications were preserved: `docs/auto/graphs/GRAPH_SCAN.html` and `quant_nanggroe/engine/risk/kill_switch.py` were not touched.

## Remaining risk

- P1-08, P1-12, P1-15, P1-16, P1-20, P1-21 remain open. P1-08 and P1-12 are money-path/authority issues and take priority.
- `W22` evidence does not make the system live-ready. Capital remains NO-GO; broker reconciliation and independent validation are still prerequisites.
- The dashboard shows last-4 placeholders, not a secret-reveal function. Operators replacing a credential must type the full new value.
