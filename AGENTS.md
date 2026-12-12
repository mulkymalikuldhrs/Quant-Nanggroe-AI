# Repository Guidelines

QNA is a quantitative research and algorithmic-systems repository in reconstruction. It is **not** a live-trading authorization: capital remains NO-GO until the admission gates in `CANONICAL.md` pass and the founder explicitly authorizes an account and amount.

> **High perceived risk.** QNA is software that can place real orders, read broker credentials, and alter risk state. Treat every request as financially consequential even when it looks like a refactor, a dashboard tweak, an analysis, or a demo. Do not describe the system as ready, profitable, safe, autonomous, or live-authorized unless reproducible evidence proves it. Do not infer permission from a green test, a passing gate, a plan status, or the absence of an error. When evidence is missing, stale, ambiguous, or unverified, the answer is **DENY**, not "probably fine."

## Session context (latest — 2026-12-12)

- See [AGENTS_SESSION_2026-12-12.md](AGENTS_SESSION_2026-12-12.md) for the current QNA session/audit snapshot: verified commands, counts, inventory/COVERAGE state, data-integrity findings, disk/compile gates, PR #57/omp-agent status, and next actions. It is a dated log, not a replacement for this file, `CANONICAL.md`, or generated `TRUTH.md`.
- Standing state: capital **NO-GO**; no live trading; no commit/push; no source/risk/kill-switch/credential/broker changes without authorization.

## Project Overview

- **Python** (`quant_nanggroe/`, `qna.py`) is the research, service, risk, execution, and integration runtime. `qna.py` is the single CLI entry point and dispatches explicit launch modes; unknown modes are refused.
- **Rust** (`C:/qna_rust`, a separate project since 2026-12-11; bound by `QNA_RUST_ROOT` or the sibling checkout) is a real 23-crate workspace (`app` + 22 `qna-*` members, with `qna-control-parity` and `qna-risk-policy` uncommitted in the working tree), not a future plan. Three PyO3 kernels (`atr_sl`, `vix_gate`, `trading_profile`) are imported by Python with silent `ImportError` fallback; the drawdown C-ABI is opt-in via `QNA_RISK_BACKEND=rust` and fails closed; `qna-quick-veto` is deliberately not enabled because its baked Tier-1 constants would ignore tightened `QNA_RISK_*` values. The axum front door serves two Rust-native routes (`GET /api/rust-health`, always capital NO-GO, and the paper-only `POST /api/paper/trade`) and proxies every other recorded path to Python (6/6 recorded replay cases pass). `qna-runtime` composes signal → risk engine → order gateway → `BrokerAdapter` with an independent kill-switch source, but it is an in-process library with a simulated broker and is **not** wired to the Python order path.
- **Check free disk before any Rust compile.** ADR-009 gates compilation at 6.0 GB free; on 2026-12-11 the host measured ~5.5 GB, so compilation was inadmissible. Builds consume the margin, so re-measure before and after every build. The README's `cd rust` instruction is stale: the workspace is the sibling `C:\qna_rust`.
- **Next.js/TypeScript** (`dashboard/`) is the operator surface: Next `^16.3.5`, React `19.2.4`; `/api/*` is rewritten by `dashboard/src/proxy.ts` to `QNA_API_URL`. There is no `typecheck` script; use `npx tsc --noEmit`. The Electron wrapper (`electron-app/`) is present but non-functional and is not a shipping surface.
- **MT5/MT5X** is an adapter boundary, never an independent decision owner. `external/mt5x` is a vendored separate repository/workspace (8 crates, `bin/mt5x.exe`), not QNA source.
- **FastAPI** (`quant_nanggroe/api/app.py`) is the only real API; route-module and path counts live in `TRUTH.md` and `app.openapi()`, never in prose. It also exposes one undocumented WebSocket. `C:/qna_rust/qna-api` is a DTO contract crate only; it has no server and no authority.
- `TRUTH.md` is the only generated measurement document. Do not hand-edit it. Policy is `CANONICAL.md`; operating rules are this file.

## Architecture & Data Flow

```
market/data adapters
  -> data quality + provenance
  -> research / hypothesis registry
  -> strategy signal (signal-only, no orders)
  -> backtest / walk-forward / OOS / independent validation
  -> human admission + lifecycle ledger (GateEvidence)
  -> portfolio / risk allocation
  -> execution gateway + pre-send gates + account policy
  -> broker adapter (MT5X) -> reconciliation -> journal -> monitoring
```

Sanctioned order path (Python):

```
API / LiveEngine / agent
  -> ExecutionManager.execute_order
  -> MT5ExecutionBroker.submit_order
  -> connectors/mt5_broker.place_order   (or connectors/mt5x_broker.place_order)
  -> order_gateway.send_order_request
       kill switch -> admission ledger -> trading permission -> RiskManager.check_trade
  -> broker adapter -> mt5.order_send
```

`exchange/mt5_broker.py` is a separate adapter that also calls `send_order_request`; it is a candidate bypass surface, not a second sanctioned path.

Invariants:

