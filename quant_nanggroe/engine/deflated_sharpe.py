"""Deflated Sharpe Ratio - Honest Performance Evaluation for QNA. Based on Lopez de Prado (2019). Corrects Sharpe for multiple testing and non-normality."""
from dataclasses import dataclass

import numpy as np
from scipy import stats


@dataclass
class DSRResult:
    raw_sharpe: float; deflated_sharpe: float; deflation_factor: float
    n_trials: int; skewness: float; excess_kurtosis: float
    is_significant: bool; confidence_level: float

class DeflatedSharpe:
    def __init__(self, returns, n_trials=1, risk_free_rate=0.0, annualization_factor=252):
        self.returns = np.asarray(returns); self.n_trials = max(n_trials, 1)
        self.rf = risk_free_rate; self.ann_factor = annualization_factor
    def calculate(self):
        ann = self.returns * self.ann_factor
        raw_sharpe = np.mean(ann) / (np.std(ann, ddof=1) + 1e-10)
        # Annualise: per-period Sharpe * sqrt(periods per year). Scaling the
        # returns by ann_factor cancels in mean/std, so the sqrt factor must be
        # applied explicitly; otherwise e_max (annualised units) is compared
        # against a per-period Sharpe and DSR can never be positive.
        raw_sharpe = raw_sharpe * np.sqrt(self.ann_factor)
        n = len(self.returns); skewness = stats.skew(self.returns); kurt = stats.kurtosis(self.returns)
        if self.n_trials > 1:
            e_max = np.sqrt(2 * np.log(self.n_trials))
            var_max = np.pi**2 / (6 * np.log(self.n_trials))
            cf = skewness/6*(raw_sharpe**2-1) + kurt/24*(raw_sharpe**3-3*raw_sharpe) - (2*kurt+skewness**2)/36*(2*raw_sharpe**3-5*raw_sharpe)
            adj = raw_sharpe + cf
            dsr = (adj - e_max) / np.sqrt(var_max + 1.0/n + 1e-10)
        else:
            dsr = raw_sharpe
        sig = dsr > 1.96
        return DSRResult(raw_sharpe=raw_sharpe, deflated_sharpe=dsr, deflation_factor=dsr/raw_sharpe if raw_sharpe>0 else 1.0, n_trials=self.n_trials, skewness=skewness, excess_kurtosis=kurt, is_significant=sig, confidence_level=0.95 if sig else 0.0)
