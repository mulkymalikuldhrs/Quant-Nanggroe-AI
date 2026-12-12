# Full-File Audit — 2026-12-07

Status: **coverage closed, semantic review open, capital NO-GO**.
Repository: `C:/qna_main`, branch `reconstruct_rust`, HEAD `067697b1bcd3f78d061247d82c34888ddf6049ee`.
Scope: every tracked file, plus untracked worktree files. Read-only except the one P1 fix recorded below.

> **Relocated 2026-12-11:** every path below that used to read `rust/…` now
> lives in the sibling project `C:/qna_rust/…`. The audit's findings are
> unchanged; only the location moved.

Machine ledgers:

- `C:/qna_rust/AUDIT_INDEX.csv` — path, slice, disposition, bytes, lines, sha256, kind.
- `C:/qna_rust/AUDIT_SLICES.csv` — path-to-slice assignment.
- `C:/qna_rust/AUDIT_FINDINGS.json` — pattern counts, parse errors, duplicate groups.
- `C:/qna_rust/AUDIT_STATS.md` — per-slice counts and masked path samples.
- `C:/qna_rust/COVERAGE.csv` — one disposition per tracked path.
- `C:/qna_rust/AUDIT_LEDGER.md` — closing ledger.

## 1. Coverage proof

| Measure | Result |
|---|---:|
| Tracked files | 2,801 |
| Assigned to exactly one slice | 2,801 |
| Unassigned | 0 |
| Duplicate assignments | 0 |
| Text files | 2,760 |
| Binary files | 25 |
| Other files | 16 |
| Unreadable | 0 |
| Python AST parse errors | 0 |
| Text lines measured | 842,757 |
| Duplicate content groups | 17 (50 files) |
| Untracked files indexed | 110 |

All 31 slices satisfy `found = text + binary + other + unreadable`. The per-slice table is in `C:/qna_rust/AUDIT_LEDGER.md`.

What this proves: every tracked file was opened, hashed, decoded when text, and Python-parsed when Python. It does **not** prove that all 842k lines received human-equivalent semantic review. Deep review was concentrated on the money path.

The 31-scout fan-out was attempted and failed: provider `503 no provider is available`, retries exhausted, 29 named scouts and `AuditRuntimeData` were killed. No scout report is claimed. The deterministic pass is the coverage proof.

## 2. Inventory shape

- 1,109 port targets: 1,066 Python files plus 43 runtime/config files.
- 138 analyzer units: 41 ready, 68 caution, 29 blocked.
- 291 test files kept as Python (the parity oracle; do not port tests first).
- 237 TypeScript files kept (dashboard stays Next.js).
- 494 tooling files kept out of scope.
- 249 docs/data files kept.
- 79 archived files kept but not ported.

Disposition totals in `C:/qna_rust/COVERAGE.csv`:

| Disposition | Files |
|---|---:|
| PORT-R5 | 823 |
| OUT-OF-SCOPE-TOOLING | 494 |
| KEEP-TESTS | 291 |
| DOC-DATA-KEEP | 249 |
| KEEP-TS | 237 |
| KEEP-TOOLING | 205 |
| PORT-R4 | 103 |
| ARCHIVE-KEEP | 79 |
| PORT-R2 | 75 |
| PORT-R1 | 62 |
| CONFIG-DATA-KEEP | 46 |
| PORT-R3 | 39 |
| DOC-KEEP | 25 |
| OTHER-KEEP | 23 |
| OUT-OF-SCOPE | 22 |
| KEEP-TS-ASSET | 9 |
| TOOLING-KEEP | 6 |
| PORT-R1.2 | 5 |
| OUT-OF-SCOPE-CODE | 3 |
| KEEP-RUST | 3 |
| DONE-R1.1 | 2 |

## 3. Duplicate and sprawl findings

17 duplicate-content groups cover 50 files. The large clusters are:

- 10 copies of empty/placeholder `__init__.py` and icon-like files.
- 9 copies of empty `__init__.py` files.
- 3 copies each of `BTC-USD_1d` and `BTC-USD_1h` drill CSVs under `plan/reports/q_gates/`.
- 2 copies each of several audit/gate text outputs and OpenAPI snapshots.

Strategy sprawl is real: `quant-strategies` contains 208 files / 22,703 lines. Do not port duplicated variants. Port the canonical family modules and prove parity against the Python family, not against every copy.

