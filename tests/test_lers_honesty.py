"""LERS must report only what it measured.

`engine/lers_engine.py` presents itself as the LERS implementation: a
liquidity-sweep detector feeding a reaction classifier that returns
`probability_reversal` / `probability_continuation` and a trade `signal`.
It shipped reporting values it never measured, and these tests pin the
corrected behaviour.

Four defects, each measured rather than assumed:

1. The probabilities were literals. Lines 84 and 88 both assigned
   `pr, pc = 0.3, 0.7` regardless of what was observed, so a marginal
   0.3-ATR reaction and a violent 10-ATR reaction reported identical odds.
   The measured event set in `data/lers_event_dataset.json` (2165 events)
   puts P(reversal) at 0.0333 — the hardcoded 0.30 overstated it ~9x. The
   engine has no dataset, so the honest value is None.

2. `ReactionType.REVERSAL` was declared but never assigned. The old line 82
   gave a BSL sweep CONTINUATION, inverting the sweep->reversal case the
   framework exists to detect. Exhausting the input grid proved REVERSAL
   never appeared.

3. Reaction magnitude was computed as `abs(price - level_price)`, but
   `level_price` IS the swept level — so the difference collapsed to ~0
   whenever price sat on the level and every event read as a deadband
   no-reaction. Penetration (through the level) and rejection (whether the
   level held) are two different quantities and are now kept apart.

4. Consequently every branch ended in `sig = 'NO_TRADE'`, so the engine
   could not emit a trade under any input. A trade candidate now requires a
   decisive reaction AND a confirmed structure shift, and its direction
   follows the measured rejection rather than the side that was swept.

A protection that reads as present but cannot fire is worse than an absent
one, and a probability that is a literal is a claim with no evidence behind
it. Note the framework itself remains scientifically UNPROVEN: commit
7db302f8 refuted the reaction-strength hypothesis as confounded. These tests
only assert that the code tells the truth about what it knows.
"""

import json
from pathlib import Path

import pytest

from quant_nanggroe.engine.lers_engine import (
    LERSEngine,
    LiquidityEventType,
    ReactionType,
)

# Grid over sweep side x reaction magnitude x structure-shift state.
SIDE_CASES = ["above", "below"]
MAGNITUDES = [0.05, 0.3, 0.9, 1.5, 3.0, 10.0]
SHIFT_STATES = [True, False]
OUTCOMES = ["held", "rejected"]

ATR = 0.01
LEVEL = 1.00


def _classify(
    magnitude_atr: float,
    structure_shift: bool,
    side: str = "above",
    outcome: str = "held",
):
    """Drive classify() with a controlled REACTION magnitude, in ATR.

    The reaction is the close's travel away from the swept level, so the close
    must sit off the level for the magnitude to mean anything. The bar extreme
    is pushed past the level by more than the detector's 0.3-ATR threshold so
    an event is always detected. `outcome` places the close back through the
    level (rejected -> reversal) or beyond it (held -> continuation).
    """
    engine = LERSEngine()
    depth_atr = max(magnitude_atr, 0.5)  # ensure the detector fires
    sign = 1.0 if outcome == "held" else -1.0
    if side == "above":
        # BSL sweep of the level at LEVEL.
        return engine.classify(
            price=LEVEL + sign * magnitude_atr * ATR,
            high=LEVEL + depth_atr * ATR,
            low=LEVEL - ATR,
            atr=ATR,
            prev_high=LEVEL,
            prev_low=LEVEL - ATR,
            structure_shift=structure_shift,
        )
    # SSL sweep; mirror image.
    return engine.classify(
        price=LEVEL - sign * magnitude_atr * ATR,
        high=LEVEL + ATR,
        low=LEVEL - depth_atr * ATR,
        atr=ATR,
        prev_high=LEVEL + ATR,
        prev_low=LEVEL,
        structure_shift=structure_shift,
    )


def test_probabilities_are_not_hardcoded_literals():
    """An unestimated probability must be None, never a number.

    The previous version assigned `pr, pc = 0.3, 0.7` as literals on two
    branches, so a marginal 0.3-ATR reaction and a violent 10-ATR reaction
    reported identical odds. This engine has no dataset behind it, so the
    only honest value is None.
    """
    for side in SIDE_CASES:
        for outcome in OUTCOMES:
            marginal = _classify(0.3, False, side, outcome)
            violent = _classify(10.0, True, side, outcome)
            for result, label in ((marginal, "0.3-ATR"), (violent, "10-ATR")):
                assert result.probability_reversal is None, (
                    f"{label} reaction reported P(reversal)="
                    f"{result.probability_reversal} - this engine has no "
                    "dataset, so any probability it reports is invented"
                )
                assert result.probability_continuation is None, (
                    f"{label} reaction reported P(continuation)="
                    f"{result.probability_continuation} - same reason"
                )


