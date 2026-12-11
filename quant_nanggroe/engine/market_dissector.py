"""Market Dissector Engine for QNA.

Deep market structure analysis, order flow forensics,
microstructure dissection, and liquidity analysis.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np


@dataclass
class MarketStructure:
    regime: str = "NEUTRAL"
    trend_strength: float = 0.5
    liquidity_depth: float = 0.5
    spread_quality: float = 0.5
    order_flow_imbalance: float = 0.0
    support_level: float = 0.0
    resistance_level: float = 0.0
    volatility_regime: str = "NORMAL"

class MarketDissector:
    """Complete market structure dissection engine."""
    
    def __init__(self):
        self.structure_history: list[MarketStructure] = []
        self.liquidity_map: dict[str, float] = {}
    
    def analyze_order_flow(self, bids: list[float], asks: list[float]) -> dict:
        """Analyze order flow imbalance."""
        bid_depth = sum(bids) if bids else 0
        ask_depth = sum(asks) if asks else 0
        total = bid_depth + ask_depth
        imbalance = (bid_depth - ask_depth) / max(total, 1)
        return {
            "bid_depth": bid_depth,
            "ask_depth": ask_depth,
            "imbalance": round(imbalance, 4),
            "direction": "BULLISH" if imbalance > 0.1 else "BEARISH" if imbalance < -0.1 else "NEUTRAL"
        }
    
    def identify_regime(self, prices: list[float], volatility: float) -> str:
        """Identify market regime."""
        if len(prices) < 2:
            return "UNKNOWN"
        trend = (prices[-1] - prices[0]) / prices[0]
        if volatility > 0.03:
            if trend > 0.02:
                return "STRONG_TREND_UP"
            elif trend < -0.02:
                return "STRONG_TREND_DOWN"
            else:
                return "HIGH_VOLATILITY_RANGE"
        elif volatility > 0.015:
            if trend > 0.01:
                return "MODERATE_TREND_UP"
            elif trend < -0.01:
                return "MODERATE_TREND_DOWN"
            else:
                return "MODERATE_VOLATILITY_RANGE"
        else:
            if abs(trend) < 0.005:
                return "LOW_VOLATILITY_CONSOLIDATION"
            else:
                return "LOW_VOLATILITY_TREND"
    
    def find_support_resistance(self, prices: list[float], window: int = 20) -> dict:
        """Find support and resistance levels."""
        if len(prices) < window:
            return {"support": 0, "resistance": 0}
        recent = prices[-window:]
        support = min(recent)
        resistance = max(recent)
        return {
            "support": round(support, 4),
            "resistance": round(resistance, 4),
            "range": round(resistance - support, 4)
        }
    
    def dissect_microstructure(self, market_data: dict) -> MarketStructure:
        """Full market microstructure dissection."""
        prices = market_data.get("prices", [])
        volatility = market_data.get("volatility", 0.01)
        bids = market_data.get("bids", [])
        asks = market_data.get("asks", [])
        
        # Order flow analysis
        flow = self.analyze_order_flow(bids, asks)
        
        # Regime identification
        regime = self.identify_regime(prices, volatility)
        
        # Support/Resistance
        sr = self.find_support_resistance(prices)
        
        # Volatility regime
        if volatility < 0.01:
            vol_regime = "LOW"
        elif volatility < 0.02:
            vol_regime = "MODERATE"
        else:
            vol_regime = "HIGH"
        
        structure = MarketStructure(
            regime=regime,
            trend_strength=abs(flow["imbalance"]),
            liquidity_depth=(flow["bid_depth"] + flow["ask_depth"]) / max(market_data.get("total_volume", 1), 1),
            spread_quality=1 - (market_data.get("spread", 0) / market_data.get("mid_price", 1)),
            order_flow_imbalance=flow["imbalance"],
            support_level=sr["support"],
            resistance_level=sr["resistance"],
            volatility_regime=vol_regime
        )
        
        self.structure_history.append(structure)
        return structure
    
    def get_structure_report(self) -> dict:
        """Get market structure summary."""
        if not self.structure_history:
            return {"status": "NO_DATA"}
        latest = self.structure_history[-1]
        return {
            "current_regime": latest.regime,
            "trend_strength": latest.trend_strength,
            "liquidity_depth": latest.liquidity_depth,
            "spread_quality": latest.spread_quality,
            "order_flow_direction": "BULLISH" if latest.order_flow_imbalance > 0 else "BEARISH",
            "support": latest.support_level,
            "resistance": latest.resistance_level,
            "volatility_regime": latest.volatility_regime,
            "analysis_depth": len(self.structure_history)
        }