- Strategies emit `StrategySignal` only. They never place orders, set risk limits, or promote themselves.
- Risk and permission authority sit outside the strategy and outside the agent process.
- Every order path passes the sanctioned execution gateway; a raw broker call is a suspected bypass until its caller and runtime reachability are traced.
- Missing, stale, ambiguous, or unverified evidence means **DENY**.
- Paper, demo, shadow, and live modes are explicit and must not fall back into one another.
- Broker reconciliation is authoritative for realized PnL. Journal-derived performance is not admission evidence while `journal.broker_reconciled` only proves each closed row was measured (`pnl` non-null and non-zero) and lacks broker-deal provenance; it does not establish a reconciled book.

### Known execution gaps (verified 2026-12-11)

These are open defects, not permissions to work around them. Verification evidence
and residuals live in `plan/reports/EXECUTION_SAFETY_2026-12-11.md`; historical
severity records remain in `plan/reports/AUDIT_FINDINGS_2026-12-10.md`.

- **`reduce_only` bypass — CLOSED 2026-12-11.** `order_gateway.py:638-651` replaces the caller's flag with `_prove_risk_reducing` before the kill-switch, permission, admission, and size gates, so a claim alone no longer skips them. `execute_order` also publishes the proven verdict back to `order.metadata["reduce_only"]` (`manager.py:703-708`) before the guard pipeline and again before risk/kill-switch (`manager.py:976-999`), so `MaxPositionGuard` no longer understates exposure on an unproven `True`. The copytrade broadcast forces the proven `False`. Regression: `tests/test_reduce_only_provenance.py`.
- **`exchange/mt5_broker.py` identity continuity — CLOSED 2026-12-12.** `place_order` re-reads live login/server and calls `evaluate_account` per send (`:734-745`), and `cancel_order` (`:813`), `modify_position` (`:960`) and `close_position` (`:1000`) now call `_assert_account_policy_at_send()` before their `send_order_request`; `_resolve_policy_identity` has no config fallback and unknown identity is refused. The adapter still has no bound login/server, so this is a per-send live re-read, not a stored binding. `connectors/mt5_broker.py` and `connectors/mt5x_broker.py` also re-check and refuse on change. Residual: none known; `tests/test_mt5_exchange_identity_gate.py` now includes a negative control proving a policy refusal blocks cancel, modify, and close (`10 passed`).
- The former `pre_send_gates` module (`quant_nanggroe/engine/execution/`) is **absent from this worktree**; it was dead code with no importer and no order path. Do not cite it as a live control.
- **`journal.broker_reconciled` — PARTIAL.** It is a live `@property` (`evolution_journal.py:233-268`), not a never-assigned field. Since 2026-12-11 it requires at least one closed row and rejects any closed row that is `pnl IS NULL`, `pnl = 0.0`, or `outcome = 'unresolved'`, matching `trade_journal_source._QUALIFYING_SQL`. It still proves only that each exit was measured: the journal has no broker deal id, so it cannot match a deal against a statement, and 6 of 10 closed rows have an empty `close_reason`. Journal-derived performance remains non-authoritative for admission.
- **Adapters outside the sanctioned chain — OPEN.** `exchange/alpaca_broker.py` (permission-only, no kill switch or size gate) and `engine/execution/brokers/vibe_broker.py` (behind `QNA_ALLOW_PAPER=1`). Raw `mt5.order_send` inventory in tracked Python is **zero** (`scripts/order_send_gate.py` `ALLOWED={}`); the wire-level cluster lives in the gitignored `external/mt5x` vendored repo behind MT5X's own gates.
- Rust `qna-execution` / `qna-order-gateway` still have no broker, no persistence, no reconciliation, and no PyO3 bridge into the Python path.

## Key Directories

| Path | Role |
| --- | --- |
| `quant_nanggroe/engine/strategies/` | Strategy base class, registry, lifecycle ledger, family modules |
| `quant_nanggroe/engine/execution/` | Order gateway, execution manager, account policy, guards, adapters |
| `quant_nanggroe/engine/risk/` | Risk policy, constitutional ceilings, kill-switch enforcement, admission gate |
| `quant_nanggroe/api/routes/` | FastAPI route modules; some are mounted with zero in-repo callers (`options`, `rl`, `autonomous`, `signal_generator`) |
| `quant_nanggroe/connectors/` | Broker and external-service adapters; terminal gates live here |
| `quant_nanggroe/llm/` | Provider settings only (`provider_settings.py`, `jeumpa.py`); not the LLM gateway |
| `quant_nanggroe/engine/backtest/` | Backtest, walk-forward, CPCV, cost and PSR/DSR primitives |
| `C:/qna_rust/` (sibling) | 23-crate workspace (`app` + 22 `qna-*`), replay cases, migration evidence; see its `README.md`, `C:/qna_rust/MAP.md`, and `C:/qna_rust/HANDOFF.md` |
| `external/mt5x/` | Vendored MT5X execution gateway repository; separate ownership and version contract |
| `tests/` | Pytest suite; safety and negative-control tests live here |
| `config/` | Runtime configuration and environment templates |
| `data/`, `paper_state/`, `logs/` | Runtime state, evidence, and generated artifacts (not source) |
| `dashboard/` | Next.js operator UI |
| `plan/` | Single plan of record (`UNIFIED_MASTER_PLAN.md`) and executable `qna_plan.json` |
| `docs/` | Active registers, runbooks, ADRs, generated diagrams, archive |
| `scripts/` | Gates, audits, generators, operational helpers |

Legacy top-level trees (`strategies/`, `backtest/`, `risk/`, `database/`, `providers/`) coexist with the canonical packages above. They are not the authority; trace imports before editing or deleting them.

