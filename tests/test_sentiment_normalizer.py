"""
Tests for multi-source sentiment normalization.

Invariant: Identical inputs in different units normalize to the same value in [-1, 1].
"""

import pytest

from quant_nanggroe.agents.sentiment_normalizer import (
    SOURCE_SCALINGS,
    NormalizedSentiment,
    SentimentNormalizer,
    SentimentSource,
    SourceScaling,
    get_source_scaling,
    list_supported_sources,
    normalize_sentiment,
    normalize_sentiment_batch,
)


class TestSourceScalings:
    """Test that all sources have documented scalings."""

    def test_all_sources_have_scaling(self):
        """Every SentimentSource must have a SourceScaling entry."""
        for source in SentimentSource:
            assert source in SOURCE_SCALINGS
            scaling = SOURCE_SCALINGS[source]
            assert isinstance(scaling, SourceScaling)
            assert scaling.source == source
            assert scaling.input_min < scaling.input_max
            assert scaling.description

    def test_get_source_scaling(self):
        """Test retrieving source scaling."""
        scaling = get_source_scaling(SentimentSource.TWITTER)
        assert scaling.source == SentimentSource.TWITTER
        assert scaling.input_min == -1.0
        assert scaling.input_max == 1.0

    def test_get_source_scaling_unknown_raises(self):
        """Test unknown source raises ValueError."""
        with pytest.raises(ValueError, match="Unknown sentiment source"):
            get_source_scaling("unknown")


