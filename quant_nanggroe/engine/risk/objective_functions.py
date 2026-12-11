"""Objective functions for portfolio optimization.

Provides callable objective functions over portfolio weights:
- Portfolio variance
- Negative Sharpe ratio (for minimization)
- L2 regularization
- Transaction cost penalty

Invariants:
- Variance is scale-quadratic in weights: var(c*w) = c^2 * var(w)
- Sharpe is invariant to positive scaling of excess return and volatility
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

import numpy as np
import pandas as pd


@dataclass
class ObjectiveResult:
    """Result of an objective function evaluation."""
    value: float
    info: dict


def portfolio_variance(weights: np.ndarray, cov_matrix: np.ndarray) -> float:
    """Portfolio variance: w' @ Σ @ w.
    
    Args:
        weights: Portfolio weights array (n_assets,)
        cov_matrix: Covariance matrix (n_assets, n_assets)
        
    Returns:
        Portfolio variance (scalar)
        
    Invariant: Scale-quadratic: variance(c * w) = c^2 * variance(w) for any c > 0
    """
    weights = np.asarray(weights, dtype=float)
    cov_matrix = np.asarray(cov_matrix, dtype=float)
    
    if weights.ndim != 1:
        raise ValueError("weights must be 1-dimensional")
    if cov_matrix.ndim != 2 or cov_matrix.shape[0] != cov_matrix.shape[1]:
        raise ValueError("cov_matrix must be square 2-dimensional")
    if weights.shape[0] != cov_matrix.shape[0]:
        raise ValueError("weights and cov_matrix dimension mismatch")
    
    return float(weights @ cov_matrix @ weights)


def negative_sharpe_ratio(
    weights: np.ndarray,
    expected_returns: np.ndarray,
    cov_matrix: np.ndarray,
    risk_free_rate: float = 0.0,
) -> float:
    """Negative Sharpe ratio (for minimization).
    
    Sharpe = (w' @ μ - rf) / sqrt(w' @ Σ @ w)
    Returns negative for use with minimizers.
    
    Args:
        weights: Portfolio weights
        expected_returns: Expected returns vector
        cov_matrix: Covariance matrix
        risk_free_rate: Risk-free rate
        
    Returns:
        Negative Sharpe ratio
        
    Invariant: Sharpe is invariant to positive scaling of (excess return, volatility)
    i.e., Sharpe(c * w) = Sharpe(w) for any c > 0 (when rf=0)
    """
    weights = np.asarray(weights, dtype=float)
    expected_returns = np.asarray(expected_returns, dtype=float)
    cov_matrix = np.asarray(cov_matrix, dtype=float)
    
    if weights.ndim != 1:
        raise ValueError("weights must be 1-dimensional")
    if expected_returns.shape != weights.shape:
        raise ValueError("expected_returns shape must match weights")
    if cov_matrix.ndim != 2 or cov_matrix.shape[0] != cov_matrix.shape[1]:
        raise ValueError("cov_matrix must be square 2-dimensional")
    if weights.shape[0] != cov_matrix.shape[0]:
        raise ValueError("weights and cov_matrix dimension mismatch")
    
    portfolio_return = weights @ expected_returns
    excess_return = portfolio_return - risk_free_rate
    portfolio_variance_val = weights @ cov_matrix @ weights
    
    if portfolio_variance_val <= 0:
        return -np.inf if excess_return > 0 else np.inf
    
    portfolio_vol = np.sqrt(portfolio_variance_val)
    sharpe = excess_return / portfolio_vol
    
    return -float(sharpe)


def l2_regularization(weights: np.ndarray, lambda_: float = 1.0) -> float:
    """L2 regularization penalty: λ * ||w||².
    
    Args:
        weights: Portfolio weights
        lambda_: Regularization strength (>= 0)
        
    Returns:
        L2 penalty value
    """
    weights = np.asarray(weights, dtype=float)
    lambda_ = float(lambda_)
    
    if lambda_ < 0:
        raise ValueError("lambda_ must be non-negative")
    
    return lambda_ * float(weights @ weights)


def transaction_cost_penalty(
    weights: np.ndarray,
    current_weights: Optional[np.ndarray] = None,
    cost_per_trade: float = 0.001,
    cost_model: str = "linear",
) -> float:
    """Transaction cost penalty for portfolio rebalancing.
    
    Args:
        weights: Target portfolio weights
        current_weights: Current portfolio weights (None = all zero)
        cost_per_trade: Cost per unit of weight change (e.g., 0.001 = 10 bps)
        cost_model: "linear" or "quadratic"
        
    Returns:
        Transaction cost penalty
    """
    weights = np.asarray(weights, dtype=float)
    
    if current_weights is None:
        current_weights = np.zeros_like(weights)
    else:
        current_weights = np.asarray(current_weights, dtype=float)
    
    if weights.shape != current_weights.shape:
        raise ValueError("weights and current_weights must have same shape")
    
    if cost_per_trade < 0:
        raise ValueError("cost_per_trade must be non-negative")
    
    weight_changes = np.abs(weights - current_weights)
    
    if cost_model == "linear":
        return float(cost_per_trade * weight_changes.sum())
    elif cost_model == "quadratic":
        return float(cost_per_trade * (weight_changes ** 2).sum())
    else:
        raise ValueError(f"Unknown cost_model: {cost_model}")


def composite_objective(
    weights: np.ndarray,
    expected_returns: np.ndarray,
    cov_matrix: np.ndarray,
    risk_free_rate: float = 0.0,
    lambda_l2: float = 0.0,
    current_weights: Optional[np.ndarray] = None,
    tc_cost: float = 0.0,
    tc_model: str = "linear",
) -> ObjectiveResult:
    """Composite objective: -Sharpe + λ*L2 + TC penalty.
    
    Args:
        weights: Portfolio weights
        expected_returns: Expected returns
        cov_matrix: Covariance matrix
        risk_free_rate: Risk-free rate
        lambda_l2: L2 regularization strength
        current_weights: Current weights for TC
        tc_cost: Transaction cost per trade
        tc_model: Transaction cost model
        
    Returns:
        ObjectiveResult with value and info dict
    """
    neg_sharpe = negative_sharpe_ratio(weights, expected_returns, cov_matrix, risk_free_rate)
    l2_pen = l2_regularization(weights, lambda_l2)
    tc_pen = transaction_cost_penalty(weights, current_weights, tc_cost, tc_model)
    
    total = neg_sharpe + l2_pen + tc_pen
    
    return ObjectiveResult(
        value=total,
        info={
            "neg_sharpe": neg_sharpe,
            "l2_penalty": l2_pen,
            "tc_penalty": tc_pen,
            "portfolio_return": float(weights @ expected_returns),
            "portfolio_variance": float(weights @ cov_matrix @ weights),
        }
    )


# Callable wrappers for use with optimizers
def make_variance_objective(cov_matrix: np.ndarray) -> Callable[[np.ndarray], float]:
    """Create a variance objective callable with fixed covariance."""
    cov = np.asarray(cov_matrix, dtype=float)
    return lambda w: portfolio_variance(w, cov)


def make_sharpe_objective(
    expected_returns: np.ndarray,
    cov_matrix: np.ndarray,
    risk_free_rate: float = 0.0,
) -> Callable[[np.ndarray], float]:
    """Create a negative Sharpe objective callable."""
    mu = np.asarray(expected_returns, dtype=float)
    cov = np.asarray(cov_matrix, dtype=float)
    rf = float(risk_free_rate)
    return lambda w: negative_sharpe_ratio(w, mu, cov, rf)


def make_l2_objective(lambda_: float = 1.0) -> Callable[[np.ndarray], float]:
    """Create an L2 regularization callable."""
    lam = float(lambda_)
    return lambda w: l2_regularization(w, lam)


def make_tc_objective(
    current_weights: np.ndarray,
    cost_per_trade: float = 0.001,
    cost_model: str = "linear",
) -> Callable[[np.ndarray], float]:
    """Create a transaction cost penalty callable."""
    cw = np.asarray(current_weights, dtype=float)
    cpt = float(cost_per_trade)
    return lambda w: transaction_cost_penalty(w, cw, cpt, cost_model)


__all__ = [
    "ObjectiveResult",
    "portfolio_variance",
    "negative_sharpe_ratio",
    "l2_regularization",
    "transaction_cost_penalty",
    "composite_objective",
    "make_variance_objective",
    "make_sharpe_objective",
    "make_l2_objective",
    "make_tc_objective",
]