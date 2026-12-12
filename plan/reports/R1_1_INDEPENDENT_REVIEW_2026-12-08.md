# R1.1 Independent Drawdown Review — 2026-12-08

- Reviewer: Hermes (separate model/provider from the QNA author).
- Mode: read-only, file tool only; no repository writes, no commands executed by the reviewer.
- Task scope: R1.1 Rust drawdown port only. Not Q7.1 and not a capital/admission decision.
- Source files reviewed: `rust/qna-risk-core/src/lib.rs`,
  `quant_nanggroe/engine/risk/rust_drawdown.py`,
  `quant_nanggroe/engine/risk/drawdown.py`,
  `tests/test_drawdown_rust_parity.py`.
- Author-captured acceptance evidence supplied to the reviewer:
  - `QNA_LIVE_TRADING=0 .venv/Scripts/python.exe -m pytest tests/test_drawdown_rust_parity.py -q -p no:cacheprovider`
    → `27 passed in 15.33s`, exit 0.
  - `/c/Users/Hi/.cargo/bin/cargo.exe test --manifest-path rust/qna-risk-core/Cargo.toml`
    → `9 passed; 0 failed`, exit 0.
- Verdict: **PASS — R1.1 only.**

## Limitation

The reviewer did not execute the two commands itself. The pass counts above are
author-captured and were verified against the test source and code paths. This
satisfies an independent source/parity review, not an independent execution
audit. Q7.1 remains blocked: core parity is incomplete, the current per-call FFI
benchmark is slower than Python, and the measurable-benefit requirement has not
been met.

## Verbatim reviewer report

## Scope

I am an independent external reviewer, separate from the QNA author. Read-only review of R1.1 only: `lib.rs`, `rust_drawdown.py`, `drawdown.py`, and `test_drawdown_rust_parity.py`. No commands executed; execution evidence is the author-captured 27 Python + 9 Rust passes supplied in the prompt.

## Evidence checked

- Source-compared Rust kernel, Python monitor, and ctypes bridge field-by-field, including C struct layout (`lib.rs:32-50` vs `rust_drawdown.py:34-51`: identical order/types).
- Recomputed test counts: Python 27 = 10 ABI/null/factory/default + 4 parametrized parity cases + boundary/clamp + restore/invalid parametrizations + zero-peak/sentinel + R0 replay + non-finite parametrizations; Rust 9 test functions.
- Checked every checklist path in code, not docstrings.

## Parity findings

- Core update logic matches: sentinel re-baseline at `>=100_000`, peak/bars/observed-watermark updates, `current/peak` recovery, inclusive breach `current >= limit` (`lib.rs:75,96-145` vs `drawdown.py:93,193-255`).
- Clamping matches three ways: Python `min(requested, MAX)` (`drawdown.py:83`), Rust constitutional min (`lib.rs:66-70`), bridge status min plus passing requested+constitutional separately (`rust_drawdown.py:150-153`).
- Snapshot/restore fields and sanitization mirror: restore always clears `needs_rebaseline`, non-finite current falls back to peak, non-finite watermark skips ratchet, negative bars clamp to 0 (`lib.rs:158-181` vs `drawdown.py:169-186`).
- Minor edges outside the core contract: `bars_since_peak=inf` is sanitized to 0 by the bridge (`rust_drawdown.py:214-217`, catches `OverflowError`) but raises uncaught `OverflowError` in Python (`drawdown.py:179-182`); bars above `i64` range are unrepresentable in the bridge struct but legal Python ints. Rust class also omits Python-only helpers (`calculate_cvar_drawdown`, risk-of-ruin, recovery-time, histories) and is not a `DrawdownMonitor` subclass, so `isinstance` checks fail under the rust backend.

## Fail-closed findings

- ABI: Rust exports version 2 (`lib.rs:23`); bridge requires exactly 2, records mismatch, and raises `RustRiskUnavailable` if no candidate passes (`rust_drawdown.py:27,84-91,126-130`). Mismatch on one candidate falls through only to another native build, never to Python.
- Missing library: hard error, no fallback. `DrawdownMonitor.__new__` has no try/except around Rust construction (`drawdown.py:61-68`); Rust init loads first and rejects null handles (`rust_drawdown.py:149-155`).
- Null handles at C ABI: current/max drawdown return `INFINITY`, breached returns 1, update/snapshot/restore return 0 (`lib.rs:211,221-265`). Python layer is stricter: closed handles raise via `_require_handle` (`rust_drawdown.py:175-179`).
- Restore: non-dict/non-finite/non-positive peak rejected before any mutation in both bridge and Rust (`rust_drawdown.py:206-211`, `lib.rs:160-162`); non-finite equity breaches and is never adopted (`lib.rs:97-113`).
- Default backend: Python unless `QNA_RISK_BACKEND` stripped/lowercased equals `"rust"` on the exact class (`drawdown.py:62-68`).

## Test-quality findings

- Not tautological overall: step-by-step cross-implementation comparison of info tuple, snapshot, and status (`test_drawdown_rust_parity.py:94-102`); behavioral clamp proof (breach at 899.999, not just displayed limit); both sides of breach boundary; parametrized invalid-snapshot rejection with state-unchanged assertions; missing-library factory raises; R0 golden replay per step.
- Weak spots: Rust `abi_version_is_exported_and_current` compares the function to its own constant (does not pin `2`; Python side and source do); Rust watermark test's prior 0.15 masks ignoring the snapshot's 0.05 (Python round-trip covers the upward ratchet); ABI mismatch uses a fake CDLL stub, not a real wrong-version binary; null-*out*-pointer branch, closed-monitor path, env case/whitespace/subclass variants untested; module-level skip (`:19-22`) means a library-less environment skips instead of failing — the captured 27-pass run is what makes this run's evidence real.

## Verdict

**PASS — R1.1 only.** All six specified properties verified in source and genuinely exercised by the 27+9 tests.

## Residual risks

- Rust backend is not a full drop-in for `DrawdownMonitor` (missing static helpers, histories, `isinstance`); enabling it globally could break callers using those.
- Malformed-bars divergence above; R0 fixture JSON was outside the four-file scope, so its provenance could not be audited here.
- CI must assert the passed count, since the Python module skips silently when the library is absent.