## 4. Dynamic and unsafe-pattern surface

Counts from `C:/qna_rust/AUDIT_FINDINGS.json`:

| Pattern | Count |
|---|---:|
| `numpy` | 388 |
| `pandas` | 370 |
| `fastapi` | 156 |
| `subprocess` | 104 |
| `sqlite` | 95 |
| `dynamic_import` | 85 |
| `uvicorn` | 36 |
| `torch` | 14 |
| `sklearn` | 13 |
| `flask` | 9 |
| `pickle` | 8 |
| `exec` | 6 |
| `eval` | 5 |
| `shell=True` | 3 |
| `yaml_load` | 2 |

`eval`/`exec`/`shell=True`/`pickle` are concentrated in tooling and tests, not in the order gateway. `quant_nanggroe/agents/coder.py` and `scripts/security_audit.py` are the notable executable/shell sites; they must not receive broker authority in any port.

## 5. Secret scan

The earlier note that `config/system_config.yaml:341-343` contained real secrets was **wrong**.

- `config/system_config.yaml:76/87/96/104/155` use `${ENV_VAR}` placeholders.
- `config/system_config.yaml:341-343` are environment-override mappings (`SECRET_KEY: "web_interface.security.secret_key"`), not values.
- Secret-shaped hits are deliberate fixtures in `tests/test_weekly_secret_scan.py`, `dashboard/src/lib/__tests__/categorized-logger.test.ts`, and `plan/reports/q_gates/Q8_BOOTSTRAP.md`.
- No real private key, AWS key, or provider key was found in tracked files.

Disposition: **no secret remediation needed from this scan**. Continue to keep real credentials in `.env`, which remains untracked.

## 6. Findings

### AUD-01 — P1 — Symbol scope dropped at the terminal permission gate — FIXED

`quant_nanggroe/engine/risk/trading_permission.py:539` called:

```python
evaluate_permission(load_permission(), strategy)
```

and discarded `symbol`. An admitted strategy validated on `EURUSD` could open `GBPUSD`.

Fix: pass `symbol=symbol` in the worktree. The surrounding symbol-scope implementation is pre-existing uncommitted work, and its negative control is likewise uncommitted; neither is included in this audit commit. Only the report is evidence of the defect and its intended contract. Verify the worktree before relying on the fix.

```python
evaluate_permission(perm, strategy, *, symbol)
```

with `SYMBOL_SCOPE_REQUIRED`, `SYMBOL_INVALID`, and `SYMBOL_NOT_PERMITTED` refusals. `symbol=None` preserves strategy-only health checks.

Negative control: `quant_nanggroe/tests/test_trading_permission_enforcement.py:90` `test_opening_refuses_symbol_outside_evidence_scope`.

Verification: `.venv/Scripts/python.exe -m pytest quant_nanggroe/tests/test_trading_permission_enforcement.py -q -p no:cacheprovider` → **7 passed**.

The Rust port of `trading_permission` must carry the symbol through evaluation; dropping it reproduces the defect.

### AUD-02 — P0 — Risk-reducing orders are trapped by pre-gate vetoes — **FIXED 2026-12-07**

Pre-fix finding: `RiskManager.check_trade` returned hard vetoes before it reached the risk-reducing override at `quant_nanggroe/engine/risk/manager.py:1000`:

| Line | Veto | Exempted `risk_reducing` before the fix? |
|---|---|---|
| 682 | `PNL_SYNC_STALE` | yes (`and not risk_reducing`) |
| 696 | `INVALID_ACCOUNT_BALANCE` | no — structural, intentionally still not exempt |
| 735 | `KILL_SWITCH_ACTIVE` | **no** |
| 788 | `MAX_DRAWDOWN_BREACHED` | **no** |
| 822 | `MARGIN_LEVEL_LOW` / `MARGIN_LEVEL_UNUSABLE` | **no** |
| 845 | `PORTFOLIO_CVAR_HIGH` | **no** |
| 854 | `VAR_CALC_FAILED` | **no** |

Resolution (worktree, 2026-12-07):

