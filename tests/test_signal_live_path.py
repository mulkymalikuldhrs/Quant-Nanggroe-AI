"""Regression: the LIVE engine threw away every real strategy signal.

`AutonomousPipeline._extract_signal` (quant_nanggroe/engine/agentic/autonomous.py)
gated its normalisation on the wrong attribute:

    if hasattr(result, 'signal_type'):
        sig = result.signal_type.value
        conf = getattr(result, 'confidence', 0.5)

But `StrategySignal` (quant_nanggroe/engine/strategies/base.py:58-83) declares
`direction: SignalDirection` and has NO `signal_type` field at all, so that
branch was permanently False. And because `StrategySignal` is a Pydantic
BaseModel, the `pandas.Series` fallback below it could not catch it either —
every result fell through to `("hold", 0.0, "Unknown result: StrategySignal")`.

Consequence: the `signals` list in `_ensemble_signal` stayed empty, the method
answered "No strategy produced a signal", and the whole trading engine was
inert while looking perfectly healthy. Commit 705e3d30 fixed the identical bug
in the API-route extractor (api/routes/signal_generator.py) and left this live
copy untouched, which is exactly why it survived.

A second, subtler lie in the same lines: `getattr(result, 'confidence', 0.5)`
manufactures a mid confidence the strategy never expressed. 0.5 crosses the
`conf > 0.0` gate in `_ensemble_signal` and reaches `check_trade` — a
fabricated number presented as a measured one.

These tests pin both facts against REAL `StrategySignal` objects, not
SimpleNamespace stand-ins, so a field rename in base.py breaks them loudly.
"""

from __future__ import annotations

import math
import types

import pytest

from quant_nanggroe.engine.agentic.autonomous import AutonomousPipeline
from quant_nanggroe.engine.strategies.base import SignalDirection, StrategySignal


def _extract(result, name: str = "sma_cross"):
    """Call the real live extractor without constructing the whole pipeline.

    `_extract_signal` is pure — it touches no instance state — so binding the
    unbound function to a bare namespace is faithful, exactly as
    tests/test_time_stop_exit.py:80-84 does for its method.
    """
    stub = types.SimpleNamespace()
    stub._extract_signal = AutonomousPipeline._extract_signal.__get__(stub)
    return stub._extract_signal(result, name)


def _signal(direction: SignalDirection, confidence: float | None = 0.7) -> StrategySignal:
    return StrategySignal(
        strategy_name="sma_cross",
        symbol="EURUSD",
        direction=direction,
        confidence=confidence,
    )


# ── The core claim ──────────────────────────────────────────────────


@pytest.mark.parametrize(
    "direction, expected",
    [
        (SignalDirection.BUY, "buy"),
        (SignalDirection.SELL, "sell"),
        (SignalDirection.HOLD, "hold"),
        (SignalDirection.EXIT, "hold"),
    ],
)
def test_a_real_strategy_signal_survives_the_live_engine_extractor(direction, expected):
    """A genuine StrategySignal must reach the ensemble as its own direction.

    The case matters as much as the direction: `SignalDirection` is UPPERCASE,
    `StrategyVote.direction` is lowercase and compared verbatim by
    `signal_aggregator.py:105,:111`. Emitting "BUY" would land in the abstainer
    bucket — the same silent no-trade this bug already caused.
    """
    sig, conf, reason = _extract(_signal(direction))

    assert sig == expected, f"{direction} was reported as {sig!r}, not {expected!r}"
    assert conf == (0.7 if expected != "hold" else 0.0)
    # A "hold" must never be dressed up as a decision the engine could act on.
    if expected == "hold":
        assert conf == 0.0, "a non-actionable direction must not carry confidence"
    assert reason  # never an empty/uninformative string


def test_the_enum_value_is_not_echoed_as_the_wire_format():
    """Guards the exact defect: the old code returned the raw enum value
    ("BUY"), which the lowercase consumer cannot match. Pinned independently so
    a future "normalisation" that leaks uppercase fails here, not in production.
    """
    sig, _conf, _reason = _extract(_signal(SignalDirection.BUY))
    assert sig == "buy"
    assert sig != SignalDirection.BUY.value
    assert sig == sig.lower()


# ── Fail-closed confidence ──────────────────────────────────────────