## Development Commands

Windows PowerShell, from the repository root:

```powershell
.venv\Scripts\python.exe qna.py
$env:QNA_LIVE_TRADING = "0"
.venv\Scripts\python.exe -m pytest tests\<target> -q -p no:cacheprovider
.venv\Scripts\python.exe plan\plan_lint.py
.venv\Scripts\python.exe scripts\quality_gate.py
.venv\Scripts\python.exe scripts\phantom_gate.py
.venv\Scripts\python.exe scripts\check_imports.py
.venv\Scripts\python.exe scripts\order_send_gate.py
.venv\Scripts\python.exe scripts\verify_truth.py --check
```

### Remotes

`origin` is GitLab, `github` is GitHub, and `codeberg` is Codeberg. Pull requests live on GitHub; run `git remote -v` and push a PR branch to the remote that hosts its PR—never assume `origin`.

Python environment facts:

- Local venv is CPython 3.11.15; `pyproject.toml` requires `>=3.11`, CI's matrix uses 3.11, ruff targets py311, and Docker/mypy target 3.12. State the interpreter when a version matters.
- `uv.lock` is the lock of record. Docker uses `uv sync`; CI currently uses `pip install -e ".[dev,ml,data]"` and ignores `uv.lock`. Do not describe those as the same environment.
- `pytest-timeout` is declared in `[dependency-groups].dev` but not in `[project.optional-dependencies].dev`; CI's `timeout = 300` may be inert. Verify before relying on test timeouts.

### Code Graph Regeneration (transparency layer for AI agents)

```powershell
# Full regeneration sequence (run in order)
.venv\Scripts\python.exe scripts\graph_build.py          # AST-based import graph -> docs/auto/graphs/*.mmd
graphify update . --force --no-cluster                    # Semantic graph -> graphify-out/graph.json
.venv\Scripts\python.exe scripts\graph_filter.py          # Prune archive paths, sync GRAPH_REPORT.md
.venv\Scripts\python.exe scripts\graph_gate.py            # Validate six graph invariants
.venv\Scripts\python.exe scripts\check_graph_report.py    # Verify report == artifact
```

- The generated artifacts carry their own generation commit and measured counts. Do **not** copy counts from them into prose; they drift and have been stale for days.
- `scripts/graph_filter.py` has no argument parser. `graph_filter.py --check` is not a validation mode; the flag is ignored and the script still mutates `graph.json`. Fix the plan acceptance command rather than relying on that spelling.
- Run the chain after writes under `quant_nanggroe/engine/**`. Writes under `docs/auto/` or root `AGENTS.md` do not trigger the Python graph chain.

### Rust commands

The Rust toolchain is off PATH on this host. Rust is a separate project at
`C:/qna_rust` (or `$QNA_RUST_ROOT`):

```powershell
$env:PATH = "C:\Users\Hi\.cargo\bin;$env:PATH"
cd C:\qna_rust
cargo fmt --all -- --check
cargo clippy --workspace --all-targets -- -D warnings
cargo test --workspace
```

`qna_rust/Cargo.toml` declares package `app` as package name `qna`, so `cargo fmt -p qna` is correct and `-p app` is not. Do not run a workspace build while free space is below 6.0 GB; take the test count from the run rather than quoting one. The Python repository's `ci.yml` does not run cargo; the Rust project owns that pipeline.

Replay and drift:

```powershell
$RA = "C:\Users\Hi\.cargo\bin\rust-anything.exe"
& $RA app replay .
& $RA app drift .
```

`qna_rust/app/src/units/mod.rs` is generated (`Router::new().fallback(original::proxy)`). Run `rust-anything app wire --help` before changing it, and preserve the 6/6 replay contract.

### Dashboard

```powershell
cd dashboard
npm ci
npm run dev
npx tsc --noEmit
npm test
```

`npm install` is not the reproducible path; `npm ci` uses `package-lock.json`. Do not add a second frontend convention.

### Disk preflight

Compilation is gated on free space:

- `< 6.0 GB` — no compile.
- `6.0–7.0 GB` — single crate only.
- `> 7.0 GB` — multi-crate builds allowed.

Check before and after every compile. `cargo clean` deletes the build cache; do not run it without authorization or a reviewed manifest.

## Code Conventions & Common Patterns

- Python `>=3.11`; use type hints on public functions and `from __future__ import annotations` where the module already does.
- Derive repository paths from `Path(__file__).resolve()` or an equivalent package root. Never hardcode a drive letter or depend on `os.getcwd()`.
- New strategies subclass `Strategy` in `quant_nanggroe/engine/strategies/base.py`, declare `required_indicators`, and return `StrategySignal`. Extend a family module instead of adding one-file-per-indicator sprawl.
- Strategy admission uses the lifecycle ledger and `GateEvidence`; `CANDIDATE` is the entry stage. Do not add a bypass; measure the current registry from `TRUTH.md`, never from a quoted count.
- Fail closed: unreadable safety state, malformed config, or unknown broker mode is a refusal, not a default.
- Do not weaken a guard to make a test pass. Add a negative control that proves rejection.
- No secrets in source, logs, tests, or commits. The root `.env` is populated with provider and broker credentials and is gitignored; never read it into output, a test fixture, or a commit. Provider keys come from environment variables or the managed settings file; a blank API-key field must not erase a stored key.
- One writer per file. Preserve pre-existing user modifications, untracked files, datasets, and generated artifacts.
- Generated files (`TRUTH.md`, `docs/auto/graphs/*`, `graphify-out/*`, `docs/FILE-INDEX.md`) are regenerated, not hand-edited.
- Rust: never invent a payload field. `qna-api` types come from captured bodies in `qna_rust/app-cases/http/*.body`; `ReadinessComponent.gate` stays `Option<bool>` and `HealthPayload.startup_complete` stays `String` because the captured body is `"True"`.
- Use `edit`/`write` for file edits. Do not use `sed -i` or Python string replacement on source or policy files.

