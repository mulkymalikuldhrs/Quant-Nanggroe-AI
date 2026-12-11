# Q6 — Rust selective reconstruction readiness

Status: **PASS for the Q6.3 readiness gate.** The porting workstream may start
incrementally under the rollback policy; capital and live trading remain
**NO-GO**.

## Gate evidence

- Gate: Q6
- Result: PASS
- Toolchain: `rustc 1.100.1 (20ddd0171 2026-11-25)`, `cargo 1.100.1 (3acc79c0c 2026-11-05)`, stable-x86_64-pc-windows-msvc.
- Rust workstream authorization: the founder's 2026-12-07 directive to realize QNA in Rust authorizes the porting workstream (O9), not capital, live trading, strategy admission, permissions, or risk-policy changes.
- Q6.2: port/keep matrix complete in `Q6_PORT_KEEP_MATRIX.md`.
- Q6.3: CI, SBOM, dependency/license policy, reproducible build, numeric parity, rollback, and benchmark criteria now exist.

## Evidence

### CI

`.github/workflows/ci.yml` runs:

- `verify_truth.py --check`, `check_imports.py`, `order_send_gate.py`, Ruff, mypy, gitleaks, and pytest;
- `cargo test --manifest-path rust/qna-risk-core/Cargo.toml`;
- `scripts/build_rust_risk.py` and the drawdown parity test;
- dashboard typecheck and vitest.

The Rust test/parity jobs are the numeric gate. A green CI run is not a claim of
trading edge.

### SBOM and licenses

- `plan/reports/q_gates/SBOM_2026-12-07.json` — 260 packages (160 PyPI, 100
  Cargo), SHA-256 `c8f9369510ae8edd6356b89bb22c12405a0ffa2e43544b15f3c96b8ae1f57662`.
- `plan/reports/q_gates/DEPENDENCY_LICENSE_POLICY.md` — allow/deny/review
  classes and the refresh procedure.
- Python metadata leaves 74 packages with an `UNKNOWN` license declaration.
  They are a review backlog and cannot ship until resolved; this is recorded,
  not treated as approval.
- `qna-risk-core` has no third-party crates. The `qna` front-door dependency
  set is recorded from `rust/app/Cargo.lock`.

### Reproducible build

Command (from `rust/qna-risk-core`):

```powershell
$env:CARGO_INCREMENTAL="0"
$env:SOURCE_DATE_EPOCH="1765065600"
$env:RUSTFLAGS="--remap-path-prefix=C:/qna_main=/src -C link-arg=/Brepro"
cargo build --release --locked --offline --target-dir target-repro-a
cargo build --release --locked --offline --target-dir target-repro-b
Get-FileHash target-repro-a/release/qna_risk_core.dll -Algorithm SHA256
Get-FileHash target-repro-b/release/qna_risk_core.dll -Algorithm SHA256
```

Result: both DLLs are
`4fc4cc00035c2a48eb997072a5d1b7730bd1f6243d5bb757cae700fc38374500`
(116736 bytes). Without `/Brepro`, the PE timestamp changes the hash; the flag
is part of the release build contract.

### Numeric parity and rollback

- Numeric parity: `rust/qna-risk-core/tests` plus the Python/Rust drawdown
  parity test already in CI.
- Rollback: `docs/RUST_ROLLBACK_POLICY.md` — opt-in via `QNA_RISK_BACKEND`,
  ABI v2, no automatic fallback, configuration-only rollback. Independent
  parity review (condition 1) and founder acceptance (condition 2) remain
  per-unit conditions, not a blanket authorization.
- Benchmarks: each ported unit must record a Python baseline and a Rust
  measurement before it can replace the Python path.

### Port/keep and sequencing

`plan/reports/q_gates/Q6_PORT_KEEP_MATRIX.md` remains the scope matrix. Ports
proceed one unit at a time through `rust-anything` bridge → record → port →
build/diff/bench/gate. A unit that has not passed parity and a benchmark stays
on the Python path.

## Non-claims

- Q6.3 readiness does not authorize capital, live trading, account binding, or
  strategy promotion.
- The SBOM is not a legal clearance; unknown licenses remain review-required.
- The reproducible hash proves build determinism on this host, not on every
  host/toolchain combination.
- No unit is claimed ported by this report.