- Kill switch: an ACTIVE switch below `LEVEL_3` now permits `risk_reducing=True`; an **unreadable** switch still refuses even a close (`_ks_readable` gate).
- Drawdown breach: the breach is still recorded and activated at `LEVEL_3`, but the veto return is wrapped in `if not risk_reducing`.
- Margin and CVaR vetoes are wrapped in `if not risk_reducing`; a VaR calculation failure returns `VAR_CALC_FAILED` only for new risk and logs a warning for a close.
- Structural checks (`INVALID_ACCOUNT_BALANCE`, malformed inputs) still run for every order.
- `LEVEL_3` remains a hard block on closes by design, locked by `tests/test_broker_kill_switch_gate.py:60`.

Evidence:

- `tests/test_fail_closed_risk_guards.py` — 36 passed, including the cross-process switch close exemption, an unreadable-switch negative control, and drawdown/margin/CVaR close exemptions.
- `quant_nanggroe/tests/test_veto_guard_nonfinite.py` — 14 passed, including the `reduce_only` guard exemption and its negative control.
- `tests/test_kill_switch_flatten.py` + `tests/test_kill_switch_session_flatten.py` — 40 passed after removing the flatten workaround.
- Full AUD suite: `pytest tests/test_kill_switch_flatten.py tests/test_kill_switch_session_flatten.py tests/test_fail_closed_risk_guards.py quant_nanggroe/tests/test_veto_guard_nonfinite.py -q -p no:cacheprovider` → **90 passed**.

Remaining founder decision: accept the halt semantic (risk-reducing close passes below `LEVEL_3`) before any Rust port of this unit. The implementation is no longer blocked on code.

### AUD-03 — P2 — Flatten bypassed its own guard — **FIXED 2026-12-07**

`KillSwitch.flatten_open_positions` used to temporarily clear `GovernanceVetoGuard`'s kill-switch flag so the close could pass `_run_guards`. That was a process-wide race: a concurrent new order could slip through the cleared window, and a crash between clear and restore left trading unblocked or permanently blocked.

Resolution: the exemption now lives on the ORDER (`metadata["reduce_only"]`). `GovernanceVetoGuard.check` returns `allowed=True` for reduce-only orders before the kill-switch/loss-budget vetoes; `RiskManager.check_trade` applies the same exemption. The flatten no longer mutates any global flag.

Evidence:

- `tests/test_kill_switch_flatten.py::test_flatten_does_not_touch_the_governance_veto` — the fake veto records no `set_kill_switch_active` call.
- `tests/test_kill_switch_flatten.py::test_flatten_leaves_an_already_active_veto_active` — an active veto stays active.
- `tests/test_kill_switch_flatten.py::test_execution_manager_guard_pipeline_passes_a_reduce_only_close` — the real `ExecutionManager._run_guards` pipeline passes a reduce-only close while the real `GovernanceVetoGuard` is active, and refuses the same order without `reduce_only`.
- `quant_nanggroe/tests/test_veto_guard_nonfinite.py` — guard-level exemption and negative control.

Not claimed: a full `execute_order` end-to-end run through a stubbed broker, `RiskManager`, and `OrderGateway` is still not present. The unit-level guard, risk-manager, and manager-pipeline tests above cover the same decision at each layer, but the full broker-bound path remains a review item, not a proven claim.

### AUD-04 — P2 — 29 analyzer-blocked units need a contract decision

Blocked units do not mean "impossible"; they mean no direct PyO3 binding could be scaffolded. The 29:

