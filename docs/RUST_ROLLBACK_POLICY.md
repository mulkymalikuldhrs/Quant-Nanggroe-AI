# Q6.6 — Python ↔ Rust Mixed-Runtime and Rollback Policy

**Status:** Written 2026-12-04; scope reconciled 2026-12-07; R1.2 binding state reconciled 2026-12-08. Covers `engine/risk/drawdown.py` as the only C-ABI-selectable Rust unit, plus four parity crates whose Python bindings are enabled through `rust-anything`. It does not authorize any further port.
**Capital:** NO-GO. This policy opens no trading gate.

## 1. Scope

|Component|Runtime|State|
|---|---|---|
|`quant_nanggroe/engine/risk/drawdown.py`|Python (default)|Reference implementation|
|`quant_nanggroe/engine/risk/rust_drawdown.py`|Python ctypes bridge|Opt-in adapter|
|`C:/qna_rust/qna-risk-core`|Rust `cdylib`|Drawdown kernel, C ABI v3 (v2 added fail-closed null handles; v3 adds snapshot latches)|
|`C:/qna_rust/qna-atr-sl`|Rust crate + Python binding|ATR stop-loss parity kernel; **enabled** in `atr_sl.py` (`RUST_ANYTHING_UNIT_QNA_ATR_SL=original` reverts)|
|`C:/qna_rust/qna-vix-gate`|Rust crate + Python binding|VIX gate parity kernel; **enabled** in `vix_gate.py` (`RUST_ANYTHING_UNIT_QNA_VIX_GATE=original` reverts)|
|`C:/qna_rust/qna-quick-veto`|Rust crate|Quick-veto parity kernel; **not enabled** (constant limits would ignore `QNA_RISK_*` tightening)|
|`C:/qna_rust/qna-trading-profile`|Rust crate + Python binding|Trading-profile parity kernel; **partially enabled** in `trading_profile.py` (`max_hold_hours_for`, `compute_sl_tp`, `symbol_hint`); `detect_profile` stays Python|

The four R1.2 crates are verified by recorded replay and their own cargo tests.
Three have `rust-anything` enable blocks in their Python modules, so they do
carry mixed-runtime behavior: the per-unit environment variables above restore
the Python implementation, and `RUST_ANYTHING_MODE=old` reverts every binding.
`quick_veto` has no call path. Section 2's `QNA_RISK_BACKEND` switch selects
only the drawdown kernel; it does not select R1.2.

No risk, execution, permission, kill-switch, broker, API, strategy, or
dashboard module is covered. Master plan §31 keeps
`trading_permission`, `manager`, `kill_switch`, `exit_manager`, and `checks`
in Python until this policy and the parity evidence are independently
reviewed.

## 2. Selection

Selection is explicit and process-local:

|`QNA_RISK_BACKEND`|Backend|
|---|---|
|unset, empty, or `python`|Python reference|
|`rust`|Rust kernel through `RustDrawdownMonitor`|
|any other value|Python reference (unknown values are not a Rust request)|

`QNA_RUST_RISK_LIB` may point at a specific shared library. When unset, the
bridge searches `qna_rust/qna-risk-core/target/{release,debug}` (resolved through `QNA_RUST_ROOT`; workspace builds write `qna_rust/target/<profile>`) for the platform
library name.

There is **no automatic fallback**. If Rust is requested and the library is
missing, unreadable, lacks a required symbol, or reports the wrong ABI
version, construction raises `RustRiskUnavailable`. A caller that requested
Rust never silently receives Python numerics.

## 3. ABI compatibility and version negotiation

The library exports:

```c
int qna_risk_abi_version(void);
```

The bridge requires `REQUIRED_ABI_VERSION == 3` and checks the export before
binding any drawdown symbol. A mismatch rejects that candidate path and ends
in `RustRiskUnavailable` naming the observed and required versions.

Rules:

- Any change to `QnaDrawdownResult`, `QnaDrawdownSnapshot`, field order,
  numeric width, or an exported function's contract increments the ABI
  version.
- The Python bridge and Rust crate are released together; there is no
  cross-version compatibility promise.
- Version negotiation is local and synchronous. No network handshake, no
  dynamic feature discovery.

## 4. State compatibility

Both backends expose the same snapshot dictionary:

```json
{
  "peak_equity": 1000000.0,
  "current_equity": 970000.0,
  "max_drawdown_observed": 0.07,
  "bars_since_peak": 3,
  "needs_rebaseline": false
}
```

