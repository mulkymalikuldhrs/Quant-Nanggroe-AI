# Finalization Gate Baseline — 2026-12-09

Status: baseline, not acceptance. This file records what is proven now so the
founder directive's G01-G25 gates are not confused with a completion claim.

Environment: branch `reconstruct_rust`, HEAD `a372ad9894a7a0388eef14dd6f9a13b53c308d7a`,
202 worktree entries, `cargo 1.100.1`, `rust-anything 5.1.1`.
Free disk measured during this session: 5.8 GB (below the 6 GB compile gate at
the end of the measurement window).

Production status: **NOT READY**.
Capital: **NO-GO** (ADR-008; no admitted strategy, no founder account/amount
authorization).

| Gate | Status | Evidence | Missing / next action |
|---|---|---|---|
| G01 Complete repository inventory | PARTIAL | `rust/AUDIT_INDEX.csv` and `rust/COVERAGE.csv` have 2,801 data rows (2,802 with header), 0 unassigned per ADR-014; `rust/analyze_whole_app_2026-12-09.json` covers 139 units / 1,249 files | The inventory predates the current 202 worktree changes; re-run the inventory and assign every changed/untracked path before calling it complete |
| G02 Authoritative architecture | PARTIAL | `docs/FINAL_ARCHITECTURE.md` defines target crates, flow, contracts, and security boundaries; `rust/Cargo.toml` is the single workspace root; `rust/MAP.md` maps current state; `qna-api` now holds typed payload DTOs for `/health`, `/api/readiness`, `/api/agents/status`, and `/api/agents/kill-switch/status`, checked against captured bodies | Production path is still Python; `qna-api` has no server and `qna-runtime` does not exist yet |
| G03 Full production Rust migration | FAIL | 19 crates exist: `app`, `qna-api`, `qna-domain`, `qna-config`, `qna-indicators`, `qna-kelly`, `qna-market-data`, `qna-strategy`, `qna-backtest`, `qna-portfolio`, `qna-execution`, `qna-order-gateway`, `qna-risk-core`, `qna-risk-engine`, `qna-atr-sl`, `qna-vix-gate`, `qna-quick-veto`, `qna-trading-profile`, `qna-pair-config` | Production-critical execution, risk authority, API, strategies, persistence remain Python; full migration not started at system level |
| G04 No hidden Python production fallback | FAIL | `rust/app` proxies 6/6 GET cases to Python; no Rust-served route | A Rust runtime and route cutover do not exist |
| G05 Rust workspace builds reproducibly | PARTIAL | One workspace root `rust/Cargo.toml` with 19 members; `cargo check --workspace` exit 0; `cargo test --workspace` exit 0, **165 tests passed** (2026-12-10); `cargo fmt --all --check` and `cargo clippy -D warnings` exit 0 | No clean-host release build, checksum, or SBOM for this workspace yet |
| G06 Numerical parity verified | PARTIAL | R1.1 29 pytest + 13 cargo; R1.2 `atr_sl` 7/7, `vix_gate` 54/54, `quick_veto` 334/334, `trading_profile` 722/722; R1.3 `get_alignment` 237/237 exact, gate PASS; `qna-kelly` 10/10 and `qna-portfolio` 16/16 values checked against Python (not recorded bridges) | Most numerical units are unported; parity is self-reviewed |
| G07 Risk engine independently validated | FAIL | `qna-risk-engine` implements account-bound fail-closed authorization and `verify_risk_reducing` (12 tests); `qna-order-gateway` composes it before ledger admission with 11 tests. F-01 is now fixed in the Python runtime: the gateway, MT5/MT5X connectors, `ExecutionManager`, and the order API all re-prove `reduce_only` against the live broker book through the `qna_reduction` cdylib, with 13 negative/positive controls in `tests/test_reduce_only_authority.py` and a 176-passed execution regression batch (2026-12-10) | Independent reviewer, full account-bound order-path negative controls in Rust, and account-level risk evidence are still required. Reduction authority is wired; complete risk authorization cutover is not |
| G08 Account isolation verified | PARTIAL | `qna-risk-engine` denies a second `AccountId` with `AccountIsolation`; `qna-order-gateway` always authorizes against its engine-bound account and never accepts a caller-supplied account | No two-account integration fixture or live-state isolation drill |
| G09 Kill switch verified | PARTIAL | Python tests exist for activation/containment and flatten behavior | Independent drill with a controlled environment and proof of refusal/containment not run in this session |
| G10 Execution adapters validated | NOT VERIFIED | No live/demo broker test permitted; MT5X boundary documented | Adapter contract tests against a sandbox, plus reconciliation evidence |
| G11 Backtest/live semantics reconciled | NOT VERIFIED | `qna-execution` provides one explicit order lifecycle and `qna-backtest` (14 tests) replays paper candles through that same ledger with next-bar fills and explicit costs; no live strategy order path is wired and no side-by-side replay evidence exists | Deterministic replay of the same trade lifecycle through both engines, with identical fills and costs |
| G12 Strategy robustness evaluated | FAIL | `scripts/build_oos_evidence_v2.py`, corrected next-bar fill run 2026-12-09: `vol_managed_momentum` 154 trades, net PF 1.004007; `hawkes_momentum` 128 trades, net PF 0.999842; `amihud_reversal` 52 trades, net PF 1.103129; **0/3** clear PF >= 1.30 with >= 200 trades. DSR is now measured at 3 explicit independent trials; PBO is **NOT_MEASURED** (parameterless strategies, no CSCV grid). The cache dataset audits **CORRUPT**, so the producer refuses to emit new admission evidence | No strategy clears the net OOS bar with the required sample; the data cache needs a provenance-backed re-ingest; `T13.4`/`G1` remains blocked, not done |
| G13 API and dashboard integrated | PARTIAL | Next.js dashboard exists; Python FastAPI routes exist; `rust/app` serves zero routes | Rust API, contract tests, and a dashboard smoke test against real state |
| G14 Security audit accepted | PARTIAL | Prior audit artifacts and `SECURITY_AUDIT_FINAL.md` absent | Current secret scan, authz review, dependency review, and independent acceptance |
| G15 Dependency audit accepted | PARTIAL | `SBOM_2026-12-07.json`, `DEPENDENCY_LICENSE_POLICY.md` | Refresh SBOM for the new crate and current dependencies; review licenses and advisories |
| G16 Database backup and restoration tested | NOT VERIFIED | No restore drill in this session | Backup, restore to a scratch path, integrity check, and documented RTO |
| G17 Full regression suite passes | PASS | `QNA_LIVE_TRADING=0 .venv/Scripts/python.exe -m pytest tests/ quant_nanggroe/tests/ -q -p no:cacheprovider` on 2026-12-10: **3692 passed, 13 skipped, 0 failed**, exit 0, 671.58 s (`logs/pytest_full_2026-12-10_r2.txt`). Earlier run of the same command exposed 10 failures (MT5 REMOVE constant, stale tests, missing e2b template); all were fixed and re-verified before this run. `plan_lint.py` PASS, `check_imports.py` clean, graph gate 6/6 | A full run in a clean environment is the standing requirement; this run is the evidence for the current worktree. **`T7.3` stays blocked:** `scripts/ci_local.sh` also runs `ruff check .` (45 fixable findings, exit 1) and `mypy quant_nanggroe/` (5,961 findings across 727 files, exit 1); neither is caused by this session and neither is waived. The CI workflow's quality job will be red until that debt is addressed. |
| G18 End-to-end paper trading passes | NOT VERIFIED | No paper run in this session | Paper session with live market data, simulated execution, journal/reconciliation checks |
| G19 Performance benchmarks accepted | PARTIAL | `get_alignment` 1.9x slower across the boundary; risk FFI microbench 0.925x Python (earlier) | Workload benchmarks for data, strategy, risk, and order paths |
| G20 Deployment reproducibility verified | FAIL | No clean-environment build/install artifact | Cargo workspace lock, release build, checksums, install on a clean host |
| G21 Monitoring and alerting operational | PARTIAL | Logging and health surfaces exist in Python | Prove alert delivery, deduplication, and kill-switch escalation |
| G22 Recovery procedures tested | NOT VERIFIED | Runbooks absent | Process restart, state replay, journal recovery, broker reconciliation after failure |
| G23 Documentation reconciled | PARTIAL | `TRUTH.md` verified green earlier; MAP/DECISIONS updated this session; duplicate ADR-014 recorded | Final docs set does not exist; active vs archived reconciliation remains |
| G24 Release artifacts verified | FAIL | No release candidate, checksum, or SBOM for this build | Build artifacts only after G03-G22 have evidence |
| G25 Explicit production authorization recorded | NOT GRANTED | Founder has not authorized an account and amount | Founder-only decision; capital stays NO-GO |

