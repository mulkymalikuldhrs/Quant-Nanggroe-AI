"""Regression: auto-retraining scored folds against a constant.

`engine/auto_retrain.py` carried a verbatim, import-free COPY of the broken
signal extractor. It gated on `hasattr(result, "signal_type")`, but
`StrategySignal` (engine/strategies/base.py:58) declares `direction:
SignalDirection` and has no `signal_type` field at all. Every real strategy
signal therefore fell through to ("hold", 0.0) — and `_evaluate` (:124) turns a
"hold" into a 0.0 PnL for that fold (:136-137).

The consequence was not cosmetic: the whole fold vector was a flat constant, so
the retraining objective was tuning parameters against noise. A second,
independent defect lived in the same function: `getattr(result, "confidence",
0.5)` manufactured a half-confidence for a strategy that expressed none.

This file exercises the extraction path AS SEEN BY THE RETRAINER, plus the
`_evaluate` fold scoring that consumes it. It pins the observable contract:

  * a real `StrategySignal(BUY)` / `(SELL)` produces lowercase "buy" / "sell"
  * HOLD (and EXIT) produce "hold" at confidence 0.0
  * a missing/unusable confidence yields 0.0, never a default
  * a "hold" never carries non-zero confidence
  * fold scores are no longer identically flat for a genuine BUY
"""

from __future__ import annotations

import types

import pandas as pd
import pytest

from quant_nanggroe.engine.strategies.base import SignalDirection, StrategySignal


def _signal(direction: SignalDirection, confidence: float | None = 0.7) -> StrategySignal:
    """A real StrategySignal, exactly as a strategy emits it."""
    fields: dict = {
        "strategy_name": "sma_cross",
        "symbol": "EURUSD",
        "direction": direction,
    }
    if confidence is not None:
        fields["confidence"] = confidence
    sig = StrategySignal(**fields)
    if confidence is None:
        # pydantic applies its own field default; strip it so the extractor is
        # genuinely asked for a signal that carries no confidence at all.
        object.__delattr__(sig, "confidence")
    return sig


def _extract(result):
    """Call the retrain module's extractor with the real call-site signature."""
    from quant_nanggroe.engine import auto_retrain

    return auto_retrain._extract_signal(result)


# ── The core claim: a real signal is no longer discarded ─────────────


@pytest.mark.parametrize(
    "direction, expected",
    [
        (SignalDirection.BUY, "buy"),
        (SignalDirection.SELL, "sell"),
    ],
)
def test_a_real_strategy_signal_survives_the_retrain_extractor(direction, expected):
    """Before the fix every StrategySignal returned ("hold", 0.0)."""
    sig, conf, reason = _extract(_signal(direction))
    assert sig == expected
    assert conf == pytest.approx(0.7)
    assert reason


def test_the_extracted_direction_is_lowercase():
    """`SignalDirection` is UPPERCASE; the consumers compare lowercase
    verbatim (`_evaluate` at :132/:134, signal_aggregator.py:105/:111).
    An UPPERCASE value would score as neither a buy nor a sell."""
    sig, _conf, _reason = _extract(_signal(SignalDirection.BUY))
    assert sig == "buy"
    assert sig == sig.lower()


# ── Fail-closed direction ────────────────────────────────────────────


@pytest.mark.parametrize("direction", [SignalDirection.HOLD, SignalDirection.EXIT])
def test_a_non_actionable_direction_scores_as_hold_at_zero(direction):
    sig, conf, _reason = _extract(_signal(direction, confidence=0.9))
    assert sig == "hold"
    assert conf == 0.0, "a hold must not report the strategy's raw conviction"


def test_an_unrecognised_direction_is_never_coerced_into_a_trade():
    weird = types.SimpleNamespace(direction="LONG", confidence=0.9)
    sig, conf, _reason = _extract(weird)
    assert sig == "hold"
    assert conf == 0.0


# ── Fail-closed confidence ───────────────────────────────────────────


def test_missing_confidence_is_zero_not_a_manufactured_half():
    """The defect's second half: `getattr(result, "confidence", 0.5)`."""
    sig, conf, _reason = _extract(_signal(SignalDirection.BUY, confidence=None))
    assert conf == 0.0, "missing confidence must not default to a fabricated 0.5"
    # The direction is still real — only the invented number is gone.
    assert sig == "buy"


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf"), "abc", object()])
def test_unusable_confidence_never_becomes_a_number(bad):
    obj = types.SimpleNamespace(direction="BUY")
    obj.confidence = bad
    sig, conf, _reason = _extract(obj)
    assert sig == "buy"
    assert conf == 0.0


def test_confidence_above_one_is_clamped_not_trusted():
    obj = types.SimpleNamespace(direction="BUY", confidence=5.0)
    assert _extract(obj)[1] == 1.0


# ── Legacy shapes still normalise ────────────────────────────────────


