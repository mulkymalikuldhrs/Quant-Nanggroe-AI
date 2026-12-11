# Q7 — Core Rust parity, replay, and benchmark

**Status: BLOCKED — one migrated unit, negative benchmark**

This report replaces the 2026-11-29 stub that said "No Rust code exists". That
statement is no longer true: the drawdown kernel is ported and parity-tested.
It is also not a Q7 pass. Plan Gate Q7 requires parity **and measurable benefit
for each migrated unit**, and "core parity" is not met by one kernel.

## Migrated unit

| Unit | Python source | Rust source | State |
|---|---|---|---|
| Drawdown state machine | `quant_nanggroe/engine/risk/drawdown.py` | `rust/qna-risk-core/src/lib.rs` | parity |

Contract: constitutional limit clamp, `>=100_000` sentinel re-baseline,
peak/current/trough, bars-since-peak, max observed drawdown, recovery factor,
inclusive breach boundary, `snapshot`/`restore` with non-finite/non-positive
peak rejection, ABI v2 null-handle fail-closed behavior.

Python remains the default backend; `QNA_RISK_BACKEND=rust` is an explicit
opt-in and a missing library refuses to start instead of falling back.

## Replay

Recorded front-door cases: `rust/app-cases/http/` (6 read-only GET requests).

```text
rust-anything app replay .
6/6 cases passed
```

Fallback rate is 100%: every recorded route is still served by the Python
original. No Rust route is wired. The `readiness` case body was refreshed after
the task ledger changed from 205 to 208 done tasks; replay compares the current
ledger-derived value.

Mutating documentation examples (`POST /api/trading/order`,
`POST /api/trading/purified/start`, `POST /api/trading/purified/trade`) are
deliberately not recorded. `app drift` reports them as unrecorded examples; that
is expected and intentional.

## Tests

```text
cargo test --manifest-path rust/qna-risk-core/Cargo.toml --locked --offline
9 passed; 0 failed; exit 0

python -m pytest tests/test_drawdown_rust_parity.py -q -p no:cacheprovider
27 passed; exit 0
```

Negative controls cover missing library, ABI mismatch, null handles,
non-finite equity, non-positive restore peak, zero initial equity, and limit
clamping.

## Benchmark

`scripts/bench_rust_risk.py --iterations 200000 --repeats 5` (recorded
2026-12-04, unchanged code path):

| Backend | ns/update |
|---|---:|
| Python | 2048.0 |
| Rust via ctypes | 4285.8 |

Rust/Python ratio: **2.093x slower**. The FFI call dominates this call pattern.
This is negative evidence, not a performance claim. No measured drawdown
bottleneck exists in Q6.1, so the plan's "measurable benefit" criterion is not
met.

## Not migrated

`trading_permission`, `manager`, `constants`, `kill_switch`, `checks`,
`exit_manager`, execution, brokers, and every order path remain Python.

## Blockers

1. No measurable benefit for the one migrated unit.
2. Core risk modules beyond drawdown are unported.
3. R1.1 parity and the C ABI are self-reviewed, not independently reviewed.
4. Disk free is 5.3 GB, below the 6 GB compile gate.
5. Founder acceptance of `docs/RUST_ROLLBACK_POLICY.md` is open.

## Gate evidence

- Gate: Q7
- Result: FAIL
- Drawdown parity: 27 pytest + 9 cargo tests, exit 0
- App replay: 6/6, 100% fallback, exit 0
- Benchmark: Rust 2.093x slower than Python
- Scope: Q7.1 only; Q7.2 remains blocked
