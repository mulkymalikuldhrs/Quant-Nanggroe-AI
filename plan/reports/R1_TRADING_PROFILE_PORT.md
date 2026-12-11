# R1.2 — Trading profile port (`qna-trading-profile`)

Date: 2026-12-07
Branch: `reconstruct_rust`
Source: `quant_nanggroe/engine/risk/trading_profile.py` (167 lines; 91 code lines)
Crate: `rust/qna-trading-profile`

## Scope

Pure functions from the trading-profile module:

- `detect_profile(timeframe) -> TradingProfile`
- `max_hold_hours_for(timeframe) -> float`
- `compute_sl_tp(side, entry_price, atr_value, timeframe="H1", rr_override=None) -> dict`
- `symbol_hint(price) -> str`

The two dataclasses (`TradingProfile`, `SymbolProfile`) stay in Python. A
strategy uses the profile to size a stop and target; no order, position, or
permission is read or written. Python remains the runtime implementation.

## Input contract

`PROFILES` and `TF_PROFILE_MAP` are module constants with no loader, so the
port hard-codes the same table. Python literals preserve int-vs-float:
`sl_atr_mult` is `1.0/2.0/2.5`, `max_hold_hours` is `4/24/120` (ints). The
recorder confirms the difference: attrs carry `{"$float": "2.0"}` for the
multiplier and a bare `24` for the hold.

## Evidence

| Check | Result |
|---|---|
| `record` (generated grid, edge types, 15 targeted inputs) | 722 cases, 37 threw, 0 dropped |
| Coverage of the Python original | 91/91 lines (100%) |
| `diff` | 722/722 exact |
| `gate` | PASS (seed 826856799; 83 fresh + 169 perturbed held-out inputs, 6.9 s) |
| first `gate --held-out-cases 5` | PASS (seed 56221786; 5 + 20 held-out, 6.1 s) |
| fmt / clippy / cargo test / lockfile / unsafe / ported / runtime / spawns / coverage / api / behavior | pass |
| panics | pass with one `// INFALLIBLE:` on the profile-table lookup |
| Size | 187 Rust lines for 137 lines of Python (1.4x) |

Targeted inputs added for the branches generated inputs missed: `M7`/`M20`
(minute split), `D`/`W` (non-mapped day/week unit), `M`/`H`/`""` (no digit),
`h9`, `buy`/`long`/`sell`/`short`/`BUY` SL-TP branches, `entry=0, atr=0`, and
`symbol_hint(2000)` for the gold/ETH band.

## Semantics preserved

- `upper().strip()` normalization; exact `TF_PROFILE_MAP` membership first.
- Python `str.isdigit`/`str.isalpha` split on the remaining string;
  `int(digits)` failure is `ValueError` with the original literal text.
- `M` + digits: `<= 15` is scalp, otherwise day. Empty unit or `H`: default
  1 hour; `<= 4` is day, otherwise swing. `D`/`W`: swing; anything else: day.
- `sl_dist = sl_atr_mult * atr`; `<= 0` falls back to `entry * 0.005`;
  `rr_override` wins over the profile target.
- `buy`/`long` and `sell`/`short` arithmetic; any other side is the
  `entry * 0.95 / 1.05` fallback.
- `round(x, 5)` via fixed formatting, with non-finite values passed through
  as the recorder's `$num` markers; `-0.0` keeps its sign.
- Return dict key order: `sl`, `tp`, `profile`, `sl_distance`, `rr_target`,
  `breakeven_trigger_rr`, `max_hold_hours`.
- `None` timeframe raises `AttributeError: 'NoneType' object has no attribute
  'upper'`, as the original does, instead of a binding argument error.
- `symbol_hint` thresholds: `> 10000` BTC, `> 1000` gold/ETH, `< 10` forex,
  otherwise mid-price.

## Known boundary

`detect_profile` returns the recorder's `$object` shape
(`{"$object": "TradingProfile", "attrs": {...}}`). The generated Python
wrapper has no dataclass constructor for a return value, so a caller of the
Rust module would receive that mapping, not a `TradingProfile` instance. The
unit is therefore **not enabled** and not routed from the Python runtime;
`compute_sl_tp`, `max_hold_hours_for`, and `symbol_hint` have plain return
types and are the wiring candidates once the independent R1 review lands.

## Not ported

`SymbolProfile`, `get_symbol_profile` (if present in a later revision), and
the logger side effects remain Python. No filesystem, clock, broker, or
permission access exists in this unit.