def test_missing_confidence_is_zero_not_a_manufactured_half():
    """A signal with no confidence must not be promoted into a trade.

    The old `getattr(result, 'confidence', 0.5)` invented a 0.5 that cleared
    the `conf > 0.0` gate in `_ensemble_signal`. Unknown -> 0.0, which the gate
    then rejects. This is the difference between "the strategy said nothing"
    and "the strategy is 50% sure", and only one of those is measured.
    """
    bare = types.SimpleNamespace(direction=SignalDirection.BUY)
    sig, conf, _reason = _extract(bare)

    assert sig == "buy"
    assert conf == 0.0, "missing confidence must not default to a fabricated 0.5"


@pytest.mark.parametrize(
    "bad", [None, float("nan"), float("inf"), float("-inf"), "abc", object()]
)
def test_unusable_confidence_never_becomes_a_number(bad):
    """NaN/inf/garbage must not survive as a confidence the gates can read.

    NaN is the dangerous one: every comparison against it is False, so a NaN
    confidence silently passes a `confidence > floor` check in some code paths
    and fails it in others depending on operand order.
    """
    result = types.SimpleNamespace(direction=SignalDirection.BUY, confidence=bad)
    sig, conf, _reason = _extract(result)

    assert sig == "buy"
    assert isinstance(conf, float)
    assert math.isfinite(conf)
    assert 0.0 <= conf <= 1.0


def test_confidence_above_one_is_clamped_not_trusted():
    """Out-of-range confidence is a broken producer; clamp, never amplify."""
    result = types.SimpleNamespace(direction=SignalDirection.BUY, confidence=7.5)
    _sig, conf, _reason = _extract(result)
    assert conf == 1.0


# ── Fail-closed direction ───────────────────────────────────────────


@pytest.mark.parametrize("weird", ["LONG", "", None, 0, object(), "B U Y"])
def test_an_unrecognised_direction_is_never_coerced_into_a_trade(weird):
    """Anything not positively known to be BUY/SELL becomes "hold".

    Fail-closed by design: an unrecognised value must not default to a
    permissive one, because a wrong "buy" here is a real order downstream.
    """
    result = types.SimpleNamespace(direction=weird, confidence=0.9)
    sig, conf, _reason = _extract(result)
    assert sig == "hold"
    assert conf == 0.0


def test_a_legacy_signal_type_shape_still_normalises():
    """`signal_type` predates `direction`; the fallback must keep working.

    Removing it would silently re-break any out-of-tree strategy still using
    the old shape, and would do so in the same "hold, looks healthy" way.
    """
    legacy = types.SimpleNamespace(
        signal_type=types.SimpleNamespace(value="SELL"), confidence=0.4
    )
    assert _extract(legacy)[:2] == ("sell", 0.4)


def test_direction_wins_when_a_result_exposes_both_attributes():
    """`direction` is the canonical field on StrategySignal; if a shape carries
    both, the canonical one is authoritative. Prevents a stale `signal_type`
    from overriding a real `direction`."""
    both = types.SimpleNamespace(
        direction=SignalDirection.BUY,
        signal_type=types.SimpleNamespace(value="SELL"),
        confidence=0.5,
    )
    assert _extract(both)[0] == "buy"


def test_no_result_is_reported_as_hold_at_zero():
    _sig, conf, reason = _extract(None)
    assert (_sig, conf) == ("hold", 0.0)
    assert reason == "No signal"


# ── The downstream contract this feeds ──────────────────────────────


def test_the_extracted_direction_is_one_the_aggregator_actually_counts():
    """End of the chain: the value must survive `SignalAggregator.aggregate`.

    This is why the case is lower. `aggregate()` compares
    `vote.direction == "buy"` / `== "sell"` (signal_aggregator.py:105,:111);
    anything else is counted as an abstainer, and an all-abstain vote set
    yields `should_trade=False`. A correct-looking extraction that produces
    the wrong case is still a completely inert engine.
    """
    from quant_nanggroe.engine.execution.signal_aggregator import (
        SignalAggregator,
        StrategyVote,
    )

    agg = SignalAggregator(min_conviction=0.30, risk_per_symbol=0.005)
    for direction, should_count in (
        (SignalDirection.BUY, True),
        (SignalDirection.SELL, True),
        (SignalDirection.HOLD, False),
        (SignalDirection.EXIT, False),
    ):
        sig, conf, _reason = _extract(_signal(direction))
        out = agg.aggregate(
            "EURUSD",
            [StrategyVote(strategy_name="sma_cross", direction=sig, confidence=conf)],
        )
        assert out.should_trade is should_count, (
            f"{direction}: aggregator.should_trade={out.should_trade}, "
            f"direction={out.direction!r}, conviction={out.conviction}"
        )