## Work completed in this baseline window

- One Cargo workspace root `rust/Cargo.toml` (resolver 3, release `panic=abort`,
  LTO, one codegen unit) with 9 members. `cargo check --workspace` exit 0.
- `rust/qna-domain`: Rust-native `TradingMode` (unknown fails closed), `Symbol`,
  `Quantity`, `Price`, `Side`, `OrderType`, `OrderState` (partial/unknown are
  not confirmed fills), `RiskDecision`/`DenyCode`, `OrderRequest` validation.
  `cargo test -p qna-domain` 10 passed; clippy `-D warnings` exit 0.
- `rust/qna-config`: native `AssetClass`, `TimeframeKey`,
  `PairAlignmentConfig`, seven configs, 18-symbol table, `classify_symbol`,
  `get_pair_config`, `get_alignment`. `cargo test -p qna-config` 4 passed;
  clippy `-D warnings` exit 0.
- `rust/qna-indicators`: `calc_sma`, `calc_ema`, `calc_atr`, `calc_rsi`,
  `calc_bollinger_bands` over slices, matching the pandas implementations for
  the checked fixtures (Python output captured 2026-12-09: ATR 2.25, SMA 3.5,
  EMA 2.5555555555555554, RSI 75.0, Bollinger 5.081988897471611). 7 tests.