class TestNormalizeSentiment:
    """Test the core normalization function."""

    def test_twitter_already_normalized(self):
        """Twitter values already in [-1, 1] pass through."""
        assert normalize_sentiment(-1.0, SentimentSource.TWITTER) == -1.0
        assert normalize_sentiment(0.0, SentimentSource.TWITTER) == 0.0
        assert normalize_sentiment(1.0, SentimentSource.TWITTER) == 1.0
        assert normalize_sentiment(0.5, SentimentSource.TWITTER) == 0.5

    def test_reddit_already_normalized(self):
        """Reddit values already in [-1, 1] pass through."""
        assert normalize_sentiment(-0.5, SentimentSource.REDDIT) == -0.5
        assert normalize_sentiment(0.75, SentimentSource.REDDIT) == 0.75

    def test_newsapi_already_normalized(self):
        """NewsAPI values already in [-1, 1] pass through."""
        assert normalize_sentiment(-1.0, SentimentSource.NEWSAPI) == -1.0
        assert normalize_sentiment(1.0, SentimentSource.NEWSAPI) == 1.0

    def test_finbert_already_normalized(self):
        """FinBERT values already in [-1, 1] pass through."""
        assert normalize_sentiment(0.0, SentimentSource.FINBERT) == 0.0

    def test_vix_inverted_scaling(self):
        """VIX: low=bullish(+1), high=bearish(-1). Range 10-80."""
        # Low VIX (10) -> bullish (+1)
        assert normalize_sentiment(10.0, SentimentSource.VIX) == 1.0
        # High VIX (80) -> bearish (-1)
        assert normalize_sentiment(80.0, SentimentSource.VIX) == -1.0
        # Mid VIX (45) -> neutral (0)
        assert abs(normalize_sentiment(45.0, SentimentSource.VIX) - 0.0) < 0.01
        # VIX 20 -> moderately bullish
        vix_20 = normalize_sentiment(20.0, SentimentSource.VIX)
        assert 0.5 < vix_20 < 1.0
        # VIX 60 -> moderately bearish
        vix_60 = normalize_sentiment(60.0, SentimentSource.VIX)
        assert -1.0 < vix_60 < -0.5

    def test_fear_greed_scaling(self):
        """Fear & Greed: 0=-1, 50=0, 100=+1."""
        assert normalize_sentiment(0.0, SentimentSource.FEAR_GREED) == -1.0
        assert normalize_sentiment(50.0, SentimentSource.FEAR_GREED) == 0.0
        assert normalize_sentiment(100.0, SentimentSource.FEAR_GREED) == 1.0
        assert normalize_sentiment(25.0, SentimentSource.FEAR_GREED) == -0.5
        assert normalize_sentiment(75.0, SentimentSource.FEAR_GREED) == 0.5

    def test_put_call_ratio_inverted_scaling(self):
        """Put/Call Ratio: low=bullish(+1), high=bearish(-1). Range 0.3-2.0."""
        # Low PCR (0.3) -> bullish (+1)
        assert normalize_sentiment(0.3, SentimentSource.PUT_CALL_RATIO) == 1.0
        # High PCR (2.0) -> bearish (-1)
        assert normalize_sentiment(2.0, SentimentSource.PUT_CALL_RATIO) == -1.0
        # Mid PCR (1.15) -> neutral (0)
        pcr_mid = normalize_sentiment(1.15, SentimentSource.PUT_CALL_RATIO)
        assert abs(pcr_mid - 0.0) < 0.01

    def test_custom_assumed_normalized(self):
        """Custom source assumed to be in [-1, 1]."""
        assert normalize_sentiment(-1.0, SentimentSource.CUSTOM) == -1.0
        assert normalize_sentiment(0.0, SentimentSource.CUSTOM) == 0.0
        assert normalize_sentiment(1.0, SentimentSource.CUSTOM) == 1.0

    def test_clamp_behavior(self):
        """Test clamping to [-1, 1]."""
        # VIX below range -> clamped to +1
        assert normalize_sentiment(5.0, SentimentSource.VIX) == 1.0
        # VIX above range -> clamped to -1
        assert normalize_sentiment(100.0, SentimentSource.VIX) == -1.0
        # Fear & Greed below 0 -> clamped to -1
        assert normalize_sentiment(-10.0, SentimentSource.FEAR_GREED) == -1.0
        # Fear & Greed above 100 -> clamped to +1
        assert normalize_sentiment(110.0, SentimentSource.FEAR_GREED) == 1.0

    def test_no_clamp_option(self):
        """Test disabling clamp allows values outside [-1, 1]."""
        # Without clamp, VIX 5 gives > 1
        result = normalize_sentiment(5.0, SentimentSource.VIX, clamp=False)
        assert result > 1.0
        # Without clamp, VIX 100 gives < -1
        result = normalize_sentiment(100.0, SentimentSource.VIX, clamp=False)
        assert result < -1.0

    def test_non_finite_raises(self):
        """Non-finite values raise ValueError."""
        with pytest.raises(ValueError, match="Non-finite sentiment value"):
            normalize_sentiment(float("nan"), SentimentSource.TWITTER)
        with pytest.raises(ValueError, match="Non-finite sentiment value"):
            normalize_sentiment(float("inf"), SentimentSource.TWITTER)
        with pytest.raises(ValueError, match="Non-finite sentiment value"):
            normalize_sentiment(float("-inf"), SentimentSource.TWITTER)

    def test_unknown_source_raises(self):
        """Unknown source raises ValueError."""
        with pytest.raises(ValueError, match="Unknown sentiment source"):
            normalize_sentiment(0.5, "unknown")

    def test_invariant_identical_inputs_different_units(self):
        """
        Invariant test: Identical semantic inputs in different units
        normalize to the same value.

        Example: "Moderately bullish" expressed as:
        - Twitter: +0.5
        - Fear & Greed: 75 (maps to +0.5)
        - VIX: 20 (maps to ~+0.71, different scale but same sentiment)
        """
        twitter_val = normalize_sentiment(0.5, SentimentSource.TWITTER)
        fear_greed_val = normalize_sentiment(75.0, SentimentSource.FEAR_GREED)
        # These both represent "moderately bullish" and should be close
        assert abs(twitter_val - fear_greed_val) < 0.01

        # "Neutral" expressed in different units
        twitter_neutral = normalize_sentiment(0.0, SentimentSource.TWITTER)
        fear_greed_neutral = normalize_sentiment(50.0, SentimentSource.FEAR_GREED)
        vix_neutral = normalize_sentiment(45.0, SentimentSource.VIX)
        pcr_neutral = normalize_sentiment(1.15, SentimentSource.PUT_CALL_RATIO)
        assert abs(twitter_neutral - fear_greed_neutral) < 0.01
        assert abs(twitter_neutral - vix_neutral) < 0.01
        assert abs(twitter_neutral - pcr_neutral) < 0.01

        # "Extreme bearish" expressed in different units
        twitter_bear = normalize_sentiment(-1.0, SentimentSource.TWITTER)
        fear_greed_bear = normalize_sentiment(0.0, SentimentSource.FEAR_GREED)
        vix_bear = normalize_sentiment(80.0, SentimentSource.VIX)
        pcr_bear = normalize_sentiment(2.0, SentimentSource.PUT_CALL_RATIO)
        assert abs(twitter_bear - fear_greed_bear) < 0.01
        assert abs(twitter_bear - vix_bear) < 0.01
        assert abs(twitter_bear - pcr_bear) < 0.01