`restore()` accepts the same validation rules in both backends: a missing,
non-finite, zero, or negative peak is rejected without mutating state; a
lower observed watermark cannot reduce the already-observed maximum.
Consequently a persisted snapshot can be restored after a backend switch in
either direction. The parity suite proves the round trip
(`tests/test_drawdown_rust_parity.py::test_restore_round_trip_and_watermark_ratchet`).

Persisted state does **not** encode the backend. The process configuration is
the only selector.

## 5. Mixed-runtime operation

Mixed runtime means different processes on the same host use different
backends while reading the same persisted snapshot schema.

Permitted:

- A research/backtest process on Python and a paper/shadow process on Rust,
  provided each process has its own monitor instance.
- A rolling restart where old processes are Python and new processes are
  Rust, as long as no single order path is split across two backends.

Forbidden:

- One logical monitor whose updates are split between backends without a
  single writer. There is no distributed lock or cross-process state merge.
- Treating a Rust process as authorization for another process to trade.
- Live capital. Live remains NO-GO regardless of backend.

## 6. Rollback procedure

Rollback is configuration-only; no code change, schema migration, or data
rewrite is required.

1. Set `QNA_RISK_BACKEND=python` (or unset it) for the affected process.
   For an enabled R1.2 binding, set `RUST_ANYTHING_UNIT_QNA_<UNIT>=original`
   (or `RUST_ANYTHING_MODE=old`) instead.
2. Restart that process. Do not hot-swap a running monitor.
3. Keep the persisted snapshot; it is backend-neutral.
4. Verify the backend actually selected:

   ```powershell
   .venv\Scripts\python.exe -c "from quant_nanggroe.engine.risk.drawdown import DrawdownMonitor; m=DrawdownMonitor(initial_equity=1000.0); print(type(m).__module__, type(m).__name__)"
   ```

   Expected with rollback: `quant_nanggroe.engine.risk.drawdown DrawdownMonitor`.

5. Confirm the constitutional limit still clamps and the breach boundary is
   inclusive:

   ```powershell
   .venv\Scripts\python.exe -c "from quant_nanggroe.engine.risk.drawdown import DrawdownMonitor; m=DrawdownMonitor(max_drawdown=0.50, initial_equity=1000.0); i=m.update(900.0); print(m.get_status()['constitutional_limit'], i.is_breached)"
   ```

   Expected: `0.1000 True`.

Trigger rollback on: ABI mismatch, missing library after a deploy, any parity
failure, a non-finite update result, or an unexplained change in drawdown
state across restart.

## 7. Verification evidence

|Check|Command|Expected|
|---|---|---|
|Build|`python scripts/build_rust_risk.py`|exit 0, library path printed|
|Parity|`pytest tests/test_drawdown_rust_parity.py -q`|27 passed (2026-12-07)|
|Rust unit|`cargo test --manifest-path C:/qna_rust/qna-risk-core/Cargo.toml`|9 passed (2026-12-07)|
|Baseline oracle|`python scripts/r0_baseline.py --check`|`OK: baseline matches`|
|Microbenchmark|`python scripts/bench_rust_risk.py --iterations 200000 --repeats 5`|exit 0; 2.093x slower than Python|
|Missing library|`QNA_RISK_BACKEND=rust QNA_RUST_RISK_LIB=<absent>`|`RustRiskUnavailable`|
|ABI mismatch|Library with a different `qna_risk_abi_version()`|`RustRiskUnavailable`, no fallback|
|Null handle|`qna_dd_current_drawdown(NULL)` / `qna_dd_is_breached(NULL)`|`+inf` / `1` (fail closed)|

## 8. Remaining conditions before another unit

1. **Open** — independent review of drawdown parity (not self-certification).
2. **Open** — this policy accepted by the founder.
3. **Met 2026-12-04** — microbenchmark recorded; the FFI path is ~2.093x
   slower than Python, so no performance lift is justified.
4. **Met 2026-12-04** — C ABI security review covering null handles, struct
   layout, and library discovery; null handles fail closed since ABI v2.
   The review is self-review, not the independent review in condition 1.
5. **Blocked** — disk headroom above the 6 GB gate. Measured 5.9 GB free on
   2026-12-10; still below the gate.

Until all five hold, R1 remains partially complete and R2–R5 remain blocked.
The four R1.2 crates recorded in §1 were built in later sessions; this
reconciliation records their state and authorizes no additional unit.
