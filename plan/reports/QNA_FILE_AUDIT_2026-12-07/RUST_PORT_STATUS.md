# QNA Rust Port Status — 2026-12-07

## Current state

- The QNA-owned Rust kernel is `rust/qna-risk-core`, a small drawdown kernel exposed through a C ABI and Python bridge.
- Its Rust unit tests: 9 passed.
- Python/Rust parity tests: 27 passed.
- The application environment does not set `QNA_RISK_BACKEND`; the runtime default remains Python. The Rust kernel is therefore optional, not the default production risk path.
- The Python and Rust implementations currently share the same invalid-equity snapshot/restore weaknesses; parity is not a safety proof.
- The separate `external/mt5x` Rust workspace is a broker gateway dependency, not the broad QNA backend migration.
- UI/dashboard remains TypeScript/Next.js and is excluded from Rust porting, but is included in security and contract audit.

## Coverage and map integrity

- `rust/COVERAGE.csv` and `rust/AUDIT_SLICES.csv` cover 2,801 tracked files, with 2,801 unique paths in the slice manifest.
- The manifests are untracked and do not cover untracked or ignored local files.
- `rust/PORT_MAP.md` reports 0/138 and is stale relative to `rust/MAP.md` and the R1.1 drawdown implementation.
- The coverage ledger lists 1,109 non-UI port targets (1,066 Python units plus 43 runtime/config units); this is a target inventory, not evidence those units are already ported.

## Migration acceptance rule

Do not mark a Python unit as ported merely because a Rust crate exists or parity tests pass. Each unit needs:
1. Canonical source-of-truth mapping and behavior contract.
2. Rust implementation and unit/property/fuzz tests.
3. Python-vs-Rust parity tests across normal, boundary, malformed, and adversarial inputs.
4. Integration into the production execution path behind a reversible feature flag.
5. Observability and error semantics parity.
6. Fail-closed behavior for missing/invalid data.
7. Performance and resource validation.
8. Explicit rollback and versioning strategy.
9. Runtime proof that the intended Rust backend is actually selected.


## External MT5X verification

- Workspace: 8 Rust crates, 53 Rust source files, Cargo.lock present; source and bundled CLI both report 0.1.0.
- `cargo test --locked --workspace`: 88 passed, 0 failed, using MT5X mock adapter and read-only permission.
- `cargo fmt --all -- --check`: passed.
- `cargo clippy --locked --workspace --all-targets -- -D warnings`: passed.
- Python sidecar unittest suite: 19 passed, 1 skipped because MetaTrader5 package is installed on this host; the missing-package fail-closed branch was not exercised.
- QNA selects `QNA_BROKER_BACKEND=mt5x`; the standard per-user MT5X config directory had no active profile/config file at audit time (audit/intents logs were present). No terminal doctor/connect or broker action was attempted.
- `external/mt5x` is ignored by QNA Git and has no nested .git metadata. A locked release build is being compared with the bundled binary; do not assume the binary is source-identical until the hash comparison is recorded.

- Locked Windows x64 release build completed successfully (4m20s). Bundled binary SHA-256: `8A1584AF36AB5005A01925C305103422705D93F36F4EC7C6F1015D270B2ABBEC`; freshly built source binary SHA-256: `D3842AD15D0852A7EA41043941FBAF7B826C9C4CB0BE0032CC1A775489C5CB0A`. Sizes: 8,935,424 vs 3,876,864 bytes. Both report version 0.1.0 and their top-level --help output is byte-identical after text normalization. Hash/size mismatch does not alone prove source mismatch (build flags/debug symbols may differ), but binary provenance is **not established**.