- `docs/FINAL_ARCHITECTURE.md`: target crate map, data flow, contracts,
  security boundaries, migration sequence, and explicit non-implemented crates.
- `quant_nanggroe/core/config/pair_config.py` `get_alignment` port:
  `rust-anything record rust/qna-pair-config --inputs rust/qna-pair-config/inputs.jsonl`
  -> 237 cases, 100% line coverage; `diff` 237/237 exact; `gate` PASS
  (fmt, clippy, cargo test, unsafe, lockfile, size, literals, runtime, spawns,
  error cases, panics, build, recording, coverage, API, behavior, held-out);
  `bench` 1.9x slower across the Python boundary, so the unit is **not enabled**.
  `get_pair_config` stays Python because its return is the `PairAlignmentConfig`
  dataclass; the native `qna-config` crate now carries that contract in Rust.
- `rust/MAP.md` records the workspace, `qna-config`, `qna-domain`, and R1.3.
- `rust/DECISIONS.md` ADR-016 records the finalization directive and its limits.
- `rust/GLOSSARY.md` adds Rust-native, finalization, and engineering-complete terms.

## Honest conclusion

The repository is not engineering-complete and not production-ready. The
directive authorizes the work; it does not supply the missing measurements.
The fastest honest path is to keep porting units with `record -> diff -> gate`,
then replace the Python runtime path, while closing G07/G08/G09/G12/G16/G17
with executed evidence. Reports do not move a gate.