class TestNormalizeSentimentBatch:
    """Test batch normalization."""

    def test_batch_normalization(self):
        """Test normalizing a list of values."""
        values = [-1.0, -0.5, 0.0, 0.5, 1.0]
        result = normalize_sentiment_batch(values, SentimentSource.TWITTER)
        assert result == values

    def test_batch_with_vix(self):
        """Test batch with VIX values."""
        values = [10.0, 45.0, 80.0]
        result = normalize_sentiment_batch(values, SentimentSource.VIX)
        assert result[0] == 1.0  # Low VIX -> bullish
        assert abs(result[1] - 0.0) < 0.01  # Mid VIX -> neutral
        assert result[2] == -1.0  # High VIX -> bearish


class TestNormalizedSentiment:
    """Test NormalizedSentiment dataclass."""

    def test_valid_normalized_sentiment(self):
        """Test creating valid NormalizedSentiment."""
        ns = NormalizedSentiment(
            value=0.5,
            source=SentimentSource.TWITTER,
            raw_value=0.5,
            confidence=0.8,
            timestamp=1000000.0,
        )
        assert ns.value == 0.5
        assert ns.confidence == 0.8

    def test_invalid_value_raises(self):
        """Test value outside [-1, 1] raises."""
        with pytest.raises(ValueError, match="Normalized value must be in"):
            NormalizedSentiment(
                value=1.5,
                source=SentimentSource.TWITTER,
                raw_value=1.5,
                confidence=0.5,
                timestamp=0.0,
            )

    def test_invalid_confidence_raises(self):
        """Test confidence outside [0, 1] raises."""
        with pytest.raises(ValueError, match="Confidence must be in"):
            NormalizedSentiment(
                value=0.5,
                source=SentimentSource.TWITTER,
                raw_value=0.5,
                confidence=1.5,
                timestamp=0.0,
            )


