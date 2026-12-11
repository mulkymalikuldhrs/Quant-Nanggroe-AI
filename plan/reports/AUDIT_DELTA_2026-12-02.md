# Audit Delta — 2026-12-02

Post-W22 remediation of the open P1 findings from `plan/reports/FULL_AUDIT_2026-12-01.md`.
Capital remains **NO-GO**. A passing gate below proves the negative controls
reject their invalid cases; it does not prove trading edge or operational
readiness.

| ID | Finding | Severity | Remediation | Evidence |
|----|---------|----------|-------------|----------|
| P1-08 | Opening size gate constructed a fresh `RiskManager()` when no manager was passed, gating against empty PnL/equity state | P1 | `order_gateway._gate_size` now resolves the `ExecutionManager`'s attached `RiskManager` and refuses with `RISK_AUTHORITY_MISSING` when absent. `services.get_risk_manager` reuses the same instance instead of constructing a second book. | `quant_nanggroe/engine/execution/order_gateway.py`, `quant_nanggroe/services.py`, `tests/test_p1_risk_auth_and_params.py` |
| P1-12 | `StrategyRegistry.update_params` persisted evolved defaults with only a log line; no attributable record | P1 | Mutations now append a JSONL row (timestamp, actor, strategy, prior params, new params). An unwritable ledger raises so an accepted evolution cannot be silent. Evolved-defaults path is repo-anchored, not CWD-relative. | `quant_nanggroe/engine/strategies/registry.py`, `tests/test_p1_risk_auth_and_params.py` |
| P1-15 | `config/credentials.json` third-party `apiKeys` were registered as inbound API auth with `UserRole.ADMIN` | P1 | Removed the `credentials.json` → `APIKeyAuth` fallback. Only explicit `QNAI_API_KEY` authenticates. `bootstrap_env` no longer promotes `apiKeys[0]` into `QNAI_API_KEY`. | `quant_nanggroe/api/app.py`, `quant_nanggroe/api/routes/credentials.py`, `tests/test_p1_risk_auth_and_params.py` |
| P1-16 | Strategy toggle/params endpoints mutated in-memory state with no role check and no persistence | P1 | Both endpoints require `UserRole.ADMIN`; state persists atomically to repo-anchored `data/strategy_config.json` and is reloaded at import. Toggle remains display/selection state and does not call `StrategyLifecycleManager.mark_active`, so it cannot resurrect KILLED/HIBERNATING strategies. | `quant_nanggroe/api/routes/strategies.py`, `tests/test_p1_risk_auth_and_params.py` |
| P1-20 | Runbook drills were not proven isolated; production kill-switch state could be touched | P1 | `scripts/kill_switch_drill.py` passed in a temporary state directory: LEVEL_3 activation persists, new risk and holds are refused, LEVEL_3 reset is refused without approval. Production state is read-only and only with `--verify-prod-inactive`. | `scripts/kill_switch_drill.py`, run output 2026-12-02 (`DRILL PASSED`) |
| P1-21 | Watchdog assumed POSIX `/root`, `/proc`, and `os.kill(pid, 0)` | P1 | State/launcher paths are env-overridable and repo-relative by default; the Python watchdog probes liveness with `OpenProcess`/`GetExitCodeProcess` on Windows (`os.kill(pid, 0)` only on POSIX) and clears aged PIDs only where procfs exists. The PowerShell watchdog is detection-only by default; opt-in restart forces live flags to zero. `install_windows_tasks.ps1` provides idempotent backup/watchdog registration with `-DryRun`/`-Uninstall`. Runbook documents that `qna-heartbeat.sh` remains POSIX-only. | `scripts/qna-watchdog.py`, `scripts/qna-watchdog.ps1`, `scripts/install_windows_tasks.ps1`, `docs/runbooks/maintenance.md`, `tests/test_windows_ops_scripts.py`, `plan/reports/P1_20_P1_21_OPS_2026-12-02.md` |

## Residual risk

- P1-08 resolves the ExecutionManager's **default** manager. `ExecutionManager._risk_manager_for(login)`
  still selects a per-account manager inside `execute_order`; a connector that
  calls `send_order_request` directly does not pass a login, so the terminal
  re-check uses the default book. The fill-connected default is strictly better
  than a fresh object, but per-account threading remains a follow-up finding.
- `data/strategy_config.json` is selection state, not trading authority. Runtime
  disable/admission still flows through the lifecycle manager and permission
  gates.
- P1-21 ships an idempotent registration script, but this session did not
  register or modify host Task Scheduler entries; verification covered
  `-DryRun` and detection-only behavior.

## Verification commands (run 2026-12-02)

```
.venv/Scripts/python.exe -m pytest tests/test_p1_risk_auth_and_params.py tests/test_windows_ops_scripts.py -q
# 20 passed

.venv/Scripts/python.exe -m pytest tests/test_p1_risk_auth_and_params.py tests/test_demotion.py tests/test_evolution_config_authority.py tests/test_slice_order_unimpl.py tests/test_api_fail_open.py tests/test_evolution_drawdown_trigger.py -q
# 54 passed, 1 skipped

.venv/Scripts/python.exe -m pytest tests/test_p1_risk_auth_and_params.py tests/test_windows_ops_scripts.py tests/test_order_send_routing.py tests/test_demotion.py tests/test_evolution_config_authority.py tests/test_slice_order_unimpl.py tests/test_api_fail_open.py tests/test_evolution_drawdown_trigger.py -q
# 87 passed, 2 skipped

.venv/Scripts/python.exe scripts/check_imports.py
# clean

.venv/Scripts/python.exe plan/plan_lint.py
# PASS

.venv/Scripts/python.exe scripts/verify_truth.py --check
# up to date
```
