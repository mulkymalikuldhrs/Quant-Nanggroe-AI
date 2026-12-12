# R1.2 — VIX gate port (`qna-vix-gate`)

Date: 2026-12-07
Branch: `reconstruct_rust`
Source: `quant_nanggroe/engine/risk/vix_gate.py` (94 lines)
Crate: `rust/qna-vix-gate`

## Scope

Pure numeric port of:

- `get_vix_regime(vix) -> str`
- `vix_gate(vix, direction, base_volume) -> (volume, reason)`
- `vix_gate_dict(data) -> (volume, reason)`
- `fetch_vix_from_provider() -> None`

No filesystem, clock, broker, or permission access. The module only scales a
proposed position size; it never sends or authorizes an order.

## Evidence

| Check | Result |
|---|---|
| `record --count 0 --inputs .tmp/vix_inputs.jsonl` | 54 realistic and edge cases, 3 threw |
| Coverage of the Python original | 39/39 lines (100%) |
| `diff` | 54/54 exact |
| `gate` | PASS (seed 371908164; 76 fresh + 65 perturbed held-out inputs match) |
| fmt / clippy / cargo test / lockfile / unsafe | pass |
| Ported / literals / runtime / spawns / panics | pass |

The generated Python module remains at `rust/qna-vix-gate/python/qna_vix_gate`.

## Semantics preserved

- Regime thresholds `12 / 20 / 30 / 40` and the `>=` comparisons.
- `vix is None or vix <= 0` returns `base_volume` untouched; an `int` stays an
  `int`, a string stays a string, and negative zero stays negative zero.
- Non-finite floats and negative zero travel as the recorder's `$num` markers;
  `float()` and `special_num()` encode/decode them at the boundary.
- Python's `f"{x:.1f}"` text (`nan`, `inf`, `-inf`, `30.0`).
- Duck typing errors: comparison/multiplication `TypeError` text and the
  `dict.get` `AttributeError` for non-mappings.
- `vix_gate_dict` distinguishes a missing `volume` (default `0.0`) from an
  explicit `null` (propagates to the multiplication `TypeError`), matching
  Python's `dict.get` argument evaluation.
- `direction` is accepted and never read, as in the source.

## Wiring decision

No Rust wiring. Callers perform risk sizing and remain under the independent
risk authority; the port exists for parity and future deterministic replay, not
to move a permission boundary. Python remains the runtime implementation.

## Remaining limits

- No independent review of this port.
- Disk headroom measured at 5.7 GB, below the 6 GB compile gate in
  `rust/MAP.md`; compiles fit but the gate is not relaxed.
- Capital remains **NO-GO**; this unit grants no permission.
