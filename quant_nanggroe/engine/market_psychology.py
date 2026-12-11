"""Market Psychology & Behavioral Finance Engine for QNA.

Analyzes market sentiment, fear/greed, crowd behavior,
cognitive biases, and psychological patterns.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np


@dataclass
class PsychologySignal:
    fear_greed_index: float = 50.0
    sentiment_score: float = 0.0
    crowd_behavior: str = "neutral"
    cognitive_biases: list[str] = field(default_factory=list)
    confidence: float = 0.5
    recommendation: str = "HOLD"
    timestamp: str = ""

class MarketPsychologyEngine:
    """Complete market psychology analysis engine."""
    
    def __init__(self):
        self.fear_greed_history: list[float] = []
        self.sentiment_history: list[float] = []
        self.bias_log: list[str] = []
    
    def calculate_fear_greed(self, volatility: float, volume_ratio: float,
                              price_change: float, social_sentiment: float) -> float:
        """Calculate Fear & Greed Index (0-100)."""
        volatility_score = min(volatility / 0.02 * 20, 100)
        volume_score = min(volume_ratio / 2.0 * 20, 100)
        price_score = min(max(price_change, -0.1) / 0.1 * 50 + 50, 100)
        social_score = social_sentiment * 100
        
        index = (volatility_score * 0.25 + volume_score * 0.25 +
                 price_score * 0.25 + social_score * 0.25)
        return round(max(0, min(100, index)), 1)
    
    def detect_cognitive_biases(self, data: dict) -> list[str]:
        """Detect cognitive biases in market behavior."""
        biases = []
        if data.get("momentum_extreme", 0) > 0.9:
            biases.append("HERDING_BEHAVIOR")
        if data.get("loss_aversion", 0) > 0.8:
            biases.append("LOSS_AVERSION")
        if data.get("overconfidence", 0) > 0.85:
            biases.append("OVERCONFIDENCE_BIAS")
        if data.get("anchoring", 0) > 0.7:
            biases.append("ANCHORING_BIAS")
        if data.get("disposition_effect", 0) > 0.75:
            biases.append("DISPOSITION_EFFECT")
        if data.get("confirmation_bias", 0) > 0.7:
            biases.append("CONFIRMATION_BIAS")
        if data.get("recency_bias", 0) > 0.7:
            biases.append("RECENCY_BIAS")
        if data.get("fomo_score", 0) > 0.8:
            biases.append("FOMO_PANIC")
        return biases
    
    def analyze_crowd_behavior(self, order_flow: dict) -> str:
        """Analyze crowd behavior patterns."""
        buy_ratio = order_flow.get("buy_volume", 0) / max(order_flow.get("total_volume", 1), 1)
        if buy_ratio > 0.8:
            return "EXTREME_GREED"
        elif buy_ratio > 0.7:
            return "GREED"
        elif buy_ratio > 0.6:
            return "CAUTIOUSLY_BULLISH"
        elif buy_ratio > 0.4:
            return "NEUTRAL"
        elif buy_ratio > 0.3:
            return "CAUTIOUSLY_BEARISH"
        elif buy_ratio > 0.2:
            return "FEAR"
        else:
            return "EXTREME_FEAR"
    
    def generate_signal(self, market_data: dict) -> PsychologySignal:
        """Generate comprehensive psychology signal."""
        fg = self.calculate_fear_greed(
            market_data.get("volatility", 0.015),
            market_data.get("volume_ratio", 1.5),
            market_data.get("price_change", 0.02),
            market_data.get("social_sentiment", 0.6)
        )
        biases = self.detect_cognitive_biases(market_data)
        crowd = self.analyze_crowd_behavior(market_data.get("order_flow", {}))
        
        self.fear_greed_history.append(fg)
        self.bias_log.extend(biases)
        
        if fg < 25:
            recommendation = "STRONG_BUY"
        elif fg < 40:
            recommendation = "BUY"
        elif fg < 60:
            recommendation = "HOLD"
        elif fg < 75:
            recommendation = "SELL"
        else:
            recommendation = "STRONG_SELL"
        
        return PsychologySignal(
            fear_greed_index=fg,
            sentiment_score=market_data.get("social_sentiment", 0.5),
            crowd_behavior=crowd,
            cognitive_biases=biases,
            confidence=round(0.5 + fg / 200, 3),
            recommendation=recommendation
        )
    
    def get_psychology_profile(self) -> dict:
        """Get complete psychology profile."""
        avg_fg = np.mean(self.fear_greed_history[-10:]) if self.fear_greed_history else 50.0
        return {
            "avg_fear_greed": round(avg_fg, 1),
            "current_fear_greed": round(self.fear_greed_history[-1], 1) if self.fear_greed_history else 50.0,
            "total_biases_detected": len(self.bias_log),
            "unique_biases": list(set(self.bias_log)),
            "market_regime": "FEAR" if avg_fg < 30 else "GREED" if avg_fg > 70 else "NEUTRAL",
            "signal_strength": "STRONG" if abs(avg_fg - 50) > 20 else "MODERATE"
        }