## Important Files

| File | Why it matters |
| --- | --- |
| `AGENTS.md` | This file: engineering and agent operating rules |
| `CANONICAL.md` | Constitutional safety, risk, permission, and capital policy |
| `TRUTH.md` | Generated repository measurements; never hand-edited |
| `STATE.md` | Generated worktree and gate snapshot (git state, `verify_truth`, `plan_lint`); regenerate, never hand-edit |
| `STATUS_INDEX.md`, `docs/GAPS.md`, `docs/SHIP_REVIEW.md` | Defect and evidence registers; they contradict each other, so verify against code |
| `plan/UNIFIED_MASTER_PLAN.md` | Single narrative plan of record; §54 holds the capital gates G1–G7, §55 the current finalization program |
| `plan/qna_plan.json` | Executable task ledger; validate with `plan/plan_lint.py` |
| `plan/reports/FINALIZATION_GATE_STATUS_2026-12-09.md` | Gate report; contains stale and re-quoted evidence rows, so read its citations critically |
| `plan/reports/AUDIT_FINDINGS_2026-12-10.md` | Open P0/P1 execution and evidence findings with remediation and acceptance; evidence, not a plan |
| `quant_nanggroe/qna_config.py` | Portable project-root and OS detection |
| `quant_nanggroe/engine/strategies/base.py` | Strategy contract and signal model |
| `quant_nanggroe/engine/strategies/registry.py` | Registry and lifecycle admission rules |
| `quant_nanggroe/engine/execution/order_gateway.py` | Sanctioned order path |
| `quant_nanggroe/engine/risk/` | Risk, constitutional ceilings, kill-switch, admission authority |
| `quant_nanggroe/api/app.py` | FastAPI composition root and the only real API |
| `C:/qna_rust/Cargo.toml` | 23-crate workspace definition (`app` + 22 `qna-*`) in the separate Rust project |
| `C:/qna_rust/MAP.md`, `C:/qna_rust/HANDOFF.md` | Rust migration map, wiring status, and known gaps |
| `docs/FINAL_ARCHITECTURE.md` | Current architecture and Rust/API truth claims |
| `qna.py` | CLI entry point and launch-mode dispatch |
| `pyproject.toml` | Python version, dependencies, `qna` console script, tool config |

## Runtime/Tooling Preferences

- Use the repository virtual environment: `.venv/Scripts/python.exe` on Windows, the venv's `bin/python` on POSIX.
- Prefix tests and runtime commands with `QNA_LIVE_TRADING=0` (bash) or `$env:QNA_LIVE_TRADING = "0"` (PowerShell). Remove `QNA_LIVE_TRADING`, `QNA_MT5_LIVE`, and broker/MCP environment variables when a test must prove the non-live path.
- Do not run the full test suite concurrently with another pytest process.
- Prefer the narrowest test that exercises the change, then the required gates.
- Node/Next.js work stays under `dashboard/`; do not add a second frontend convention.
- The Rust toolchain lives at `C:\Users\Hi\.cargo\bin` and is not on PATH. `graphify.exe` is on PATH.
- Optional review workers (Hermes, Orca, specialist scouts) are advisors. Their output is not evidence unless the coordinator reproduces the command and captures exit code, timestamp, and artifact path; agent self-reports alone are not proof.
- `rg` is not on PATH in this shell; use `Select-String`, and exclude `tests/.tmp_windows_ops/*` (permission-denied).
- `ci.yml` triggers on pushes to `master` and `reconstruct_rust`, and on pull requests; a green badge still measures only that commit's gate scope. The container smoke test expects `/health` to return 503 while capital is NO-GO; that job is structurally red, not a code regression to "fix" by loosening `/health`.

## Testing & QA

