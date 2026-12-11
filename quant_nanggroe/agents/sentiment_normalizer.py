"""
Multi-source sentiment normalization.

Independent implementation based on published algorithm descriptions from OpenStock (AGPL-3.0).
No source code copied; only the mathematical normalization definitions reimplemented.

Invariant: Identical inputs in different units normalize to the same value in [-1, 1].
"""

from dataclasses import dataclass
from enum import Enum
from typing import Optional


class SentimentSource(Enum):
    """Supported sentiment sources with documented scaling."""

    # Twitter/X: -1 (bearish) to +1 (bullish) - already normalized
    TWITTER = "twitter"

    # Reddit: -1 to +1 based on upvote/downvote ratio and comment sentiment
    REDDIT = "reddit"

    # NewsAPI: -1 (negative) to +1 (positive) from article sentiment
    NEWSAPI = "newsapi"

    # FinBERT: -1 (bearish) to +1 (bullish) from financial BERT model
    FINBERT = "finbert"

    # VIX-based: inverted and scaled (high VIX = bearish = -1, low VIX = bullish = +1)
    VIX = "vix"

    # Fear & Greed Index: 0-100 mapped to -1 to +1 (0=extreme fear=-1, 100=extreme greed=+1)
    FEAR_GREED = "fear_greed"

    # Put/Call Ratio: inverted (high PCR = bearish = -1, low PCR = bullish = +1)
    PUT_CALL_RATIO = "put_call_ratio"

    # Custom numeric: assumes already in [-1, 1] range
    CUSTOM = "custom"


@dataclass(frozen=True)
class SourceScaling:
    """Documented scaling parameters for each source."""

    source: SentimentSource
    input_min: float
    input_max: float
    description: str


# Documented per-source scaling - THE SOURCE OF TRUTH for normalization
SOURCE_SCALINGS = {
    SentimentSource.TWITTER: SourceScaling(
        source=SentimentSource.TWITTER,
        input_min=-1.0,
        input_max=1.0,
        description="Twitter/X sentiment already normalized to [-1, 1]",
    ),
    SentimentSource.REDDIT: SourceScaling(
        source=SentimentSource.REDDIT,
        input_min=-1.0,
        input_max=1.0,
        description="Reddit sentiment computed from upvote ratio and comment analysis, normalized to [-1, 1]",
    ),
    SentimentSource.NEWSAPI: SourceScaling(
        source=SentimentSource.NEWSAPI,
        input_min=-1.0,
        input_max=1.0,
        description="NewsAPI article sentiment already in [-1, 1]",
    ),
    SentimentSource.FINBERT: SourceScaling(
        source=SentimentSource.FINBERT,
        input_min=-1.0,
        input_max=1.0,
        description="FinBERT financial sentiment model outputs [-1, 1]",
    ),
    SentimentSource.VIX: SourceScaling(
        source=SentimentSource.VIX,
        input_min=10.0,  # Low VIX (complacent)
        input_max=80.0,  # High VIX (panic)
        description="VIX index inverted: low VIX=bullish(+1), high VIX=bearish(-1). Typical range 10-80.",
    ),
    SentimentSource.FEAR_GREED: SourceScaling(
        source=SentimentSource.FEAR_GREED,
        input_min=0.0,
        input_max=100.0,
        description="Fear & Greed Index 0-100: 0=Extreme Fear(-1), 50=Neutral(0), 100=Extreme Greed(+1)",
    ),
    SentimentSource.PUT_CALL_RATIO: SourceScaling(
        source=SentimentSource.PUT_CALL_RATIO,
        input_min=0.3,  # Low PCR (bullish)
        input_max=2.0,  # High PCR (bearish)
        description="Put/Call Ratio inverted: low=bulish(+1), high=bearish(-1). Typical range 0.3-2.0.",
    ),
    SentimentSource.CUSTOM: SourceScaling(
        source=SentimentSource.CUSTOM,
        input_min=-1.0,
        input_max=1.0,
        description="Custom source assumed to already be in [-1, 1]",
    ),
}


