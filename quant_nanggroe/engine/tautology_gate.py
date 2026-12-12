"""Phase 0.0 - Tautology / leakage gate for strategy validation.

Born from LERS. H1 and H2 were strongly significant (t = -6.7 .. -16.8,
Bonferroni-passing across 3 instruments) yet the decisive test H1b - the same
hypothesis with the outcome measured AFTER the reaction window closes - FAILED
(p = 0.66 / 0.88 / 0.80). The recorded verdict: "REFUTED AS CONFOUNDED ...
artefact of overlapping windows".

A window-overlap bug is indistinguishable from alpha if nothing checks it.
This module makes the check impossible to skip.

WHY A NULL DISTRIBUTION, NOT A RETENTION RATIO
----------------------------------------------
The first version compared the in-window effect to the decoupled effect and
asked "what fraction survived?". That is wrong: when there is no real edge
BOTH numbers are noise, and the ratio of two noises is itself noise - it
happened to report 110% retention for pure look-ahead leakage and -79% for a
genuine signal. A ratio cannot distinguish "no effect" from "effect".

So the decoupled effect is instead calibrated against a NULL: the signal is
circularly shifted against the outcome at many random offsets, producing the
effect distribution you would see if the signal carried no information. The
effect only counts as real if it clears that null at the 95th percentile.

This mirrors the actual semantics we need:
  - a DEFINITIONAL overlap (LERS H1) -> big in-window number, decoupled
    effect indistinguishable from null -> FAIL
  - genuine FORWARD prediction (signal[t] predicts outcome[t+k]) ->
    decoupled effect clears the null -> PASS

Design constraints (1 laptop, i7-gen10, 16 GB, CPU only):
  - stdlib + numpy only. No new dependencies.
  - FAILS CLOSED. Insufficient data is a failure, never a pass.
  - Deterministic: fixed seed, so a gate verdict is reproducible.

Usage:
    from quant_nanggroe.engine.tautology_gate import tautology_gate

    r = tautology_gate(signal_series, outcome_series, embargo_bars=1)
    if not r.passed:
        raise SystemExit(f"LEAKAGE SUSPECTED: {r.reason}")
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import List, Optional, Sequence

import numpy as np

__all__ = [
    "TautologyResult",
    "tautology_gate",
    "shift_bars",
    "emit_verdict",
]

_NULL_SEED = 12345


@dataclass
class TautologyResult:
    """Outcome of the leakage check. `passed` False means DO NOT ADMIT."""

    passed: bool
    verdict: str
    n_samples: int
    embargo_bars: int
    effect_in_window: float
    effect_decoupled: float
    null_p95: float
    p_value: float
    z_decoupled: float
    reason: str
    evidence: str = "MEASURED"
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def shift_bars(values: Sequence[float], n: int) -> np.ndarray:
    """Shift a series BACK by `n` bars so index `t` holds `values[t + n]`.

    `lagged[t] = values[t + n]`: pairing `signal[t]` with `lagged[t]` therefore
    matches the signal to an outcome `n` bars in the FUTURE, which is the only
    direction a predictive edge can live in.

    Getting this backwards is subtle and was caught by the test suite: pairing
    a signal with its own past inverts the relationship, so a genuine forward
    edge measures as -0.05 instead of +0.77.

    Padding is NaN, never 0 - a 0 would read as a real observation and would
    silently reintroduce the bias being hunted. The last `n` entries are NaN
    because no future bar exists for them.
    """
    arr = np.asarray(values, dtype=float)
    lagged = np.full(arr.shape[0], np.nan, dtype=float)
    if n <= 0:
        return arr.copy()
    if n < arr.shape[0]:
        lagged[: arr.shape[0] - n] = arr[n:]
    return lagged


def _corr(a: np.ndarray, b: np.ndarray) -> float:
    """Pearson correlation, or NaN when undefined."""
    if a.size < 3 or np.std(a) == 0 or np.std(b) == 0:
        return float("nan")
    return float(np.corrcoef(a, b)[0, 1])


def _abs_effect(a: np.ndarray, b: np.ndarray) -> float:
    """Absolute correlation - the effect size used against the null."""
    c = _corr(a, b)
    return float("nan") if not np.isfinite(c) else abs(c)


def _null_distribution(sig: np.ndarray, out: np.ndarray,
                       n_shifts: int, seed: int) -> np.ndarray:
    """Effect sizes under circular shifts of the signal - the null.

    A circular shift keeps both series intact but destroys their true
    alignment, so each draw is the effect an uninformative signal would
    produce by luck.
    """
    rng = np.random.default_rng(seed)
    n = sig.size
    effects = []
    for _ in range(n_shifts):
        k = int(rng.integers(1, n))
        effects.append(_abs_effect(np.roll(sig, k), out))
    return np.asarray([e for e in effects if np.isfinite(e)], dtype=float)


def _empirical_p(effect: float, null: np.ndarray) -> float:
    """P(effect >= observed) under the null, with the +1 continuity correction.

    A bare "is the effect above the 95th percentile" test is fragile: with a
    fixed seed a single unlucky draw clears the bar by chance (measured: pure
    noise scoring 0.1151 against a 0.1125 threshold). An empirical p-value
    uses the whole null distribution and degrades gracefully.
    """
    if null.size == 0:
        return float("nan")
    return float((np.count_nonzero(null >= effect) + 1) / (null.size + 1))


def tautology_gate(
    signals: Sequence[float],
    outcomes: Sequence[float],
    embargo_bars: int = 1,
    min_samples: int = 30,
    null_shifts: int = 500,
    alpha: float = 0.01,
) -> TautologyResult:
    """Decide whether an edge survives decoupling the signal from the outcome.

    Args:
        signals: per-bar signal strength (e.g. reaction magnitude).
        outcomes: per-bar outcome. If measured over the SAME window that
            defines the signal, this is the level-anchored number that
            produced the pretty t-statistic.
        embargo_bars: bars of separation between signal and outcome windows.
            1 is the minimum that guarantees disjoint bars.
        min_samples: below this the result is DATA-LIMITED, which fails.
        alpha: significance level for the null test. Default 0.01, not
            0.05: 85 existing + 120 candidate strategies is 205 trials, and
            a 5% gate would admit ~10 pure-noise strategies. This gate
            fronts real capital, so it earns the stricter default.
        null_shifts: circular shifts used to build the null distribution.

    Returns:
        TautologyResult. Fails closed.
    """
    sig = np.asarray(signals, dtype=float)
    out = np.asarray(outcomes, dtype=float)

    def _fail(reason, **kw):
        base = dict(
            passed=False, verdict="FAIL", n_samples=0, embargo_bars=embargo_bars,
            effect_in_window=float("nan"), effect_decoupled=float("nan"),
            null_p95=float("nan"), p_value=float("nan"), z_decoupled=float("nan"),
            reason=reason, evidence="NONE",
        )
        base.update(kw)
        return TautologyResult(**base)

    if sig.ndim != 1 or out.ndim != 1:
        return _fail("inputs must be 1-D sequences")
    if embargo_bars < 1:
        return _fail("embargo_bars must be >= 1; overlapping windows are tautological")

    n = int(min(sig.size, out.size))
    sig, out = sig[:n], out[:n]
    if n < min_samples:
        return _fail(f"DATA-LIMITED: {n} samples < required {min_samples}", n_samples=n)

    # Positional mask only - do NOT compact the arrays. Compacting would drop
    # leading NaNs and silently misalign signal[t] from outcome[t+k], which is
    # the very error this gate exists to detect (measured: true corr 0.77 was
    # being read as 0.05).
    valid = np.isfinite(sig) & np.isfinite(out)
    if int(valid.sum()) < min_samples:
        return _fail(f"DATA-LIMITED: {int(valid.sum())} finite pairs < {min_samples}",
                     n_samples=int(valid.sum()))
    if np.std(sig[valid]) == 0 or np.std(out[valid]) == 0:
        return _fail("CONSTANT INPUT: zero variance in signal or outcome",
                     n_samples=int(valid.sum()))

    # In-window effect: the LERS H1 number (bars shared).
    eff_in = _abs_effect(sig[valid], out[valid])

    # Decoupled effect: signal[t] paired with outcome[t + embargo_bars].
    shifted = shift_bars(out, embargo_bars)
    pair = valid & np.isfinite(shifted)
    if int(pair.sum()) < min_samples:
        return _fail(f"DATA-LIMITED: {int(pair.sum())} shiftable pairs < {min_samples}",
                     n_samples=int(pair.sum()), effect_in_window=eff_in)
    eff_dec = _abs_effect(sig[pair], shifted[pair])

    null = _null_distribution(sig[valid], out[valid], null_shifts, _NULL_SEED)
    if not np.isfinite(eff_dec) or null.size == 0:
        return _fail("NULL NOT ESTIMABLE: degenerate input", n_samples=n,
                     effect_in_window=eff_in)

    p95 = float(np.percentile(null, 95))
    p_value = _empirical_p(eff_dec, null)
    # Standardised distance above the null's own spread.
    null_sd = float(null.std()) if null.size else float("nan")
    z = float((eff_dec - null.mean()) / null_sd) if null_sd > 0 else 0.0
    clears_null = bool(p_value <= alpha)
    in_window_was_real = bool(np.isfinite(eff_in)
                              and _empirical_p(eff_in, null) <= alpha)

    warnings: List[str] = []
    if eff_in > 0.6:
        warnings.append(f"high in-window correlation {eff_in:.3f} - confirm it is "
                        f"not definitional")

    if clears_null:
        passed = True
        verdict = "PASS"
        reason = (f"SURVIVES DECOUPLING: effect {eff_dec:.4f} beats the null "
                  f"(p={p_value:.4f} <= alpha={alpha}, null 95th pct {p95:.4f}, "
                  f"z={z:+.2f}) with a {embargo_bars}-bar embargo")
    elif in_window_was_real:
        passed = False
        verdict = "COLLAPSE"
        reason = (f"COLLAPSE: in-window effect {eff_in:.4f} looked strong, but once the "
                  f"windows are separated the effect is {eff_dec:.4f}, indistinguishable "
                  f"from the null (p={p_value:.4f} > alpha={alpha}) - window-overlap "
                  f"artefact, the exact LERS H1/H1b signature")
    else:
        passed = False
        verdict = "NO_SIGNAL"
        reason = (f"NO SIGNAL: decoupled effect {eff_dec:.4f} is not distinguishable "
                  f"from noise (p={p_value:.4f} > alpha={alpha}) - no forward "
                  f"predictive relationship")

    return TautologyResult(
        passed=passed,
        verdict=verdict,
        n_samples=n,
        embargo_bars=embargo_bars,
        effect_in_window=eff_in,
        effect_decoupled=eff_dec,
        null_p95=p95,
        p_value=round(p_value, 5),
        z_decoupled=z,
        reason=reason,
        evidence="MEASURED",
        warnings=warnings,
    )


def emit_verdict(result: TautologyResult, path: Optional[str] = None) -> str:
    """Render the verdict as one machine-readable JSON line.

    A single line prefixed `GATE ` so a log grep or CI parser can consume it
    without importing this module.
    """
    line = "GATE " + json.dumps(result.to_dict(), sort_keys=True)
    if path:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(line + "\n")
    return line