- Pre-commit runs `quality_gate.py`; pre-push runs `phantom_gate.py`. Both pin `.venv/Scripts/python.exe` and clear `PYTHONPATH`; never substitute bare `python` or inherit a foreign `PYTHONPATH`.
- Every behavior change needs a test that would fail on the old behavior.
- Safety rules need a negative control: prove the guard rejects an intentionally invalid case.
- Tests must be deterministic, isolated, and safe in a full-suite run. Use temporary directories and clean them up.
- Never fabricate fills, signals, P&L, journal outcomes, market data, OOS samples, or test results. Unknown is not zero.
- A green lint, import check, or rendered dashboard is not an end-to-end readiness claim.
- Definition of done: acceptance command ran with captured exit code, negative control passed where relevant, evidence exists at a stable path, the task ledger is updated, and docs match behavior.
- Known verification traps:
  - `pypfopt` is undeclared, so `optimizer.py` raises on import and some optimizer tests pass vacuously.
  - The former `pre_send_gates` module is absent; a unit test that imports it proves only a deleted module.
  - `scripts/forensic_layer0.py` is a manual pre-merge import sweep (~4 minutes) that opens a live MT5 session; it is not a hook. Run it only when explicitly authorized.
  - On-disk OOS evidence is schema `qna.oos_evidence.v2` and carries `permission_entry`, a `trade_list`, and a `deflated_sharpe_ratio`, but no PBO result; the three files all read `admission_decision: GATE_FAILED`. `promote_strategy.py` refuses anything without the full v2 payload with `EVIDENCE_SCHEMA_V2_REQUIRED`.
  - The current OOS numbers come from a gitignored cached CSV whose sidecar exists and whose sha256 matches, but records `venue_provenance: UNVERIFIED` and `admission_eligible: false`; they are measurements, not independent reproduction.
  - Stored OOS evidence carries no `pbo` value; a producer exists at `scripts/build_oos_evidence_v2.py:pbo_across_strategies` (3-column family CSCV), but the stored payloads predate it and the three parameterless strategies give no parameter grid. DSR at three trials collapses to plain PSR. Neither gate is satisfied.

## Safety, Authority, and Operational Constraints

The mandatory rules below are retained verbatim from the project's operating law. They are not superseded by this summary.

- Capital remains **NO-GO** until the owner explicitly changes the decision after independent evidence review and every policy gate passes.
- No agent may promote a strategy, edit the permission ledger, change constitutional risk limits, bypass account policy, or clear a Level 3 kill switch.
- Never use live broker credentials or funded accounts for tests.
- Never send an order except through the sanctioned execution gateway.
- Keep paper, demo, shadow, and live modes explicitly separated.
- Do not perform a blind Python-to-Rust rewrite. Port only after contracts, deterministic replay fixtures, benchmarks, parity tests, security review, and rollback criteria exist.
- `TRUTH.md` > `CANONICAL.md` > `AGENTS.md` > Tier-4 registers > other documents. A plan is not evidence.
- Do not commit or push without explicit founder authorization. Use the selective commit path, never `git add`/`git commit` over a shared worktree.
- Never edit `data/trading_permission.json`, Tier-1 risk constants, kill-switch state, broker credentials, or `.env` without explicit founder authorization.

---

# QNA Repository Operating Rules (authoritative)

QNA means **Quant Nanggroe Algorithmics**. The long-term direction is a quantitative research and algorithmic systems platform that may support proprietary quantitative operations. This is a target architecture and business direction, not a claim that the current repository is production-ready, profitable, autonomous, or authorized to manage outside capital.

## 1. Authority and truth

Read in this order:

1. `TRUTH.md` — generated repository measurements; never hand-edit.
2. `CANONICAL.md` — policy and safety constraints.
3. `AGENTS.md` — engineering and agent operating rules.
4. `STATUS_INDEX.md`, `docs/GAPS.md`, `docs/SHIP_REVIEW.md` — defect and evidence registers.
5. `plan/UNIFIED_MASTER_PLAN.md` — execution roadmap; a plan is not evidence.
6. Other Markdown files — claims unless independently verified.
7. `docs/archive/` — historical plans and superseded notes; never active execution authority.

A green document gate does not prove runtime correctness, trading edge, security, or operational readiness. Verify claims against current code, reproducible commands, logs, and artifacts. Record the exact branch, commit, working-tree state, command, exit code, timestamp, and artifact path.

## 2. Current project boundary

- Python is the existing primary research, service, and integration runtime.
- Next.js/TypeScript is the existing dashboard surface.
- MT5 and other broker integrations are adapters; no adapter may bypass the central execution and risk authority.
- Rust is a selective reconstruction with real, partial adoption, not an assumed replacement for every Python module. Current verified state: 23 workspace members (`app` + 22 `qna-*` crates); 3 PyO3 kernels imported with silent fallback; a drawdown C-ABI behind `QNA_RISK_BACKEND=rust`; an axum front door that serves two Rust-native routes (`GET /api/rust-health`, capital NO-GO, and the paper-only `POST /api/paper/trade`) and proxies every other recorded path to Python; and `qna-runtime`, an in-process signal→risk→gateway→simulated-broker composition that is not wired to the Python order path. Compilation requires at least 6.0 GB free.
- Research/LLM agents may propose and evaluate work. They do not gain authority to approve strategies, widen risk, lift trading permissions, clear a systemic halt, or authorize capital.
- Do not describe a component as autonomous, self-learning, production-grade, or live-ready unless its end-to-end behavior has been demonstrated and the claim is backed by evidence.

## 3. Non-negotiable safety policy

- Capital remains **NO-GO** unless the owner explicitly changes the decision after independent evidence review and all policy gates pass.
- Missing, stale, malformed, ambiguous, or unverified evidence means DENY.
- No agent or automated loop may promote a strategy, edit the permission ledger, change constitutional risk limits, bypass account policy, or clear Level 3 kill switch.
- Never use live broker credentials or funded accounts for tests. Tests must isolate environment variables, account identity, broker endpoints, journal, and kill-switch state.
- Never send an order except through the sanctioned execution gateway. Treat every discovered raw broker/order call as a candidate bypass until its caller and runtime reachability are traced.
- A kill-switch drill must use a controlled test environment and must prove both activation and refusal/containment behavior.
- Never fabricate fills, signals, P&L, journal outcomes, market data, OOS samples, or test results. Unknown is not zero.
- Keep paper, demo, shadow, and live modes explicitly separated. No implicit fallback from one mode to another.
- Never weaken or remove a guard to make a test pass. Add a negative control proving the guard rejects an intentionally invalid case.