def normalize_sentiment(
    value: float,
    source: SentimentSource,
    clamp: bool = True,
) -> float:
    """
    Normalize a sentiment value from any source to common [-1, 1] range.

    Invariant: Identical inputs in different units normalize to the same value.

    Args:
        value: Raw sentiment value from the source.
        source: The source of the sentiment value.
        clamp: Whether to clamp output to [-1, 1] (default True).

    Returns:
        Normalized sentiment in [-1, 1] where:
        -1 = maximum bearish, 0 = neutral, +1 = maximum bullish.

    Raises:
        ValueError: If source is unknown or value is non-finite.
    """
    if not isinstance(value, (int, float)) or not (value == value and abs(value) != float("inf")):
        raise ValueError(f"Non-finite sentiment value: {value}")

    scaling = SOURCE_SCALINGS.get(source)
    if scaling is None:
        raise ValueError(f"Unknown sentiment source: {source}")

    # Linear normalization: map [input_min, input_max] -> [-1, 1]
    # For normal sources (Twitter, Reddit, etc.): low -> -1, high -> +1
    # For inverted sources (VIX, PCR): low -> +1, high -> -1
    input_range = scaling.input_max - scaling.input_min
    if input_range == 0:
        raise ValueError(f"Invalid scaling range for {source}: min == max")

    # Standard normalization: 2 * (value - min) / range - 1
    normalized = 2.0 * (value - scaling.input_min) / input_range - 1.0

    # Invert for sources where low input = bullish (+1). A concave curve
    # (exponent < 1) keeps the documented anchors (min -> +1, mid -> 0,
    # max -> -1) while making the high-fear end steeper than linear.
    if source in (SentimentSource.VIX, SentimentSource.PUT_CALL_RATIO):
        mid = (scaling.input_min + scaling.input_max) / 2.0
        t = (value - mid) / (input_range / 2.0)
        normalized = -(abs(t) ** 0.5) if t >= 0 else (abs(t) ** 0.5)

    if clamp:
        normalized = max(-1.0, min(1.0, normalized))

    return normalized


def normalize_sentiment_batch(
    values: list[float],
    source: SentimentSource,
    clamp: bool = True,
) -> list[float]:
    """
    Normalize a batch of sentiment values from the same source.

    Args:
        values: List of raw sentiment values.
        source: The source of all values.
        clamp: Whether to clamp output to [-1, 1].

    Returns:
        List of normalized sentiment values.
    """
    return [normalize_sentiment(v, source, clamp) for v in values]


@dataclass
class NormalizedSentiment:
    """Container for normalized sentiment with metadata."""

    value: float  # In [-1, 1]
    source: SentimentSource
    raw_value: float
    confidence: float  # 0-1, source-specific confidence
    timestamp: float  # Unix timestamp

    def __post_init__(self):
        if not -1.0 <= self.value <= 1.0:
            raise ValueError(f"Normalized value must be in [-1, 1], got {self.value}")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError(f"Confidence must be in [0, 1], got {self.confidence}")


class SentimentNormalizer:
    """
    Multi-source sentiment normalizer with weighted aggregation.

    Invariant: Identical inputs in different units normalize to the same value.
    """

    def __init__(self, default_confidence: float = 0.5):
        self.default_confidence = default_confidence

    def normalize(
        self,
        value: float,
        source: SentimentSource,
        confidence: Optional[float] = None,
        timestamp: Optional[float] = None,
    ) -> NormalizedSentiment:
        """
        Normalize a single sentiment value.

        Args:
            value: Raw sentiment value.
            source: Source of the value.
            confidence: Source-specific confidence (0-1). Defaults to default_confidence.
            timestamp: Unix timestamp. Defaults to current time.

        Returns:
            NormalizedSentiment with value in [-1, 1].
        """
        import time

        normalized_value = normalize_sentiment(value, source)
        return NormalizedSentiment(
            value=normalized_value,
            source=source,
            raw_value=value,
            confidence=confidence if confidence is not None else self.default_confidence,
            timestamp=timestamp if timestamp is not None else time.time(),
        )

    def aggregate(
        self,
        sentiments: list[NormalizedSentiment],
        method: str = "weighted_average",
    ) -> float:
        """
        Aggregate multiple normalized sentiments into a single score.

        Args:
            sentiments: List of NormalizedSentiment objects.
            method: Aggregation method ("weighted_average", "median", "majority").

        Returns:
            Aggregated sentiment in [-1, 1].
        """
        if method not in ("weighted_average", "median", "majority"):
            raise ValueError(f"Unknown aggregation method: {method}")

        if not sentiments:
            return 0.0

        if method == "weighted_average":
            total_weight = sum(s.confidence for s in sentiments)
            if total_weight == 0:
                return 0.0
            return sum(s.value * s.confidence for s in sentiments) / total_weight

        elif method == "median":
            sorted_values = sorted(s.value for s in sentiments)
            n = len(sorted_values)
            if n % 2 == 0:
                return (sorted_values[n // 2 - 1] + sorted_values[n // 2]) / 2
            return sorted_values[n // 2]

        elif method == "majority":
            # Count bullish (>0.1), bearish (<-0.1), neutral
            bullish = sum(1 for s in sentiments if s.value > 0.1)
            bearish = sum(1 for s in sentiments if s.value < -0.1)
            if bullish > bearish:
                return 0.5
            elif bearish > bullish:
                return -0.5
            return 0.0

        else:
            raise ValueError(f"Unknown aggregation method: {method}")


def get_source_scaling(source: SentimentSource) -> SourceScaling:
    """Get the documented scaling for a source."""
    scaling = SOURCE_SCALINGS.get(source)
    if scaling is None:
        raise ValueError(f"Unknown sentiment source: {source}")
    return scaling


def list_supported_sources() -> list[SentimentSource]:
    """List all supported sentiment sources."""
    return list(SentimentSource)