| Unit | Blocking shape | Contract decision |
|---|---|---|
| `gui/` | PyQt6 | Stay Python or out of backend scope |
| `qna.py` | uvicorn/MT5/numpy/pandas | CLI entry; keep Python wrapper, expose service API |
| `quant_nanggroe/` | FastAPI/numpy/pandas/yaml | Package root; port leaf modules, not the package |
| `quant_nanggroe/agents/` | LangChain ecosystem | Keep Python; no broker authority |
| `quant_nanggroe/api/` | FastAPI/starlette | Keep Python API; Rust service behind it |
| `quant_nanggroe/api/routes/` | FastAPI/ccxt/MT5 | Keep routes; port domain services |
| `quant_nanggroe/core/` | package init | Inspect leaf files; port if pure |
| `quant_nanggroe/data/providers/` | vendor SDKs | Keep Python adapters |
| `quant_nanggroe/database/` | SQLAlchemy | Keep Python; Rust reads canonical DB only if contract exists |
| `quant_nanggroe/engine/` | mixed | Package root; port leaf risk/execution units |
| `engine/agentic/` | rdagent/LLM | Keep Python; advisory only |
| `engine/api/` | FastAPI | Keep Python |
| `engine/api/ws/` | FastAPI websocket | Keep Python |
| `engine/colony/` | pandas/pydantic | Evaluate per module |
| `engine/execution/brokers/` | MT5 | Keep adapter boundary |
| `engine/execution/guards/` | pure Python | **Port candidate**, high priority |
| `engine/factors/` | numpy/pandas/rdagent | Keep Python research |
| `engine/portfolio/` | pypfopt/scipy | Keep Python research |
| `engine/pricing/` | financepy | Keep Python research |
| `engine/strategies/` | torch/scipy/pandas | Keep Python signal generation; port contracts only |
| `engine/strategies/archive/` | numpy/pandas | Do not port archived variants |
| `engine/strategy/` | pandas | Evaluate per module |
| `exchange/` | vendor SDKs | Keep Python adapter boundary |
| `exchange/clients/` | httpx | Keep Python |
| `hedge_fund/signals/` | tradingagents | Keep Python; advisory |
| `quant_nanggroe/providers/` | ccxt | Keep Python |
| `quant_nanggroe/security/` | cryptography/alpaca | Keep Python security boundary |
| `quant_nanggroe/strategies/` | xgboost | Keep Python research |
| `scripts/` | mixed tooling | Keep tooling; port only a named algorithm if measured |

Rule: a blocked unit is ported only after its boundary is narrowed to a pure function/module with a parity fixture. Do not bind a framework.

### AUD-05 — P2 — Duplicate strategy surface

208 strategy files, many near-duplicates. Porting all would reproduce the sprawl. Port only canonical family modules selected by the registry and used by admitted evidence. No strategy is admitted today, so the initial port set is the risk/execution machinery, not the strategy zoo.

### AUD-06 — P2 — Uncommitted `AGENTS.md` §14 authority edit

`AGENTS.md` has an uncommitted §14 edit that changes "No subagents..." to "20+ subagents or concurrent implementation writers" and mangles the heading. It is pre-existing user work. Preserve it. It is also why this audit did not treat the old §13 "no subagents" rule as absolute; the founder's explicit audit override is recorded in `C:/qna_rust/DECISIONS.md` ADR-013. No commit includes this edit without founder approval.

### AUD-07 — P3 — Prior audits exist and were not duplicated

Prior audit material under `plan/reports/QNA_FULL_AUDIT_2026-12-07/`, `plan/reports/AUDIT_2026-12-07.md`, and `plan/reports/QNA_FILE_AUDIT_2026-12-07/` was indexed. This report supersedes their coverage claim where they sampled; it does not overwrite them.

## 7. Port order

R1.1 is done: `C:/qna_rust/qna-risk-core` builds, and `tests/test_drawdown_rust_parity.py` → **27 passed**.

Next, in order:

1. **R1.2** — `trading_permission`, `risk/constants`, `risk/manager`, `risk/kill_switch`, `risk/exit_manager`. The contract must preserve the refusal order, the symbol-scope fix, and the AUD-02 risk-reducing exemption. Port only after the founder accepts the halt semantic.
2. **R2** — execution gateway, guards, order state machine, reconciliation.
3. **R3** — portfolio/risk allocation (pure math only).
4. **R4** — data quality/provenance and backtest kernels.
5. **R5** — research/strategy surface, only canonical modules.

Every wave: Python reference → contract → Rust → replay/parity → benchmark → independent review → wire. No Python deletion while the Rust replacement is unproven. Capital authorization is separate and remains NO-GO.

## 8. Capital verdict

**NO-GO.** This is an evidence gate, not an engineering opinion.

Current `data/trading_permission.json`:

- `strategies: {}` — 0 admitted.
- `withdrawn`: `momentum` and `momentum_breakout_strategy`, both withdrawn 2026-11-24 for `G-101` (evidence file absent on `C:`, shared evidence blob, strategy not registered, fresh walk-forward produced 0 trades).
- Historical measured snapshot: 881 journal trades, 533 closed, 348 unresolved, PF 1.2014, max drawdown -183,103.73, win rate 0.4109.
- `ensemble_oos_pf: 0.999` on 131 OOS trades — below the 1.30 PF and 200-trade thresholds, and below break-even.

