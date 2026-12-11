# Rust & Python Parity Audit

**Status:** NOT YET VERIFIED

## Workspace inventory

One Rust crate was found: `rust/qna-risk-core`.

- Package: `qna-risk-core` 0.1.0
- Edition: 2021
- Declared minimum Rust version: 1.75
- Library outputs: `cdylib` and `rlib`
- Release profile: panic abort, LTO enabled, one codegen unit
- Description: deterministic risk kernels with a C ABI for the Python runtime

## Required checks

1. Run `cargo test --locked` and record test count and exit code.
2. Run `cargo clippy --all-targets --all-features -- -D warnings` (or document incompatible toolchain/lints).
3. Run `cargo build --release --locked` and inspect produced library artifact.
4. Inspect exported C ABI functions, pointer/null validation, ownership, panic boundaries, integer/float validation, and error-code mapping.
5. Compare Rust risk calculations with Python reference functions using identical vectors, edge cases, NaN/Inf, zero equity, boundary thresholds, and rounding.
6. Verify Python FFI loader behavior when Rust library is absent, stale, wrong-architecture, or ABI-incompatible; fallback must be explicit and safe.
7. Verify no silent divergence between Rust and Python kernels and no live execution can bypass Python safety gates.
8. Record rollback procedure and prove it restores the last known-good backend without altering user data.

No Rust source or build configuration has been changed by this audit so far.

## Verification performed

- `cargo test --locked --offline`: **9 passed**, 0 failed, exit 0.
- `cargo build --release --locked --offline`: exit 0; Cargo reported the release profile already finished in 0.10s. Existing artifacts include `qna_risk_core.dll` (116,736 bytes) and `libqna_risk_core.rlib` (37,436 bytes), timestamps 2026-12-05. Because the artifacts predate this audit and Cargo reported no rebuild, this is an up-to-date build check, not proof of a clean rebuild.
- `cargo clippy --all-targets --all-features --offline -- -D warnings`: BLOCKED; `cargo-clippy.exe` is not installed for `stable-x86_64-pc-windows-msvc`.
- `cargo fmt --all -- --check`: BLOCKED; `cargo-fmt.exe` is not installed for the toolchain.

No toolchain components were downloaded or installed. Rust/Python behavioral parity and C ABI integration remain open.

## Python/Rust parity test

`pytest -q tests/test_drawdown_rust_parity.py -rs`: **27 passed**, exit 0 in 7.78s. This verifies the drawdown parity test set against the available Rust library. It does not establish parity for every Rust-exported function or every risk boundary; broader ABI and cross-kernel vectors remain required.