## 4. Required QNA target lifecycle

The intended research-to-operation lifecycle is:

`Data intake → Data quality/provenance → Research → Hypothesis registry → Experiment → Backtest → Walk-forward/OOS → Independent validation → Strategy review → Human admission → Portfolio/risk allocation → Execution → Broker reconciliation → Journal → Monitoring → Evaluation`.

Each transition must have:

- A versioned input/output contract.
- A named owner and permitted authority.
- Reproducible evidence and lineage.
- Explicit pass, fail, blocked, and not-applicable states.
- An auditable reason code.
- A rollback, containment, or recovery path where applicable.

Research agents may generate hypotheses and experiments. Risk authority remains independent from strategy generation. Strategy admission and capital authorization remain human-governed.

## 5. Architecture and migration rules

- Do not perform a blind Python-to-Rust rewrite.
- First map modules, callers, runtime paths, state ownership, data contracts, and behavior.
- Keep Python where it is the practical fit, including research workflows, LLM/agent orchestration, and integrations without a justified Rust advantage.
- Consider Rust for measured compute bottlenecks, deterministic numerical kernels, and safety-critical components only after behavior contracts and benchmarks exist.
- Keep the TypeScript dashboard unless a separate measured case justifies change.
- Isolate MT5 behind a narrow adapter boundary; do not assume proprietary Windows integration can be ported directly.
- For every port: capture Python baseline → specify contract → implement Rust → run parity/replay tests → benchmark → security/review → controlled rollout. Keep the Python implementation available until parity and rollback criteria pass.
- No module is deleted, archived, or rewritten solely because an import scan says it is unused. Trace dynamic imports, registries, plugin loading, reflection, configuration references, and runtime entry points first.
- Rust execution crates are not authority. `qna-execution` and `qna-order-gateway` are libraries with no broker, persistence, or reconciliation until a documented bridge and kill switch exist.

## 6. Data and quantitative research integrity

- Every dataset needs source, instrument, venue, timezone, timestamp convention, adjustment policy, schema/version, ingestion time, and integrity checks.
- Prevent look-ahead, survivorship, selection, leakage, duplicate trades, and train/test contamination.
- Separate in-sample, validation, out-of-sample, walk-forward, paper, demo, and live results.
- Record gross and net metrics, commissions, spread, slippage, funding/swap, market impact assumptions, rejected orders, and execution constraints.
- Report sample size, coverage, missingness, regime coverage, confidence/uncertainty, and known limitations beside performance.
- PF and trade-count thresholds in `CANONICAL.md` are necessary gates, not proof of durable alpha. Also evaluate DSR/PBO, walk-forward stability, costs, capacity, concentration, tail risk, and independent reproducibility.
- Never combine unverified or unattributed journal rows into strategy performance. Preserve unresolved outcomes as unresolved.
- Current OOS evidence is not independently reproducible: the gitignored cache has `venue_provenance: UNVERIFIED` and `admission_eligible: false`, `fetch_real_ohlcv.py` injects random volume, stored payloads carry no `trade_list`, DSR, or PBO, and 0/3 strategies are admissible. Treat the numbers as plumbing measurements, not success; the current screen and caveats are in `plan/UNIFIED_MASTER_PLAN.md` §55.4.

## 7. Engineering workflow for agents

1. Read this file, `CANONICAL.md`, the relevant master-plan section, and the assigned task in `plan/qna_plan.json`.
2. Confirm branch, HEAD, `git status --short --branch`, and assigned write scope before editing.
3. Treat all pre-existing modifications and untracked files as user/agent work. Do not reset, clean, overwrite, or reformat them.
4. Inspect only the task-relevant code and its callers; expand scope when tracing proves it necessary.
5. Write a short implementation plan and identify risks before a multi-file change.
6. Change only assigned paths. Out-of-scope findings become a handoff or a plan task.
7. Add behavior tests and negative controls for new safety rules.
8. Run the narrowest relevant tests first, then required gates. Do not claim a command passed unless it was executed and its exit code/output was captured.
9. Update the relevant docs and task ledger in the same change. Do not hand-edit generated artifacts.
10. Report files changed, tests run, results, remaining risks, and exact commit/evidence references. Do not claim a commit or push unless it happened.

## 8. OMP / planning-agent operating boundary

During the planning stage, OMP may audit, reconcile, decompose, and propose. It must not start a broad implementation, cleanup, Rust port, permission change, or destructive operation until the roadmap, task DAG, owners, write scopes, and acceptance criteria are reconciled.

The narrative plan is `plan/UNIFIED_MASTER_PLAN.md`; the executable task ledger is `plan/qna_plan.json`; validate the latter with `python plan/plan_lint.py`. When the two disagree, stop and reconcile them before taking work. Never create a competing master plan.

### 8.1 Single plan of record

