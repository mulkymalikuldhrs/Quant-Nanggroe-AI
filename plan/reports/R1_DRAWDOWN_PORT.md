# R1.1 — Drawdown Rust Port (first engine/risk unit)

**Date:** 2026-12-04  
**Status:** parity verified for one unit; R1 is **not** complete.  
**Capital:** NO-GO unchanged.

> **Historical clarifier (2026-12-08):** this report records the ABI v2 boundary
> as measured on 2026-12-04. The current `rust/qna-risk-core` source declares
> ABI v3 (snapshot latches) and `rust_drawdown.py` requires version 3. The
> evidence below is retained as written for that date and was not re-run.

## Scope

Ported only `quant_nanggroe/engine/risk/drawdown.py`'s deterministic
`DrawdownMonitor` state machine:

- max-drawdown clamp against the constitutional 10% limit;
- first-update re-baseline at the `>=100_000` sentinel equity;
- peak/current/trough, bars-since-peak, max-observed drawdown, recovery factor;
- inclusive breach boundary (`current_drawdown >= effective_limit`);
- `snapshot()` / `restore()` semantics, including rejecting non-positive/non-finite
  peaks and ratcheting the observed-drawdown watermark.

**Not ported:** `calculate_cvar_drawdown`, `calculate_risk_of_ruin`,
`estimate_recovery_time`, `trading_permission`, `manager`, `kill_switch`,
`checks`, `exit_manager`, execution, brokers, or any order path.

## Artifacts

| Path | Purpose |
|---|---|
| `rust/qna-risk-core/Cargo.toml` | Standalone `cdylib`/`rlib` crate, no third-party dependencies. |
| `rust/qna-risk-core/src/lib.rs` | Kernel + C ABI. |
| `quant_nanggroe/engine/risk/rust_drawdown.py` | ctypes bridge; hard failure when the library is absent. |
| `quant_nanggroe/engine/risk/drawdown.py` | `QNA_RISK_BACKEND=rust` switch via `__new__`; default remains Python. |
| `scripts/build_rust_risk.py` | Toolchain discovery + build; fails closed. |
| `scripts/r0_baseline.py` | Adds `engine_risk.drawdown` to the replay baseline. |
| `plan/reports/r0_baseline.json` | Recorded Python contract. |
| `tests/test_drawdown_rust_parity.py` | 23 parity/invariant/negative-control tests. |
| `scripts/bench_rust_risk.py` | Reproducible Python-vs-Rust update microbenchmark. |
| `plan/reports/R0_Q6_3_DECISION_2026-12-04.md` | Q6.3 per-directory decision matrix (dated authorization addendum). |

## Environment

- `cargo 1.100.1 (3acc79c0c 2026-11-05)`
- `rustc 1.100.1 (20ddd0171 2026-11-25)`
- Windows x64; C: 3.5 GB free at build time.
- Rust output for this crate is ~1.3 MB; no large artifacts were created.
  The historical ">=6 GB headroom" condition for *larger* ports is **not** met,
  so this authorization does not extend beyond this unit.

## Commands and results (re-verified 2026-12-04)

```text
C:\Users\Hi\.cargo\bin\cargo.exe test --manifest-path rust/qna-risk-core/Cargo.toml
# 7 passed; 0 failed; exit 0

.venv\Scripts\python.exe scripts\build_rust_risk.py
# exit 0; artifact rust/qna-risk-core/target/release/qna_risk_core.dll

.venv\Scripts\python.exe -m pytest tests/test_drawdown_rust_parity.py -q -p no:cacheprovider --basetemp=.pytest_tmp_rust_final3
# 23 passed; exit 0

.venv\Scripts\python.exe scripts\r0_baseline.py --check
# OK: baseline matches; exit 0

.venv\Scripts\python.exe scripts\bench_rust_risk.py --iterations 200000 --repeats 5
# python 0.409597s (2048.0 ns/update)
# rust   0.857164s (4285.8 ns/update)
# rust/python speed ratio: 2.093x; exit 0
```

The benchmark is deliberately included as negative evidence: this 2026-12-07 ctypes call
pattern was ~2x slower than the Python method, so the port was not presented as a
performance win at that time. **Superseded by the 2026-12-09 addendum:** after binding
the symbol once and reusing the output struct, the same benchmark measures 0.925x.
The old number remains evidence of the pre-optimization cost, not the current state.

CI wiring: `.github/workflows/ci.yml` now runs `cargo test`, builds the kernel,
and runs the Rust parity suite on both Ubuntu and Windows runners. This local
session did not observe a hosted CI run; the equivalent commands above are the
evidence, and the CI job is configuration until a push executes it.

Negative control for the baseline check: changed
`engine_risk.drawdown.restore.current_drawdown` from `0.1` to `-1.0` in a
temporary copy of `r0_baseline.json`; `--check` exited **1** with
`.engine_risk.drawdown.restore.current_drawdown: 0.1 != -1.0`. The original
file was restored and `--check` returned `OK: baseline matches`.

Negative controls covered by pytest:

- missing library under `QNA_RISK_BACKEND=rust` raises `RustRiskUnavailable`
  (no silent Python fallback);
