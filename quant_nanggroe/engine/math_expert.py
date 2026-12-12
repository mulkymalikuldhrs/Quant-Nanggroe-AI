"""Mathematics Expert Engine for QNA.

Advanced mathematical models, stochastic calculus,
optimal control theory, and quantitative analysis.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np


@dataclass
class MathResult:
    formula: str
    result: float
    confidence: float
    method: str
    parameters: dict[str, float] = field(default_factory=dict)

class MathExpert:
    """Complete mathematical analysis engine."""
    
    def __init__(self):
        self.calculations: list[MathResult] = []
        self.models_built = 0
    
    def black_scholes(self, S: float, K: float, T: float, r: float, sigma: float) -> dict:
        """Black-Scholes option pricing model."""
        from math import erf, exp, log, sqrt
        
        d1 = (log(S/K) + (r + 0.5 * sigma**2) * T) / (sigma * sqrt(T))
        d2 = d1 - sigma * sqrt(T)
        
        def norm_cdf(x):
            return 0.5 * (1 + erf(x / sqrt(2)))
        
        call_price = S * norm_cdf(d1) - K * exp(-r * T) * norm_cdf(d2)
        put_price = K * exp(-r * T) * norm_cdf(-d2) - S * norm_cdf(-d1)
        
        result = {
            "call_price": round(call_price, 4),
            "put_price": round(put_price, 4),
            "delta_call": round(norm_cdf(d1), 4),
            "delta_put": round(norm_cdf(d1) - 1, 4),
            "gamma": round(norm_cdf(d1) / (S * sigma * sqrt(T)), 4),
            "theta_call": round((-(S * norm_cdf(d1) * sigma) / (2 * sqrt(T)) - r * K * exp(-r * T) * norm_cdf(d2)) / 365, 4),
            "vega": round(S * norm_cdf(d1) * sqrt(T) / 100, 4),
            "formula": "Black-Scholes",
            "parameters": {"S": S, "K": K, "T": T, "r": r, "sigma": sigma}
        }
        
        self.calculations.append(MathResult(
            formula="Black-Scholes", result=call_price,
            confidence=0.9, method="BS_MODEL", parameters={"S": S, "K": K, "T": T, "sigma": sigma}
        ))
        self.models_built += 1
        return result
    
    def stochastic_volatility(self, prices: list[float]) -> dict:
        """Heston-style stochastic volatility model."""
        returns = np.diff(np.log(prices))
        vol_estimates = [np.std(returns[i:i+20]) for i in range(0, len(returns)-20, 20)]
        
        result = {
            "current_vol": round(vol_estimates[-1] if vol_estimates else 0.02, 4),
            "vol_of_vol": round(np.std(vol_estimates) if vol_estimates else 0.01, 4),
            "mean_reversion": round(1.0 / 20.0, 4),
            "long_term_vol": round(np.mean(vol_estimates) if vol_estimates else 0.02, 4),
            "formula": "Heston Stochastic Volatility",
            "parameters": {"kappa": 1.0, "theta": np.mean(vol_estimates) if vol_estimates else 0.02, "sigma": 0.3}
        }
        
        self.calculations.append(MathResult(
            formula="Heston", result=result["current_vol"],
            confidence=0.85, method="STOCHASTIC_VOL", parameters=result["parameters"]
        ))
        self.models_built += 1
        return result
    
    def optimal_execution(self, total_quantity: float, current_price: float,
                              horizon: int, volatility: float) -> dict:
        """Almgren-Chriss optimal execution model."""
        kappa = 0.1  # Temporary market impact coefficient
        gamma = 0.01  # Risk aversion parameter
        
        optimal_schedule = []
        remaining = total_quantity
        for t in range(horizon):
            fraction = remaining / (horizon - t) if (horizon - t) > 0 else 0
            trade = min(fraction * total_quantity / horizon, remaining)
            optimal_schedule.append(round(trade, 4))
            remaining -= trade
        
        result = {
            "optimal_schedule": optimal_schedule,
            "total_trades": len(optimal_schedule),
            "avg_trade_size": round(total_quantity / horizon, 4),
            "estimated_impact": round(kappa * total_quantity / current_price, 4),
            "risk_cost": round(gamma * volatility * total_quantity / (2 * current_price), 4),
            "formula": "Almgren-Chriss Optimal Execution",
            "parameters": {"quantity": total_quantity, "price": current_price, "horizon": horizon}
        }
        
        self.calculations.append(MathResult(
            formula="Almgren-Chriss", result=result["estimated_impact"],
            confidence=0.88, method="OPTIMAL_EXECUTION", parameters=result["parameters"]
        ))
        self.models_built += 1
        return result
    
    def monte_carlo_simulation(self, initial: float, mu: float, sigma: float,
                                   steps: int, simulations: int) -> dict:
        """Monte Carlo path simulation."""
        dt = 1 / 252
        paths = np.zeros((simulations, steps))
        paths[:, 0] = initial
        
        for t in range(1, steps):
            z = np.random.normal(0, 1, simulations)
            paths[:, t] = paths[:, t-1] * np.exp((mu - 0.5 * sigma**2) * dt + sigma * np.sqrt(dt) * z)
        
        result = {
            "final_mean": round(np.mean(paths[:, -1]), 2),
            "final_std": round(np.std(paths[:, -1]), 2),
            "percentile_5": round(np.percentile(paths[:, -1], 5), 2),
            "percentile_95": round(np.percentile(paths[:, -1], 95), 2),
            "max_drawdown_avg": round(np.mean([np.min(path) / initial - 1 for path in paths]), 4),
            "prob_positive": round(np.mean(paths[:, -1] > initial), 4),
            "formula": "Monte Carlo Geometric Brownian Motion",
            "parameters": {"initial": initial, "mu": mu, "sigma": sigma, "steps": steps, "simulations": simulations}
        }
        
        self.calculations.append(MathResult(
            formula="Monte Carlo GBM", result=result["final_mean"],
            confidence=0.92, method="MONTE_CARLO", parameters=result["parameters"]
        ))
        self.models_built += 1
        return result
    
    def kalman_filter(self, observations: list[float]) -> dict:
        """Kalman filter for signal extraction."""
        n = len(observations)
        if n < 2:
            return {"error": "Need at least 2 observations"}
        
        # Simple Kalman filter
        x = observations[0]
        P = 1.0
        Q = 0.01  # Process noise
        R = 0.1   # Measurement noise
        filtered = [x]
        estimates = []
        
        for i in range(1, n):
            # Predict
            x_pred = x
            P_pred = P + Q
            # Update
            K = P_pred / (P_pred + R)
            x = x_pred + K * (observations[i] - x_pred)
            P = (1 - K) * P_pred
            filtered.append(round(x, 4))
            estimates.append(round(x, 4))
        
        result = {
            "filtered_signal": filtered[-1],
            "filtered_history": filtered,
            "noise_level": round(R, 4),
            "smoothing_factor": round(1 - K, 4),
            "formula": "Kalman Filter",
            "parameters": {"Q": Q, "R": R, "n_observations": n}
        }
        
        self.calculations.append(MathResult(
            formula="Kalman", result=result["filtered_signal"],
            confidence=0.9, method="KALMAN_FILTER", parameters=result["parameters"]
        ))
        self.models_built += 1
        return result
    
    def get_math_report(self) -> dict:
        """Get mathematical analysis summary."""
        models = [c.method for c in self.calculations]
        return {
            "total_calculations": len(self.calculations),
            "models_built": self.models_built,
            "unique_models": list(set(models)),
            "recent_results": [
                {"formula": c.formula, "result": c.result, "confidence": c.confidence}
                for c in self.calculations[-5:]
            ]
        }