- Exactly one active plan document may exist: `plan/UNIFIED_MASTER_PLAN.md`. Every other master plan, roadmap, or execution plan is historical and must live under `docs/archive/` with a supersession banner.
- Consolidated 2026-11-26: former live plans and their banners live under `docs/archive/archive/consolidated-2026-11-26/`; earlier plans are under `docs/archive/archive/`. Plans cited from the lost `D:` volume are unavailable; their archived copies here are the only surviving text.
- Audit and decision reports under `plan/reports/` are evidence, not plans. A report may recommend work; it may not define a second roadmap.
- New work must be added to `plan/UNIFIED_MASTER_PLAN.md` and, when executable, to `plan/qna_plan.json` with id, dependencies, write scope, acceptance command, negative control, and evidence path. Do not create `*_PLAN.md` or `*_ROADMAP.md` alternatives.
- A plan claim is not execution. `qna_plan.json` status plus reproducible acceptance evidence is the only executable truth.
- `scripts/graph_filter.py` has no CLI flags. A plan acceptance command spelled `graph_filter.py --check` is invalid; it ignores the flag and mutates `graph.json`.

### 8.2 Personal-use deployment decision

The owner has declared QNA a personal-use system, not a fund managing third-party capital. Legal-entity, licensing, investor-relations, and external-capital gates are therefore **not applicable** to this deployment and must not block research or engineering. This does not waive capital-safety or quantitative-evidence gates: live personal capital remains NO-GO until the admission gates in `CANONICAL.md` pass and the owner explicitly authorizes the account and amount.

## 9. Repository preservation and filesystem safety

- The current local worktree may contain uncommitted work. Preserve it.
- Do not run `git reset --hard`, `git clean`, broad delete commands, mass moves, or destructive tidy-up without an explicit reviewed manifest and backup.
- Do not format or rewrite entire directories as a side effect of a focused task.
- Do not use the failed external D:/E: volumes as working or backup targets. Do not run repair/write operations against a suspect disk before recovery planning.
- Back up each hand-edited authoritative document before changing it.
- Never delete data, journals, evidence, logs, research results, or generated artifacts merely because they look temporary. Classify ownership, reproducibility, and retention first.
- Treat free disk as a safety input: compilation requires at least 6.0 GB free; the host measured ~5.5 GB on 2026-12-11, so compilation was inadmissible.

## 10. Required audit deliverables

A complete QNA audit must cover:

- Repository and dependency inventory, including license and supply-chain review.
- Runtime entry points, process topology, scheduler ownership, and service lifecycle.
- End-to-end signal-to-broker path and every alternate order path.
- Permission, account identity, risk, kill-switch, and emergency containment.
- Market data provenance, normalization, storage, replay, and journal reconciliation.
- Strategy registry, research lifecycle, backtest, walk-forward, OOS, and independent validation.
- Portfolio construction, exposure, leverage, liquidity, concentration, and tail-risk controls.
- Agent permissions, orchestration, tool boundaries, secrets, and prompt/data trust boundaries.
- API/UI truthfulness, observability, alerting, audit trail, deployment, backup, and disaster recovery.
- Test reproducibility, CI, performance baselines, and Python/Rust parity requirements.
- Documentation conflicts, capability status, technical debt, and business/product scope.
- Graph inspection before and after writes under `quant_nanggroe/engine/**`; other writes do not require the Python graph chain.

Each finding must state severity, evidence, affected paths, impact, remediation, owner, dependencies, and acceptance criteria.

## 11. Definition of done

A task is done only when its acceptance command ran successfully, its negative control demonstrates rejection where relevant, evidence exists at a stable path, the task ledger is updated, documentation matches behavior, and the change is reviewable. A green lint, file count, successful import, passing unit test, or rendered dashboard alone is never an end-to-end readiness claim.

## 12. Standard commands

Use the repository's pinned environment and documented scripts. Confirm commands against the current checkout before execution.

```powershell
git status --short --branch
git rev-parse HEAD
(Get-PSDrive C).Free / 1GB
.venv\Scripts\python.exe plan\plan_lint.py
.venv\Scripts\python.exe scripts\quality_gate.py
.venv\Scripts\python.exe scripts\phantom_gate.py
.venv\Scripts\python.exe scripts\check_imports.py
.venv\Scripts\python.exe scripts\order_send_gate.py
.venv\Scripts\python.exe scripts\verify_truth.py --check
```

```powershell
# Graph chain, after writes under quant_nanggroe/engine/**
.venv\Scripts\python.exe scripts\graph_build.py
graphify update . --force --no-cluster
.venv\Scripts\python.exe scripts\graph_filter.py
.venv\Scripts\python.exe scripts\graph_gate.py
.venv\Scripts\python.exe scripts\check_graph_report.py
```

```powershell
# Rust, only when (Get-PSDrive C).Free / 1GB shows at least 6.0 GB free
$env:PATH = "C:\Users\Hi\.cargo\bin;$env:PATH"
cd C:\qna_rust
cargo fmt --all -- --check
cargo clippy --workspace --all-targets -- -D warnings
cargo test --workspace
```

Do not run the full test suite concurrently with another pytest process. Use isolated temporary directories and ensure live-trading environment variables are absent.

## 13. Autonomous agent execution