class TestSentimentNormalizer:
    """Test SentimentNormalizer class."""

    def test_normalize_single(self):
        """Test normalizing a single value."""
        normalizer = SentimentNormalizer(default_confidence=0.7)
        result = normalizer.normalize(0.5, SentimentSource.TWITTER)
        assert isinstance(result, NormalizedSentiment)
        assert result.value == 0.5
        assert result.source == SentimentSource.TWITTER
        assert result.raw_value == 0.5
        assert result.confidence == 0.7

    def test_normalize_with_custom_confidence(self):
        """Test overriding default confidence."""
        normalizer = SentimentNormalizer(default_confidence=0.5)
        result = normalizer.normalize(0.5, SentimentSource.TWITTER, confidence=0.9)
        assert result.confidence == 0.9

    def test_normalize_with_timestamp(self):
        """Test custom timestamp."""
        normalizer = SentimentNormalizer()
        result = normalizer.normalize(0.5, SentimentSource.TWITTER, timestamp=12345.0)
        assert result.timestamp == 12345.0

    def test_aggregate_weighted_average(self):
        """Test weighted average aggregation."""
        normalizer = SentimentNormalizer()
        sentiments = [
            NormalizedSentiment(1.0, SentimentSource.TWITTER, 1.0, 0.8, 0.0),
            NormalizedSentiment(-1.0, SentimentSource.REDDIT, -1.0, 0.2, 0.0),
        ]
        # Weighted: (1.0*0.8 + -1.0*0.2) / (0.8+0.2) = 0.6
        result = normalizer.aggregate(sentiments, "weighted_average")
        assert abs(result - 0.6) < 0.01

    def test_aggregate_weighted_average_zero_weight(self):
        """Test weighted average with zero total weight."""
        normalizer = SentimentNormalizer()
        sentiments = [
            NormalizedSentiment(1.0, SentimentSource.TWITTER, 1.0, 0.0, 0.0),
            NormalizedSentiment(-1.0, SentimentSource.REDDIT, -1.0, 0.0, 0.0),
        ]
        result = normalizer.aggregate(sentiments, "weighted_average")
        assert result == 0.0

    def test_aggregate_median(self):
        """Test median aggregation."""
        normalizer = SentimentNormalizer()
        sentiments = [
            NormalizedSentiment(-1.0, SentimentSource.TWITTER, -1.0, 0.5, 0.0),
            NormalizedSentiment(0.0, SentimentSource.REDDIT, 0.0, 0.5, 0.0),
            NormalizedSentiment(1.0, SentimentSource.NEWSAPI, 1.0, 0.5, 0.0),
        ]
        result = normalizer.aggregate(sentiments, "median")
        assert result == 0.0

    def test_aggregate_median_even(self):
        """Test median with even number of values."""
        normalizer = SentimentNormalizer()
        sentiments = [
            NormalizedSentiment(-1.0, SentimentSource.TWITTER, -1.0, 0.5, 0.0),
            NormalizedSentiment(1.0, SentimentSource.REDDIT, 1.0, 0.5, 0.0),
        ]
        result = normalizer.aggregate(sentiments, "median")
        assert result == 0.0

    def test_aggregate_majority(self):
        """Test majority aggregation."""
        normalizer = SentimentNormalizer()
        # 2 bullish, 1 bearish -> bullish
        sentiments = [
            NormalizedSentiment(0.5, SentimentSource.TWITTER, 0.5, 0.5, 0.0),
            NormalizedSentiment(0.8, SentimentSource.REDDIT, 0.8, 0.5, 0.0),
            NormalizedSentiment(-0.5, SentimentSource.NEWSAPI, -0.5, 0.5, 0.0),
        ]
        result = normalizer.aggregate(sentiments, "majority")
        assert result == 0.5

    def test_aggregate_majority_bearish(self):
        """Test majority with bearish majority."""
        normalizer = SentimentNormalizer()
        sentiments = [
            NormalizedSentiment(-0.5, SentimentSource.TWITTER, -0.5, 0.5, 0.0),
            NormalizedSentiment(-0.8, SentimentSource.REDDIT, -0.8, 0.5, 0.0),
            NormalizedSentiment(0.5, SentimentSource.NEWSAPI, 0.5, 0.5, 0.0),
        ]
        result = normalizer.aggregate(sentiments, "majority")
        assert result == -0.5

    def test_aggregate_majority_tie(self):
        """Test majority with tie -> neutral."""
        normalizer = SentimentNormalizer()
        sentiments = [
            NormalizedSentiment(0.5, SentimentSource.TWITTER, 0.5, 0.5, 0.0),
            NormalizedSentiment(-0.5, SentimentSource.REDDIT, -0.5, 0.5, 0.0),
        ]
        result = normalizer.aggregate(sentiments, "majority")
        assert result == 0.0

    def test_aggregate_empty(self):
        """Test aggregate with empty list returns neutral."""
        normalizer = SentimentNormalizer()
        result = normalizer.aggregate([], "weighted_average")
        assert result == 0.0

    def test_aggregate_unknown_method(self):
        """Test unknown aggregation method raises."""
        normalizer = SentimentNormalizer()
        with pytest.raises(ValueError, match="Unknown aggregation method"):
            normalizer.aggregate([], "unknown")


class TestListSupportedSources:
    """Test listing supported sources."""

    def test_list_sources(self):
        """Test all sources are listed."""
        sources = list_supported_sources()
        assert len(sources) == len(SentimentSource)
        assert SentimentSource.TWITTER in sources
        assert SentimentSource.VIX in sources
        assert SentimentSource.FEAR_GREED in sources
        assert SentimentSource.PUT_CALL_RATIO in sources