def test_hardcoded_probability_does_not_match_measured_event_distribution():
    """The literal must not contradict the repo's own measured event set.

    `data/lers_event_dataset.json` is the research apparatus's output: 2165
    real labelled events. P(reversal) there is 0.0333, P(continuation)
    0.4476. Claiming 0.30/0.70 is a ~9x overstatement of reversal odds.
    """
    dataset = Path(__file__).resolve().parents[1] / "data" / "lers_event_dataset.json"
    if not dataset.exists():  # research artefact, not shipped in every install
        pytest.skip("lers_event_dataset.json not present")

    events = json.loads(dataset.read_text(encoding="utf-8"))
    n = len(events)
    reversals = sum(1 for e in events if e.get("label") == "REVERSAL")
    continuations = sum(1 for e in events if e.get("label") == "CONTINUATION")
    assert n > 100, f"event set too small to be meaningful: {n}"

    measured_p_reversal = reversals / n
    engine_claim = _classify(10.0, structure_shift=True).probability_reversal

    assert engine_claim is None or abs(engine_claim - measured_p_reversal) < 0.10, (
        f"engine reports P(reversal)={engine_claim} but the measured event "
        f"set says {measured_p_reversal:.4f} ({reversals}/{n}) - the engine "
        "is not reading data it has"
    )


def test_reversal_reaction_type_is_reachable():
    """REVERSAL is declared but never assigned, so the engine cannot detect it.

    Line 82 assigns CONTINUATION to a BSL sweep, inverting the framework's
    central claim. Exhausting the input grid proves REVERSAL never appears.
    """
    seen: set[ReactionType] = set()
    for side in SIDE_CASES:
        for mag in MAGNITUDES:
            for shift in SHIFT_STATES:
                for outcome in OUTCOMES:
                    seen.add(_classify(mag, shift, side, outcome).reaction_type)

    assert ReactionType.REVERSAL in seen, (
        "classify() can never return REVERSAL across the whole input grid. "
        "A sweep whose level fails to hold must be classified REVERSAL - it "
        "is the one thing the LERS framework exists to detect"
    )
    assert ReactionType.CONTINUATION in seen, (
        "classify() never reports CONTINUATION either - a sweep that holds is "
        "the other half of the framework"
    )


def test_trade_signal_requires_confirmed_structure_shift():
    """A strong reaction alone must not produce a trade candidate.

    The structure shift is the corroboration that the reaction is real and
    not just a spike. Emitting a candidate without it would let any single
    large wick become a signal, which is how the previous version's dead
    guards hid the fact that no signal could ever fire.
    """
    engine = LERSEngine()
    atr = 0.01
    level = 1.00
    kwargs = dict(
        price=level - 3 * atr, high=level + 3 * atr, low=level - 4 * atr,
        atr=atr, prev_high=level, prev_low=level - 10 * atr,
    )

    without_shift = engine.classify(**kwargs, structure_shift=False)
    with_shift = engine.classify(**kwargs, structure_shift=True)

    # Both are the same strong rejected sweep; only the corroboration differs.
    assert without_shift.displacement is with_shift.displacement
    assert with_shift.signal == "SHORT_CANDIDATE"
    assert without_shift.signal != "SHORT_CANDIDATE", (
        "a trade candidate was emitted with structure_shift=False - the "
        "confirmation gate is not being enforced"
    )


def test_signal_is_reachable_and_directionally_correct():
    """A strong reaction with a confirmed shift must be able to emit a trade.

    The previous version could only ever return NO_TRADE, so
    SHORT_CANDIDATE and LONG_CANDIDATE were unreachable — an engine that
    advertises a signal it cannot produce. Direction is checked too: a BSL
    sweep rejected back below the level is short, an SSL sweep rejected back
    above it is long.
    """
    engine = LERSEngine()
    atr = 0.01
    level = 1.00

    # BSL swept above the level, then the close fell back below it.
    rejected_up = engine.classify(
        price=level - 3 * atr, high=level + 3 * atr, low=level - 4 * atr,
        atr=atr, prev_high=level, prev_low=level - 10 * atr,
        structure_shift=True,
    )
    # SSL swept below the level, then the close came back above it.
    rejected_down = engine.classify(
        price=level + 3 * atr, high=level + 4 * atr, low=level - 3 * atr,
        atr=atr, prev_high=level + 10 * atr, prev_low=level,
        structure_shift=True,
    )

    assert rejected_up.reaction_type is ReactionType.REVERSAL
    assert rejected_up.signal == "SHORT_CANDIDATE", (
        "a buy-side sweep rejected back below the level is a short, got "
        f"{rejected_up.signal}"
    )
    assert rejected_down.reaction_type is ReactionType.REVERSAL
    assert rejected_down.signal == "LONG_CANDIDATE", (
        "a sell-side sweep rejected back above the level is a long, got "
        f"{rejected_down.signal}"
    )


def test_no_event_path_does_not_invent_probabilities():
    """No sweep detected -> no probabilities at all, not a 0.0/0.0 pair."""
    result = LERSEngine().classify(
        price=1.0, high=1.0, low=1.0, atr=0.01,
        prev_high=1.0, prev_low=1.0, structure_shift=False,
    )
    assert result.event_type is LiquidityEventType.NO_EVENT
    assert result.probability_reversal is None
    assert result.probability_continuation is None