- OMP is the coordinator, integrator, and final writer. Subagent execution and audit are governed by §17, which supersedes the historical no-subagent rule in this section. The 2026-11-26 four-subagent read-only audit is no longer the only permitted exception.
- The bounded autonomy and completion definition are in `QNA_AUTONOMOUS_EXECUTION_CHARTER.md`.
- Agents should continue through the approved Q0–Q9 task DAG without asking routine questions. Make reversible decisions within approved scope, record assumptions, and continue independent safe tasks when one task is blocked.
- "100% complete" means every approved roadmap task meets objective acceptance criteria with task-specific evidence. It does not mean infinite feature expansion, guaranteed profit, live-trading permission, or authority over capital/legal decisions.
- One writer per file. Never concurrently edit the same source, task ledger, or authoritative document. OMP coordinates and is the only writer unless a §17 assignment explicitly names another writer.
- Escalate only reserved founder decisions, destructive-risk situations, live-account exposure, missing authorization, irreproducible evidence, or unresolvable safety blockers.

## 14–15. Superseded founder amendments (2026-11-26 to 2026-11-30)

The direct-execution delegation (2026-11-26) and the OMP-only reauthorization (2026-11-30) are historical and confer no current authority; §16 and §17 govern current orchestration. The founder retains authority over capital, broker/account access, live deployment, strategy admission, permission and risk-policy changes, kill-switch reset, and commit/push approval; capital remains **NO-GO**. Preserve every pre-existing user modification, untracked file, local dataset, and generated artifact. Git history retains the full text.

## 16. Founder amendment — Orca orchestration authorized (2026-12-02)

The founder explicitly authorized Orca worker orchestration on 2026-12-02 to parallelize independent slices. This section supersedes the OMP-only-executor language in §13 only as follows.

- OMP remains coordinator, integrator, and the final writer of `plan/qna_plan.json`, `AGENTS.md`, `CANONICAL.md`, `TRUTH.md`, and any file two workers could touch.
- Orca workers may be started for independent, non-overlapping write scopes. Every worker spec must name its exact files, acceptance command, evidence path, and the rule that it may not edit any other file.
- One writer per file is absolute. A worker that needs an out-of-scope change reports it back; it does not make it.
- Workers may never: change trading permissions, `tradable`, risk policy, kill-switch state, broker/account binding, capital status, or commit/push. Capital remains NO-GO.
- Pre-existing user modifications, untracked files, datasets, and generated artifacts remain untouched. Workers do not run `git reset`, `git clean`, destructive deletes, or broad formatters.
- The coordinator reruns each worker's acceptance command before accepting its result. A worker's self-report is not evidence.
- Resource limit: at most three concurrent Orca **write** workers, and fewer when free RAM is below 8 GB. Each worker uses `--worktree current` unless its files conflict; no new worktree copies of the full repository unless required. This cap does not limit read-only §17 specialists, which may run concurrently within host memory and disk limits.
- This amendment does not relax any safety, evidence, or capital gate in `CANONICAL.md`.

## 17. Founder directive — mandatory specialist-agent audits (2026-12-09)

The founder directed that a full audit or major implementation campaign must use **at least 20 distinct specialist sub-agents**, not a single generalist and not a list of role names. This section supersedes the historical no-subagent rule formerly in §13. It does not relax §16's one-writer rule or three-concurrent-write-worker cap.

- **Coverage.** Full audits and major campaigns must engage at least 20 distinct specialists covering, at minimum: security and supply chain; market-data provenance; Python build/runtime; Rust workspace; dashboard; release engineering; test infrastructure; strategy lifecycle; agentic/LLM boundaries; Python-to-Rust migration; portfolio/quant math; performance/reliability/observability; quantitative evidence; execution and reconciliation; configuration/dependencies; source/CLI flow; documentation/registers; repository inventory; backtest/walk-forward integrity; API/auth contracts; and risk/kill-switch authority. Smaller tasks scale down and must state why the full count is not applicable.
- **Assignment contract.** Every specialist gets a unique agent ID and a written scope naming target files or questions, read/write authority (default read-only), explicit non-goals, acceptance command or evidence format, and the rule that it may not edit another agent's files. A role label without an agent ID is not coverage.
- **One writer per file.** Read-only specialists may run in parallel. Any specialist permitted to write gets a disjoint file set, and the coordinator remains the final writer of shared authorities.
- **Independent verification.** The coordinator reruns each acceptance command and reads the artifact before accepting a result. A subagent's self-report is a claim, not evidence.
- **Findings register.** Every finding states severity, evidence path and line, affected paths, impact, remediation, owner, dependencies, and acceptance criteria. Findings that are not fixed become plan tasks or an explicit no-change disposition.
- **Status honesty.** Record every assignment as `DONE`, `BLOCKED`, `FAILED`, or `NOT_APPLICABLE`. If fewer than 20 specialists can be engaged, say so and name the shortfall; never simulate agents, fabricate their reports, or claim coverage from role names.
- **Resource discipline.** Read-only specialists must not build, run tests, regenerate graphs, or mutate state unless the coordinator explicitly authorizes it. On this host, free disk below 6.0 GB forbids compilation regardless of agent count.
- **Authority unchanged.** No specialist, coordinator, or swarm may change trading permissions, `tradable`, risk policy, kill-switch state, broker/account binding, capital status, or commit/push. Capital remains **NO-GO**.
- **Reporting.** The final report lists the agents engaged, their IDs and statuses, files changed, commands run with exit codes, evidence paths, remaining blockers, and the standing capital **NO-GO** statement.
