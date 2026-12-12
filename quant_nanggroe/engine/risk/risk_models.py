"""Risk models: covariance estimation with shrinkage and PSD repair.

Provides Ledoit-Wolf style shrinkage estimation and eigenvalue clipping
to ensure positive semi-definite covariance matrices.

Invariants:
- Output matrix is symmetric PSD (min eigenvalue >= -1e-10)
- Shrinks toward sample covariance as shrinkage coefficient -> 0
"""

from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd


def sample_covariance(returns: pd.DataFrame) -> pd.DataFrame:
    """Compute sample covariance matrix from returns panel.
    
    Args:
        returns: DataFrame of returns (rows=time, cols=assets)
        
    Returns:
        Sample covariance matrix as DataFrame
    """
    if returns.empty:
        raise ValueError("Returns panel cannot be empty")
    if returns.shape[0] < 2:
        raise ValueError("Need at least 2 observations for covariance")
    
    # Center the data
    centered = returns - returns.mean()
    n = len(returns)
    cov = (centered.T @ centered) / (n - 1)
    
    # Ensure symmetry
    cov = (cov + cov.T) / 2
    
    return cov


def ledoit_wolf_shrinkage(
    returns: pd.DataFrame,
    shrinkage: Optional[float] = None,
    target: Optional[pd.DataFrame] = None,
) -> pd.DataFrame:
    """Ledoit-Wolf style covariance shrinkage estimator.
    
    Shrinks the sample covariance toward a target matrix (default: identity
    scaled by average variance). When shrinkage -> 0, approaches sample covariance.
    
    Args:
        returns: DataFrame of returns (rows=time, cols=assets)
        shrinkage: Shrinkage intensity in [0, 1]. If None, computes optimal.
        target: Target matrix to shrink toward. If None, uses scaled identity.
        
    Returns:
        Shrunk covariance matrix as DataFrame
        
    Invariant: Output is symmetric PSD (min eigenvalue >= -1e-10).
    """
    if returns.empty:
        raise ValueError("Returns panel cannot be empty")
    if returns.shape[0] < 2:
        raise ValueError("Need at least 2 observations for covariance")
    
    n, p = returns.shape
    sample_cov = sample_covariance(returns)
    
    # Default target: scaled identity (average variance on diagonal)
    if target is None:
        avg_var = np.trace(sample_cov.values) / p
        target_arr = np.eye(p) * avg_var
    else:
        # Use array arithmetic to avoid index alignment issues
        target_arr = np.asarray(target.values, dtype=float)
        # Symmetrize target
        target_arr = (target_arr + target_arr.T) / 2
    
    sample_arr = np.asarray(sample_cov.values, dtype=float)
    
    # Compute optimal shrinkage if not provided (simplified Ledoit-Wolf)
    if shrinkage is None:
        # Simplified: use formula based on ratio of dimensions
        # For proper Ledoit-Wolf, would need more complex estimation
        shrinkage = min(1.0, max(0.0, p / (n + p)))
    
    shrinkage = float(np.clip(shrinkage, 0.0, 1.0))
    
    # Shrink: (1 - shrinkage) * sample + shrinkage * target
    shrunk_arr = (1 - shrinkage) * sample_arr + shrinkage * target_arr
    
    # Ensure symmetry
    shrunk_arr = (shrunk_arr + shrunk_arr.T) / 2
    
    return pd.DataFrame(
        shrunk_arr,
        index=sample_cov.index,
        columns=sample_cov.columns,
    )


def psd_repair_eigenclip(
    cov_matrix: pd.DataFrame,
    min_eigenvalue: float = 1e-10,
) -> pd.DataFrame:
    """Repair covariance matrix to be PSD via eigenvalue clipping.
    
    Performs eigendecomposition, clips eigenvalues below min_eigenvalue,
    and reconstructs the matrix.
    
    Args:
        cov_matrix: Input covariance matrix (must be symmetric)
        min_eigenvalue: Minimum allowed eigenvalue (default 1e-10)
        
    Returns:
        Repaired PSD covariance matrix
        
    Invariant: Output is symmetric with min eigenvalue >= min_eigenvalue.
    """
    if not isinstance(cov_matrix, pd.DataFrame):
        raise TypeError("Input must be a pandas DataFrame")
    
    # Ensure symmetry and get writeable C-contiguous array
    # Use .values for array arithmetic to avoid index alignment issues
    arr = np.asarray(cov_matrix.values, dtype=float, order='C')
    arr = (arr + arr.T) / 2  # Symmetrize
    # eigh may need writeable array; ensure copy if not writeable
    if not arr.flags.writeable:
        arr = arr.copy()
    
    # Eigendecomposition
    eigenvals, eigenvecs = np.linalg.eigh(arr)
    
    # Clip eigenvalues
    eigenvals_clipped = np.maximum(eigenvals, min_eigenvalue)
    
    # Reconstruct
    repaired = eigenvecs @ np.diag(eigenvals_clipped) @ eigenvecs.T
    
    # Ensure symmetry (numerical)
    repaired = (repaired + repaired.T) / 2
    
    return pd.DataFrame(
        repaired,
        index=cov_matrix.index,
        columns=cov_matrix.columns,
    )


def cov_estimator(
    returns: pd.DataFrame,
    method: str = "ledoit_wolf",
    shrinkage: Optional[float] = None,
    min_eigenvalue: float = 1e-10,
) -> pd.DataFrame:
    """Unified covariance estimation entry point.
    
    Args:
        returns: Returns panel DataFrame
        method: One of "sample", "ledoit_wolf", "ledoit_wolf_psd"
        shrinkage: Shrinkage parameter (for ledoit_wolf methods)
        min_eigenvalue: Minimum eigenvalue for PSD repair
        
    Returns:
        Estimated covariance matrix
    """
    if method == "sample":
        cov = sample_covariance(returns)
    elif method == "ledoit_wolf":
        cov = ledoit_wolf_shrinkage(returns, shrinkage=shrinkage)
    elif method == "ledoit_wolf_psd":
        cov = ledoit_wolf_shrinkage(returns, shrinkage=shrinkage)
        cov = psd_repair_eigenclip(cov, min_eigenvalue=min_eigenvalue)
    else:
        raise ValueError(f"Unknown method: {method}")
    
    return cov


__all__ = [
    "sample_covariance",
    "ledoit_wolf_shrinkage",
    "psd_repair_eigenclip",
    "cov_estimator",
]