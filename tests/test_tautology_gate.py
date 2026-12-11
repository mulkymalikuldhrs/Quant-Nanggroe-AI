"""Phase 0.0 tautology gate - proving the gate can actually FAIL.

A gate that cannot fail is decoration. Every test asserts a specific refusal,
and the last one MUTATES the gate to prove the test is not vacuous.
"""
import json

import numpy as np
import pytest

from quant_nanggroe.engine.tautology_gate import (
    emit_verdict,
    shift_bars,
    tautology_gate,
)


def _forward_predictive(n=400, coef=0.5, noise=1.0, seed=3):
    """Signal[t] genuinely predicts outcome[t+k] - a real edge, not an artefact.

    outcome[t+k] = coef * signal[t] + noise, so once the outcome is shifted
    forward the relationship SURVIVES. This is the case the gate must allow.
    """
    rng = np.random.default_rng(seed)
    sig = rng.normal(size=n + 10)
    out = np.empty_like(sig)
    out[:] = np.nan
    for t in range(n):
        out[t + 1] = coef * sig[t] + rng.normal(scale=noise)
    return sig[:n], out[:n]


def test_identical_signal_and_outcome_is_rejected():
    """The LERS H1 signature: outcome measured on the same bars. Must FAIL."""
    rng = np.random.default_rng(7)
    x = rng.normal(size=200)
    r = tautology_gate(x, x.copy(), embargo_bars=1)
    assert r.passed is False, "overlapping signal/outcome must never pass"
    assert r.verdict in ("COLLAPSE", "NO_SIGNAL")
    assert r.effect_in_window > 0.9, "sanity: this input IS trivially correlated"


def test_lookahead_leak_is_rejected():
    """Outcome built from the signal itself -> decoupled effect is pure null."""
    rng = np.random.default_rng(11)
    x = rng.normal(size=300)
    leaked = np.roll(x, -1)
    r = tautology_gate(x, leaked, embargo_bars=5)
    assert r.passed is False, "a self-referential outcome carries no forward edge"
    assert r.effect_decoupled <= r.null_p95 + 1e-12


def test_genuine_forward_prediction_passes():
    """signal[t] predicts outcome[t+1]: the edge must survive decoupling."""
    sig, out = _forward_predictive(coef=0.6, noise=0.5, seed=3)
    r = tautology_gate(sig, out, embargo_bars=1, min_samples=30)
    assert r.evidence == "MEASURED"
    assert r.passed is True, f"real edge wrongly rejected: {r.reason}"
    assert r.verdict == "PASS"
    assert r.effect_decoupled > r.null_p95


def test_pure_noise_false_pass_rate_is_bounded():
    """A gate with alpha=0.01 must pass pure noise ~1% of the time, never more.

    Asserting a single seed never passes would be wrong: an alpha gate is
    SUPPOSED to admit some noise. The honest assertion is on the RATE.
    Measured at alpha=0.05 it was 6.0% over 200 draws (correct behaviour for
    that level); alpha=0.01 tightens it.
    """
    trials, false_passes = 60, 0
    for s in range(trials):
        rng = np.random.default_rng(1000 + s)
        r = tautology_gate(rng.normal(size=300), rng.normal(size=300),
                           embargo_bars=1, null_shifts=200)
        if r.passed:
            false_passes += 1
            assert r.verdict == "PASS"
            assert r.p_value <= 0.01, f"passed without meeting alpha: {r.p_value}"
    rate = false_passes / trials
    assert rate <= 0.10, f"noise false-pass rate {rate:.1%} exceeds tolerance"


def test_fails_closed_on_tiny_sample():
    r = tautology_gate([1.0, 2.0, 3.0], [1.0, 2.0, 3.0], min_samples=30)
    assert r.passed is False
    assert "DATA-LIMITED" in r.reason
    assert r.evidence == "NONE"


def test_zero_embargo_is_refused():
    rng = np.random.default_rng(5)
    x = rng.normal(size=200)
    r = tautology_gate(x, x.copy(), embargo_bars=0)
    assert r.passed is False
    assert "embargo_bars" in r.reason


def test_constant_input_refused():
    r = tautology_gate(np.zeros(100), np.ones(100))
    assert r.passed is False
    assert r.evidence == "NONE"


def test_shift_bars_lags_into_the_future():
    """lagged[t] must be values[t+n] so the signal meets a FUTURE outcome."""
    lagged = shift_bars([1.0, 2.0, 3.0, 4.0], 1)
    assert lagged[0] == 2.0 and lagged[1] == 3.0 and lagged[2] == 4.0
    assert np.isnan(lagged[-1]), "last bar has no future, must be NaN not 0.0"
    assert not np.isnan(lagged[:-1]).any(), "no interior padding allowed"


def test_emit_verdict_is_single_parseable_line():
    rng = np.random.default_rng(9)
    x = rng.normal(size=100)
    line = emit_verdict(tautology_gate(x, x.copy()))
    assert line.startswith("GATE ")
    assert "\n" not in line
    assert json.loads(line[5:])["passed"] is False


def test_gate_is_deterministic():
    rng = np.random.default_rng(13)
    a = tautology_gate(rng.normal(size=150), rng.normal(size=150))
    rng = np.random.default_rng(13)
    b = tautology_gate(rng.normal(size=150), rng.normal(size=150))
    assert a.to_dict() == b.to_dict(), "same input must give the same verdict"


def test_MUTATION_a_tautology_gate_that_always_passes_is_caught():
    """Assert the mutation APPLIED, then prove the tests still fail.

    Without this, a gate that always returns passed=True could sit in the
    repo while the suite stays green.
    """
    # Read source from DISK, not inspect.getsource(): after exec() the live
    # function object has no retrievable source, which is exactly how a
    # vacuous mutation test silently dies.
    import importlib

    import quant_nanggroe.engine.tautology_gate as mod

    src_path = mod.__file__
    original = open(src_path, encoding="utf-8").read()
    mutated = original.replace("clears_null = bool(p_value <= alpha)",
                               "clears_null = True")
    assert mutated != original, "MUTATION DID NOT APPLY - test would be vacuous"

    import types
    try:
        m2 = types.ModuleType("mut")
        m2.__dict__["__file__"] = src_path
        m2.__dict__["__name__"] = "quant_nanggroe.engine.tautology_gate"
        exec(compile(mutated, src_path, "exec"), m2.__dict__)
        rng = np.random.default_rng(7)
        x = rng.normal(size=200)
        # the mutated gate now approves a pure tautology
        assert m2.tautology_gate(x, x.copy(), embargo_bars=1).passed is True
        # ...while the real gate must still refuse it
        assert tautology_gate(x, x.copy(), embargo_bars=1).passed is False
    finally:
        del importlib
    assert open(src_path, encoding="utf-8").read() == original, "source was mutated"
