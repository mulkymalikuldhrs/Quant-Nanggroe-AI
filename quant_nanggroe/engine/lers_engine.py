"""
LERS - Liquidity Event Reaction State Framework
Market Physics integration for QNA trading pipeline.
MARKET_STATE -> LIQUIDITY_EVENT -> REACTION -> DISPLACEMENT -> 
STRUCTURE_RESPONSE -> STATE_TRANSITION -> PROBABILITY -> STRATEGY
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional


class LiquidityEventType(Enum):
    BSL_SWEEP = 'bsl_sweep'
    SSL_SWEEP = 'ssl_sweep'
    NO_EVENT = 'no_event'

class ReactionType(Enum):
    REVERSAL = 'reversal'
    CONTINUATION = 'continuation'
    NO_TRADE = 'no_trade'

class DisplacementClassification(Enum):
    STRONG = 'strong'
    MODERATE = 'moderate'
    WEAK = 'weak'
    NONE = 'none'

@dataclass
class LiquidityEvent:
    event_type: LiquidityEventType
    level_price: float
    sweep_depth_atr: float
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    @property
    def is_significant(self) -> bool:
        return self.sweep_depth_atr > 0.3

@dataclass
class ReactionMeasurement:
    reaction_magnitude_atr: float
    structure_shift: bool
    @property
    def is_strong(self) -> bool:
        return self.reaction_magnitude_atr > 1.0

@dataclass
class LERSResult:
    event_type: LiquidityEventType
    reaction_type: ReactionType
    displacement: DisplacementClassification
    # None means NOT ESTIMATED. This engine has no dataset behind it, so it
    # has no business reporting a probability. The measured conditional rates
    # live in `research/lers_research.py`; see the module docstring. A previous
    # version returned the literals 0.3/0.7 here, overstating reversal odds
    # ~9x against the repo's own 2165-event set.
    probability_reversal: Optional[float] = None
    probability_continuation: Optional[float] = None
    confidence: float = 0.0
    signal: Optional[str] = None

class LiquidityEventDetector:
    def detect(self, price: float, high: float, low: float,
               atr: float, prev_high: float, prev_low: float) -> Optional[LiquidityEvent]:
        if atr <= 0:
            return None
        sweep_above = high > prev_high and (high - prev_high) / atr > 0.3
        sweep_below = low < prev_low and (prev_low - low) / atr > 0.3
        if sweep_above:
            return LiquidityEvent(LiquidityEventType.BSL_SWEEP, prev_high, (high-prev_high)/atr)
        if sweep_below:
            return LiquidityEvent(LiquidityEventType.SSL_SWEEP, prev_low, (prev_low-low)/atr)
        return None

class LERSEngine:
    """Classifier for a liquidity-sweep event.

    Reports only what it measured. `probability_reversal` and
    `probability_continuation` are always None here: this class has no
    dataset, so it has no conditional frequency to report. The measured
    rates live in `research/lers_research.py`, which refuted the
    reaction-strength hypothesis (VERDICT: REFUTED AS CONFOUNDED).

    A sweep is an EVENT, not a signal. `signal` is therefore None unless the
    event clears both the reaction deadband and the displacement threshold;
    otherwise there is nothing to act on.
    """

    REACTION_DEADBAND_ATR = 0.20
    DISPLACEMENT_STRONG_ATR = 1.00

    def classify(self, price: float, high: float, low: float,
                 atr: float, prev_high: float, prev_low: float,
                 structure_shift: bool = False) -> LERSResult:
        event = LiquidityEventDetector().detect(
            price, high, low, atr, prev_high, prev_low
        )
        if event is None:
            return LERSResult(
                event_type=LiquidityEventType.NO_EVENT,
                reaction_type=ReactionType.NO_TRADE,
                displacement=DisplacementClassification.NONE,
                signal='NO_TRADE',
            )

        swept_up = event.event_type is LiquidityEventType.BSL_SWEEP

        # Two DIFFERENT distances, previously conflated into one variable:
        #
        #   penetration — how far the bar poked THROUGH the swept level. The
        #     detector already measured it (event.sweep_depth_atr); the old
        #     code recomputed abs(price - level_price), but level_price IS the
        #     level, so that collapses to ~0 whenever price sits on it and
        #     every event looked like a deadband no-reaction.
        #
        #   rejection — whether the level HELD afterwards, measured by the
        #     close against the level. This is the reversal/continuation
        #     question, and the one the framework exists to answer.
        #
        # A BSL sweep is defined by high > prev_high, so the close decides
        # whether the level held: closing back BELOW the level is rejection
        # (reversal); closing above means the breakout held (continuation).
        # An SSL sweep is the mirror image.
        if swept_up:
            rejected = price < event.level_price
        else:
            rejected = price > event.level_price

        rt = ReactionType.REVERSAL if rejected else ReactionType.CONTINUATION

        # Magnitude of the reaction is the close's travel away from the level,
        # in ATR. This is the quantity the deadband and displacement
        # thresholds are defined against.
        mag = abs(price - event.level_price) / atr if atr > 0 else 0.0

        if mag < self.REACTION_DEADBAND_ATR:
            # An event was detected but the reaction was too small to act on.
            return LERSResult(
                event_type=event.event_type,
                reaction_type=ReactionType.NO_TRADE,
                displacement=DisplacementClassification.WEAK,
                confidence=min(mag / 2.0, 1.0),
                signal='NO_TRADE',
            )

        if mag > self.DISPLACEMENT_STRONG_ATR:
            dp = DisplacementClassification.STRONG
        else:
            dp = DisplacementClassification.MODERATE

        # A trade candidate requires a decisive reaction AND a confirmed
        # structure shift. Anything less is an event, not a signal.
        sig = None
        if dp is DisplacementClassification.STRONG and structure_shift:
            if rejected:
                sig = 'SHORT_CANDIDATE' if swept_up else 'LONG_CANDIDATE'
            else:
                sig = 'LONG_CANDIDATE' if swept_up else 'SHORT_CANDIDATE'

        return LERSResult(
            event_type=event.event_type,
            reaction_type=rt,
            displacement=dp,
            confidence=min(mag / 2.0, 1.0),
            signal=sig,
        )


# ReactionAnalyzer alias for compatibility
ReactionAnalyzer = ReactionMeasurement
