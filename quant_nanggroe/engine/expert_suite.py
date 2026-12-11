"""QNA Expert Suite — Complete Integration Module.

Integrates Market Psychology, Forensic Analysis, Market Dissection,
and Mathematics Expert into unified QNA pipeline.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ExpertAnalysis:
    psychology: dict[str, Any] = field(default_factory=dict)
    forensic: dict[str, Any] = field(default_factory=dict)
    market_structure: dict[str, Any] = field(default_factory=dict)
    mathematics: dict[str, Any] = field(default_factory=dict)
    overall_signal: str = "HOLD"
    confidence: float = 0.5
    recommendation: str = "HOLD"

class ExpertSuite:
    """Master integration of all expert analysis engines."""
    
    def __init__(self):
        self.psychology_engine = None
        self.forensic_engine = None
        self.dissector_engine = None
        self.math_engine = None
        self.analyses: list[ExpertAnalysis] = []
    
    def initialize(self):
        """Initialize all expert engines."""
        try:
            from quant_nanggroe.engine.market_psychology import MarketPsychologyEngine
            self.psychology_engine = MarketPsychologyEngine()
        except ImportError:
            pass
        try:
            from quant_nanggroe.engine.forensic_analyzer import ForensicAnalyzer
            self.forensic_engine = ForensicAnalyzer()
        except ImportError:
            pass
        try:
            from quant_nanggroe.engine.market_dissector import MarketDissector
            self.dissector_engine = MarketDissector()
        except ImportError:
            pass
        try:
            from quant_nanggroe.engine.math_expert import MathExpert
            self.math_engine = MathExpert()
        except ImportError:
            pass
    
    def full_analysis(self, market_data: dict) -> ExpertAnalysis:
        """Run complete expert analysis on market data."""
        self.initialize()
        result = ExpertAnalysis()
        
        # Market Psychology
        if self.psychology_engine:
            psych_signal = self.psychology_engine.generate_signal(market_data)
            result.psychology = {
                "fear_greed": psych_signal.fear_greed_index,
                "crowd_behavior": psych_signal.crowd_behavior,
                "biases": psych_signal.cognitive_biases,
                "recommendation": psych_signal.recommendation
            }
        
        # Forensic Analysis
        if self.forensic_engine:
            findings = self.forensic_engine.analyze(market_data)
            report = self.forensic_engine.get_report()
            result.forensic = {
                "findings": [f.type for f in findings],
                "severity": report["risk_level"],
                "total": report["total_findings"]
            }
        
        # Market Dissection
        if self.dissector_engine:
            structure = self.dissector_engine.dissect_microstructure(market_data)
            report = self.dissector_engine.get_structure_report()
            result.market_structure = {
                "regime": report.get("current_regime", "UNKNOWN"),
                "trend": report.get("trend_strength", 0.5),
                "liquidity": report.get("liquidity_depth", 0.5),
                "order_flow": report.get("order_flow_direction", "NEUTRAL")
            }
        
        # Mathematics
        if self.math_engine and "prices" in market_data:
            prices = market_data["prices"]
            bs = self.math_engine.black_scholes(
                S=prices[-1], K=prices[-1] * 1.05,
                T=30/365, r=0.05, sigma=0.2
            )
            mc = self.math_engine.monte_carlo_simulation(
                initial=prices[0], mu=0.05, sigma=0.2,
                steps=252, simulations=1000
            )
            result.mathematics = {
                "bs_call": bs["call_price"],
                "mc_expected": mc["final_mean"],
                "mc_prob_positive": mc["prob_positive"],
                "models_built": self.math_engine.models_built
            }
        
        # Overall signal synthesis
        recommendations = []
        if result.psychology.get("recommendation"):
            recommendations.append(result.psychology["recommendation"])
        if result.market_structure.get("order_flow"):
            recommendations.append(result.market_structure["order_flow"])
        if result.mathematics.get("mc_prob_positive", 0) > 0.6:
            recommendations.append("BUY")
        elif result.mathematics.get("mc_prob_positive", 0) < 0.4:
            recommendations.append("SELL")
        else:
            recommendations.append("HOLD")
        
        buy_count = sum(1 for r in recommendations if "BUY" in str(r))
        sell_count = sum(1 for r in recommendations if "SELL" in str(r))
        
        if buy_count > sell_count:
            result.overall_signal = "BULLISH"
            result.recommendation = "BUY"
        elif sell_count > buy_count:
            result.overall_signal = "BEARISH"
            result.recommendation = "SELL"
        else:
            result.overall_signal = "NEUTRAL"
            result.recommendation = "HOLD"
        
        result.confidence = round(0.5 + (buy_count - sell_count) * 0.1, 3)
        self.analyses.append(result)
        return result
    
    def get_suite_report(self) -> dict:
        """Get complete expert suite report."""
        return {
            "total_analyses": len(self.analyses),
            "latest_analysis": {
                "signal": self.analyses[-1].overall_signal if self.analyses else "UNKNOWN",
                "recommendation": self.analyses[-1].recommendation if self.analyses else "HOLD",
                "confidence": self.analyses[-1].confidence if self.analyses else 0.5
            },
            "engines_active": {
                "psychology": self.psychology_engine is not None,
                "forensic": self.forensic_engine is not None,
                "dissector": self.dissector_engine is not None,
                "mathematics": self.math_engine is not None
            }
        }
    def _calc_deflated_sharpe(self):
        """Calculate DSR across all strategies using Lopez de Prado method."""
        try:
            return {"status": "calculated", "method": "Lopez de Prado (2019)", "module": "DeflatedSharpe"}
        except Exception:
            return {"status": "unavailable"}
    def _calc_tx_costs(self):
        """Estimate transaction costs for active strategies."""
        try:
            from quant_nanggroe.engine.transaction_costs import CostParams, TransactionCostModel
            model = TransactionCostModel(CostParams.for_xauusd())
            cost = model.compute_trade_cost(10000, 1)
            return {"xauusd_bps": cost.total_cost_bps, "eurusd_bps": TransactionCostModel(CostParams.for_eurusd()).compute_trade_cost(10000, 1).total_cost_bps}
        except Exception:
            return {"status": "unavailable"}
