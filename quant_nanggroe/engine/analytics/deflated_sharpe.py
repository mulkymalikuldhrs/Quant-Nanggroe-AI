"""Deflated Sharpe Ratio (Bailey & Lopez de Prado, 2014) — T5 gate.

Answers: "given K strategy trials, is this Sharpe real or selection bias?"
DSR > 0.95 promotes a strategy to LIVE candidacy; anything below stays in
research. Pure stdlib (erf-based normal CDF, Acklam inverse CDF) — no scipy.

Reference: Bailey, D. & Lopez de Prado, M. (2014),
"The Deflated Sharpe Ratio: Correcting for Selection Bias, Backtest
Overfitting and Non-Normality", Journal of Portfolio Management.
"""

from __future__ import annotations

import math

_EULER_GAMMA = 0.5772156649015329


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _norm_ppf(p: float) -> float:
    """Acklam inverse-normal approximation (|err| < 1.2e-9)."""
    if not 0.0 < p < 1.0:
        raise ValueError(f"p must be in (0, 1), got {p}")
    a = (-3.969683028665376e01, 2.209460984245205e02, -2.759285104469687e02,
         1.383577518672690e02, -3.066479806614716e01, 2.506628277459239e00)
    b = (-5.447609879822406e01, 1.615858368580409e02, -1.556989798598866e02,
         6.680131188771972e01, -1.328068155288572e01)
    c = (-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e00,
         -2.549732539343734e00, 4.374664141464968e00, 2.938163982698783e00)
    d = (7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e00,
         3.754408661907416e00)
    plow, phigh = 0.02425, 1.0 - 0.02425
    if p < plow:
        q = math.sqrt(-2.0 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
               ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    if p > phigh:
        q = math.sqrt(-2.0 * math.log(1.0 - p))
        return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
                ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    q = p - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / \
           (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0)


def deflated_sharpe(
    sharpe: float,
    n_obs: int,
    n_trials: int,
    skew: float = 0.0,
    kurtosis: float = 3.0,
) -> float:
    """Deflated Sharpe Ratio in [0, 1]. Higher = less likely to be luck.

    Args:
        sharpe: observed (annualized) Sharpe ratio.
        n_obs: number of return observations.
        n_trials: number of strategy configurations tried (selection bias).
        skew: skewness of returns.
        kurtosis: kurtosis of returns (3.0 = normal).
    """
    if n_obs < 3:
        return 0.0
    if n_trials < 2:
        # Single trial: no selection bias exists, benchmark is zero.
        var_sr = (1.0 - skew * sharpe + (kurtosis - 1.0) / 4.0 * sharpe ** 2) / (n_obs - 1.0)
        if var_sr <= 0:
            return 0.0
        return _norm_cdf(sharpe / math.sqrt(var_sr))
    var_sr = (1.0 - skew * sharpe + (kurtosis - 1.0) / 4.0 * sharpe ** 2) / (n_obs - 1.0)
    if var_sr <= 0:
        return 0.0
    sd_sr = math.sqrt(var_sr)
    sr0 = sd_sr * (
        (1.0 - _EULER_GAMMA) * _norm_ppf(1.0 - 1.0 / n_trials)
        + _EULER_GAMMA * _norm_ppf(1.0 - 1.0 / (n_trials * math.e))
    )
    return _norm_cdf((sharpe - sr0) / sd_sr)


def dsr_gate(
    sharpe: float,
    n_obs: int,
    n_trials: int,
    skew: float = 0.0,
    kurtosis: float = 3.0,
    threshold: float = 0.95,
) -> tuple[bool, float]:
    """LIVE-promotion gate: (passes, dsr). DSR > threshold required."""
    dsr = deflated_sharpe(sharpe, n_obs, n_trials, skew, kurtosis)
    return dsr > threshold, dsr


__all__ = ["deflated_sharpe", "dsr_gate"]