Enforced constants (`quant_nanggroe/engine/risk/trading_permission.py`): `MIN_OOS_PROFIT_FACTOR=1.30`, `MIN_OOS_TRADES=200`, `MAX_EVIDENCE_AGE_DAYS=90`, `MIN_DSR=0.0`, `MAX_PBO=0.5`.

To move to GO, the owner must supply, per strategy:

1. A versioned hypothesis with a falsifiable null and benchmark.
2. Net-of-cost walk-forward/OOS evidence with ≥200 trades and PF ≥1.30.
3. `wf_refit_per_fold`, warmup/purge/embargo fields, gross and net PF, DSR > 0, PBO ≤ 0.5.
4. A trade-list hash and evidence timestamp within 90 days.
5. Independent validation and human admission through the lifecycle ledger.
6. Broker deal reconciliation authoritative for PnL; journal-only numbers are not enough.
7. Every safety gate passing, including founder acceptance of the AUD-02 halt semantic (implemented, not yet accepted).

No amount of Rust completion satisfies these. Rust is an implementation change, not evidence of edge.

## 9. Remaining work

- Founder acceptance of the AUD-02 halt semantic (`LEVEL_3` still blocks closes).
- Optional full `execute_order` flatten test through a stubbed broker; the real `ExecutionManager._run_guards` composition test is present.
- Graph rebuild after the `trading_permission.py` edit (pending; generated artifacts must not be hand-edited).
- R1.2 port and independent parity review.
- Capital evidence, not code, is the remaining blocker for GO.

## 10. All-file revalidation — HEAD `3a9b5db9`

The worktree grew after the first pass: 2,801 tracked + 110 untracked became
2,976 manifest paths. The old counts are retained above as the record of that
pass; they are not the current coverage claim.

Fresh deterministic run:

```bash
QNA_LIVE_TRADING=0 .venv/Scripts/python.exe .tmp/audit/scan.py
```

Result: **2,976 paths — 2,949 text, 27 binary, 0 missing, 0 Python AST parse
errors; 217 JSON/TOML/YAML files parsed, 2 defects.** The machine manifest is
retained at
`plan/reports/QNA_FILE_AUDIT_2026-12-07/files_2026-12-07.jsonl`
(SHA-256 `e3ee03883ab7379c84fd57b638dac7f2838eba23d72cd287fa831111c606874d`).

Two structured-syntax defects were found; both retired configs were removed
from the active tree, not silently repaired:

- `deploy/platform/netlify.toml` had `[functions]` and `[[functions]]` on one
  key and pointed at a removed `web_interface/` tree. It is preserved verbatim
  under `docs/archive/deploy_legacy_agentic_ai_2026-12-07/`; the archived copy
  is intentionally not a live config and therefore still does not parse.
- `.github/workflows/cto-watch.yml` had a multi-line commit message at column 0
  inside a `run: |` block, making the workflow unparseable. That active workflow
  was repaired; `yaml.safe_load` now parses it.

`plan/reports/QNA_FILE_AUDIT_2026-12-07/npm_audit_prod.json` was UTF-16 LE and
was transcoded to UTF-8; it records npm's `EALLOWSCRIPTS` refusal, so it is not
a vulnerability result. Ruff `I001` findings in four touched files were fixed;
`ruff check --select I001` passes for `quant_nanggroe`, `scripts`, and `tests`.

The eight orphan deployment files under `deploy/platform/` and
`deploy/nginx/` described a different product and referenced absent paths
(`web_interface/`, `start_system.py`, `requirements.txt`, `firebase/functions`).
They were moved, not deleted, to
`docs/archive/deploy_legacy_agentic_ai_2026-12-07/` with a manifest. Active
`deploy/docker/` remains referenced by `ci.yml` and was not moved.

The duplicate audit copy at `docs/full_audit_remediation_2026-12-07/` was
stale on the P1 closure rows. It was backed up to
`C:\qna_checkpoints\docs_full_audit_2026-12-07\`, its 12 duplicate files were
removed, and its `README.md` now points at the canonical
`plan/reports/QNA_FULL_AUDIT_2026-12-07/`.

Mechanical coverage is closed. Semantic review remains concentrated on the
money path; open items are in
`plan/reports/QNA_FULL_AUDIT_2026-12-07/11_REMAINING_WORK.md`. Capital remains
**NO-GO**.
