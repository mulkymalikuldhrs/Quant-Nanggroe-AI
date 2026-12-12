"""Result-with-info wrappers and aggregate risk composition.

Provides a small Result value object carrying value plus info mapping,
and aggregate_risk that composes per-position risks using max of
component VaR-style contributions (conservative rule).

Invariants:
- Result is immutable-ish (value + info)
- aggregate_risk uses max, not sum, for conservative VaR aggregation
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Mapping, Optional

import numpy as np


@dataclass(frozen=True)
class Result:
    """Immutable result container with value and info mapping.
    
    Attributes:
        value: The primary result value (float, array, etc.)
        info: Additional diagnostic information as a mapping
    """
    value: Any
    info: Mapping[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        # Ensure info is a mapping
        if not isinstance(self.info, Mapping):
            object.__setattr__(self, 'info', dict(self.info) if self.info else {})
    
    def __iter__(self):
        """Allow unpacking: value, info = result."""
        return iter((self.value, self.info))
    
    def __getitem__(self, key: str) -> Any:
        """Allow result['key'] access to info."""
        return self.info[key]
    
    def get(self, key: str, default: Any = None) -> Any:
        """Safe access to info with default."""
        return self.info.get(key, default)
    
    def with_info(self, **kwargs) -> 'Result':
        """Return new Result with additional info merged."""
        new_info = {**self.info, **kwargs}
        return Result(self.value, new_info)
    
    def map(self, func: Callable[[Any], Any]) -> 'Result':
        """Apply function to value, preserving info."""
        return Result(func(self.value), self.info)


def aggregate_risk(
    position_risks: Iterable[float],
    method: str = "max",
    weights: Optional[Iterable[float]] = None,
) -> Result:
    """Aggregate per-position risks into a single portfolio risk number.
    
    Conservative rule: uses max of component VaR-style contributions,
    not the sum. This is because VaR is not subadditive in general,
    and using max provides a conservative (safe) bound.
    
    Args:
        position_risks: Iterable of per-position risk contributions (e.g., VaR)
        method: Aggregation method ("max", "sum", "weighted_sum", "rms")
        weights: Optional weights for weighted_sum method
        
    Returns:
        Result with aggregated risk value and info dict containing:
        - method: method used
        - n_positions: number of positions
        - components: list of input risks
        - warning: if method is not conservative
        
    Invariant: For method="max", result >= any individual component.
    """
    risks = list(position_risks)
    
    if not risks:
        return Result(0.0, {"method": method, "n_positions": 0, "components": [], "warning": "empty input"})
    
    n = len(risks)
    risks_arr = np.asarray(risks, dtype=float)
    
    info = {
        "method": method,
        "n_positions": n,
        "components": risks,
    }
    
    if method == "max":
        # Conservative: max of VaR contributions
        # VaR is not subadditive; max gives a safe upper bound
        value = float(np.max(risks_arr))
        info["conservative"] = True
        info["rationale"] = "VaR is not subadditive; max provides conservative bound"
    
    elif method == "sum":
        # Sum of contributions (NOT conservative for VaR)
        value = float(np.sum(risks_arr))
        info["conservative"] = False
        info["warning"] = "Sum aggregation is NOT conservative for VaR (violates subadditivity)"
        info["rationale"] = "Only use if components are known independent"
    
    elif method == "weighted_sum":
        if weights is None:
            raise ValueError("weights required for weighted_sum method")
        weights_arr = np.asarray(list(weights), dtype=float)
        if len(weights_arr) != n:
            raise ValueError("weights length must match position_risks length")
        value = float(np.sum(weights_arr * risks_arr))
        info["conservative"] = False
        info["warning"] = "Weighted sum is NOT conservative for VaR"
    
    elif method == "rms":
        # Root mean square (assumes independence)
        value = float(np.sqrt(np.mean(risks_arr ** 2)))
        info["conservative"] = False
        info["warning"] = "RMS assumes independence; not conservative for correlated risks"
    
    else:
        raise ValueError(f"Unknown method: {method}")
    
    return Result(value, info)


def aggregate_var_contributions(
    position_vars: Iterable[float],
    correlation_matrix: Optional[np.ndarray] = None,
) -> Result:
    """Aggregate position VaR contributions with optional correlation adjustment.
    
    If correlation matrix provided, computes portfolio VaR = sqrt(w' @ Σ @ w)
    where w are the position VaR contributions. This is the proper way
    to aggregate VaR when correlations are known.
    
    Args:
        position_vars: Per-position VaR contributions
        correlation_matrix: Correlation matrix of positions (n x n)
        
    Returns:
        Result with portfolio VaR and info
    """
    vars_list = list(position_vars)
    if not vars_list:
        return Result(0.0, {"method": "var", "n_positions": 0})
    
    n = len(vars_list)
    w = np.asarray(vars_list, dtype=float)
    
    if correlation_matrix is None:
        # Conservative: assume perfect correlation -> sum
        value = float(np.sum(w))
        return Result(
            value,
            {
                "method": "var_perfect_correlation",
                "n_positions": n,
                "components": vars_list,
                "conservative": True,
                "rationale": "Assumed perfect correlation (sum) for conservatism",
            }
        )
    
    corr = np.asarray(correlation_matrix, dtype=float)
    if corr.shape != (n, n):
        raise ValueError(f"Correlation matrix must be {n}x{n}")
    
    # Portfolio VaR with correlations: sqrt(w' @ corr @ w)
    # Note: this assumes position_vars are already scaled by position sizes
    portfolio_var = float(np.sqrt(w @ corr @ w))
    
    return Result(
        portfolio_var,
        {
            "method": "var_with_correlation",
            "n_positions": n,
            "components": vars_list,
            "conservative": False,
            "rationale": "Proper VaR aggregation with correlation matrix",
        }
    )


def combine_results(results: Iterable[Result], aggregator: Callable[[list], float]) -> Result:
    """Combine multiple Results into one using an aggregator function.
    
    Args:
        results: Iterable of Result objects
        aggregator: Function taking list of values -> aggregated value
        
    Returns:
        Combined Result with aggregated value and merged info
    """
    results_list = list(results)
    if not results_list:
        return Result(0.0, {"method": "combine", "n_results": 0})
    
    values = [r.value for r in results_list]
    aggregated_value = aggregator(values)
    
    # Merge info
    merged_info = {
        "method": "combine",
        "n_results": len(results_list),
        "component_values": values,
    }
    for i, r in enumerate(results_list):
        for k, v in r.info.items():
            merged_info[f"result_{i}_{k}"] = v
    
    return Result(aggregated_value, merged_info)


__all__ = [
    "Result",
    "aggregate_risk",
    "aggregate_var_contributions",
    "combine_results",
]