- a library reporting ABI `3` while the bridge requires `2` is rejected with
  `RustRiskUnavailable` and never binds drawdown symbols;
- null C handles return `+inf` drawdown and `breached=1`; update/snapshot/restore
  return failure (`0`) instead of a safe-looking zero;
- `peak_equity` of `0`, negative, `NaN`, or `inf` is rejected by both backends;
- a lower restored watermark does not erase an already-observed drawdown;
- zero initial equity never divides by zero;
- a custom limit of `0.50` is clamped to the constitutional `0.10`.

## C ABI security review (2026-12-04)

Scope: `qna_risk_core.dll` ABI v2, the only exported boundary.

- **Null handles fail closed.** Before ABI v2, a null handle reported
  `current_drawdown=0.0`, `max_drawdown=0.0`, `is_breached=0` — a missing
  monitor looked safe. v2 returns `+inf`, `+inf`, and `1`; mutating calls
  return `0`. The Python bridge rejects null before calling, and now the C
  boundary cannot silently convert loss of state into "no drawdown".
- **Struct layout is pinned.** Both structs are `#[repr(C)]`; the Python
  ctypes mirrors use the same field order and widths. The parity suite
  compares every field, not just the returned status.
- **Library discovery is explicit.** Only `QNA_RUST_RISK_LIB` or the crate's
  `target/{release,debug}` directory is loaded. There is no PATH search,
  network load, or fallback to another library.
- **Ownership is explicit.** `qna_dd_new` box-allocates; `qna_dd_free` is
  null-safe; `RustDrawdownMonitor` closes in `__del__` and accepts context
  management. No cross-thread sharing is exposed by the bridge.
- **ABI negotiation precedes binding.** `qna_risk_abi_version()` is checked
  before any drawdown symbol is assigned or called.

This is a self-review by the porting executor, not the independent review
required by `docs/RUST_ROLLBACK_POLICY.md` §8.

## Recorded contract sample

From `plan/reports/r0_baseline.json` (`engine_risk.drawdown`), sentinel case:

| Equity | Current DD | Max DD | Bars | Breached |
|---:|---:|---:|---:|---|
| 1,000,000 | 0.000000 | 0.000000 | 1 | false |
| 950,000 | 0.050000 | 0.050000 | 2 | false |
| 900,000 | 0.100000 | 0.100000 | 3 | true |
| 1,010,000 | 0.000000 | 0.100000 | 0 | false |
| 899,000 | 0.109900990099 | 0.109900990099 | 2 | true |

Rust reproduces those values exactly at the recorded precision; the test also
replays the full recorded JSON, not only hand-written cases.

## Rollback

- Unset `QNA_RISK_BACKEND` (or set it to `python`) to return to the original
  Python class. No caller changes are required.
- `QNA_RUST_RISK_LIB` can point at a specific shared library for canary testing.
- If the native library is missing, Rust mode refuses to start the monitor; it
  does not degrade to Python.
- Revert this change set (`rust/`, `rust_drawdown.py`, `drawdown.py` switch,
  baseline extension, tests) to restore the pre-port repository state.

## Residual risks / gates still open

1. No independent review of the C ABI or parity yet; this is a self-verified
   first increment. The C ABI security review above is also self-review.
2. The microbenchmark exists and shows the FFI path is ~2x slower; there is no
   performance justification for lifting this unit.
3. Q6.6 mixed-runtime operations, version negotiation, and rollback are
   written in `docs/RUST_ROLLBACK_POLICY.md`; founder acceptance is still open.
4. `trading_permission`, `manager`, `kill_switch`, `checks`, and
   `exit_manager` remain Python. No order path was changed.
5. Disk headroom is 4.1 GB free, below the 6 GB gate; do not start larger ports.
6. Capital remains NO-GO; this port opens no trading or admission gate.

## 2026-12-09 addendum — ABI v3 rebuild and margin

- `scripts/build_rust_risk.py` rebuilt `rust/qna-risk-core/target/release/qna_risk_core.dll` with `cargo 1.100.1`; the ABI is v3.
- `tests/test_drawdown_rust_parity.py`: **29 passed**.
- `cargo test --manifest-path rust/qna-risk-core/Cargo.toml --release`: **13 passed**.
- `QNA_RISK_BACKEND=rust` selects `RustDrawdownMonitor`; `update(900.0).is_breached` on a 1,000 initial equity is `True`.
- `scripts/bench_rust_risk.py --iterations 200000 --repeats 5`: Rust **0.925x** Python (faster) after binding the update symbol once and reusing the output struct; prior measurements were 1.60x and 2.093x slower across pre-optimization runs. This is a microbenchmark, not an end-to-end claim.
- Disk gate: regenerable `target` caches, browser/npm caches, npm `_npx`, and `~/.cargo/registry` sources were cleared; `df -h /c` measured **6.2 GB free**, meeting ADR-009's floor with ~0.2 GB margin. This is enough for the existing risk crate, not for a new multi-crate wave; the next cargo build may re-fetch crates.
- Residual item 5 above is superseded by this measurement; items 1, 2, 3, 4, and 6 remain open.