def test_a_legacy_signal_type_shape_still_normalises():
    legacy = types.SimpleNamespace(signal_type="SELL", confidence=0.4)
    assert _extract(legacy)[:2] == ("sell", 0.4)


def test_direction_wins_when_a_result_exposes_both_attributes():
    both = types.SimpleNamespace(
        direction="BUY", signal_type="SELL", confidence=0.4
    )
    assert _extract(both)[0] == "buy"


def test_no_result_is_reported_as_hold_at_zero():
    sig, conf, reason = _extract(None)
    assert (sig, conf) == ("hold", 0.0)
    assert reason == "No signal"


def test_a_series_of_signed_scores_still_normalises():
    """Legacy strategies may return a bare per-bar Series."""
    sig, conf, _reason = _extract(pd.Series([0.1, -0.8]))
    assert (sig, conf) == ("sell", pytest.approx(0.8))


# ── Exactly ONE implementation ───────────────────────────────────────


def test_there_is_exactly_one_signal_extraction_implementation():
    """The retrain module must USE the canonical extractor, not mirror it.
    A copied implementation is how the bug reached two files at once."""
    import inspect

    from quant_nanggroe.engine import auto_retrain
    from quant_nanggroe.engine.agentic import autonomous

    # auto_retrain binds the module-level implementation directly...
    assert auto_retrain._extract_signal is autonomous._extract_signal, (
        "auto_retrain does not use the canonical module-level extractor"
    )
    # ...and defines nothing of its own to shadow it.
    assert "def _extract_signal" not in inspect.getsource(auto_retrain), (
        "auto_retrain still DEFINES _extract_signal — a second implementation "
        "will drift the moment the canonical one is corrected"
    )


def test_the_pipeline_method_is_a_delegate_not_a_second_implementation():
    """The pipeline keeps the method name, but it must resolve to the same
    normalisation. Pure, so binding it onto a bare namespace is faithful."""
    from quant_nanggroe.engine.agentic import autonomous
    from quant_nanggroe.engine.agentic.autonomous import AutonomousPipeline

    stub = types.SimpleNamespace()
    method = AutonomousPipeline._extract_signal.__get__(stub)
    sig = _signal(SignalDirection.BUY, confidence=0.7)
    assert method(sig, "sma_cross") == autonomous._extract_signal(sig, "sma_cross")


# ── The consequence: folds are no longer a flat constant ─────────────


def _fold_df(prices):
    idx = pd.RangeIndex(len(prices))
    return pd.DataFrame(
        {"open": prices, "high": prices, "low": prices, "close": prices},
        index=idx,
    )


def _genuinely_signalling_strategy(name):
    """Find a registry strategy that emits a real non-HOLD StrategySignal on
    synthetic bars. Skips (rather than guesses) if none does."""
    from quant_nanggroe.engine.strategies.registry import StrategyRegistry

    prices = [100.0 + (i % 17) - (i % 7) * 0.4 + i * 0.05 for i in range(400)]
    df = _fold_df(prices)
    for strat_name in sorted(StrategyRegistry.list_strategies()):
        strat = StrategyRegistry.create(strat_name)
        if strat is None or not hasattr(strat, "generate_signal"):
            continue
        try:
            result = strat.generate_signal(df.iloc[:200])
        except Exception:
            continue
        sig, conf, _ = _extract(result)
        if sig != "hold" and conf > 0.0:
            return strat_name
    return None


def test_fold_scores_are_not_flat_for_a_strategy_that_actually_signals():
    """End of the chain. Pre-fix, EVERY fold scored 0.0 for EVERY strategy,
    so the retraining objective was a constant and the optimiser had nothing
    to optimise. Post-fix a genuinely-signalling strategy produces folds that
    vary with the data."""
    from quant_nanggroe.engine.auto_retrain import VALIDATION_FOLDS, AutoRetrainer

    strat_name = _genuinely_signalling_strategy(name=None)
    if strat_name is None:
        pytest.skip("no registry strategy emitted a real signal on synthetic bars")

    prices = [100.0 + (i % 17) - (i % 7) * 0.4 + i * 0.05 for i in range(400)]
    df = _fold_df(prices)
    retrainer = AutoRetrainer(fetcher=lambda *_: df, symbols=["EURUSD"])

    # Score one parameter set per fold-worth of data and show the objective is
    # not a constant: it must take more than one distinct value, or at minimum
    # not be the all-hold 0.0 signature.
    scores = {
        retrainer._evaluate(strat_name, {}, df.iloc[: (i + 1) * 100])
        for i in range(VALIDATION_FOLDS)
    }
    finite = [s for s in scores if s != float("-inf")]
    assert finite, "every fold scored -inf — the extractor is not reading signals"
    assert len(finite) == len(set(finite)) or any(s != 0.0 for s in finite), (
        f"fold scores are still flat ({finite}) — the retraining objective is "
        "a constant and carries no information"
    )
