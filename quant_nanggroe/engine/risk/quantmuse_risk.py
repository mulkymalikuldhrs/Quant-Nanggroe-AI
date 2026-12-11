"""QuantMuse risk metrics adapter for QNA.

Computes VaR/CVaR/drawdown with optional QuantMuse delegation.
If QuantMuse is unavailable, uses pure-Python implementations.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from quant_nanggroe.engine.risk.manager import RiskManager


class QuantMuseRiskError(Exception):
    """Raised when QuantMuse risk calculation cannot proceed."""


class QuantMuseRiskAdapter:
    """QuantMuse-style risk metrics with fail-closed fallback."""

    @staticmethod
    def compute_var(returns: pd.Series, horizon: int = 1, confidence: float = 0.95) -> float:
        """Compute Value-at-Risk from return series."""
        try:
            import quantmuse  # noqa: F401 - optional dependency gate
        except Exception:
            return QuantMuseRiskAdapter._var_fallback(returns, horizon, confidence)

        try:
            from quantmuse.backend.src.risk_manager import compute_var as qm_var
            return float(qm_var(returns, horizon=horizon, confidence=confidence))
        except Exception:
            return QuantMuseRiskAdapter._var_fallback(returns, horizon, confidence)

    @staticmethod
    def compute_cvar(returns: pd.Series, horizon: int = 1, confidence: float = 0.95) -> float:
        """Compute Conditional VaR (expected shortfall)."""
        try:
            import quantmuse  # noqa: F401 - optional dependency gate
        except Exception:
            return QuantMuseRiskAdapter._cvar_fallback(returns, horizon, confidence)

        try:
            from quantmuse.backend.src.risk_manager import compute_cvar as qm_cvar
            return float(qm_cvar(returns, horizon=horizon, confidence=confidence))
        except Exception:
            return QuantMuseRiskAdapter._cvar_fallback(returns, horizon, confidence)

    @staticmethod
    def compute_drawdown(equity_curve: pd.Series) -> float:
        """Compute maximum drawdown from equity curve."""
        try:
            import quantmuse  # noqa: F401 - optional dependency gate
        except Exception:
            return QuantMuseRiskAdapter._drawdown_fallback(equity_curve)

        try:
            from quantmuse.backend.src.risk_manager import compute_drawdown as qm_dd
            return float(qm_dd(equity_curve))
        except Exception:
            return QuantMuseRiskAdapter._drawdown_fallback(equity_curve)

    @staticmethod
    def check(symbol: str, position: Any, snapshot: Any) -> Any:
        """Run risk check compatible with QNA RiskManager path.

        Returns a RiskDecision-like object or raises on breach.
        """
        try:
            returns = getattr(snapshot, "returns", None)
            equity = getattr(snapshot, "equity_curve", None)

            var = QuantMuseRiskAdapter.compute_var(returns) if returns is not None else 0.0
            cvar = QuantMuseRiskAdapter.compute_cvar(returns) if returns is not None else 0.0
            dd = QuantMuseRiskAdapter.compute_drawdown(equity) if equity is not None else 0.0

            risk_manager = RiskManager()
            return risk_manager.check(
                symbol=symbol,
                position=position,
                var=var,
                cvar=cvar,
                drawdown=dd,
            )
        except Exception as exc:
            raise QuantMuseRiskError(f"Risk check failed: {exc}") from exc

    @staticmethod
    def _var_fallback(returns: pd.Series, horizon: int = 1, confidence: float = 0.95) -> float:
        clean = pd.Series(returns).dropna()
        if clean.empty:
            return 0.0
        return float(np.percentile(clean, (1 - confidence) * 100) * np.sqrt(horizon))

    @staticmethod
    def _cvar_fallback(returns: pd.Series, horizon: int = 1, confidence: float = 0.95) -> float:
        clean = pd.Series(returns).dropna()
        if clean.empty:
            return 0.0
        var = QuantMuseRiskAdapter._var_fallback(clean, horizon, confidence)
        below = clean[clean <= var]
        return float(below.mean() * np.sqrt(horizon)) if not below.empty else float(var)

    @staticmethod
    def _drawdown_fallback(equity_curve: pd.Series) -> float:
        clean = pd.Series(equity_curve).dropna()
        if clean.empty:
            return 0.0
        roll_max = clean.cummax()
        drawdown = (clean - roll_max) / roll_max
        return float(drawdown.min())


__all__ = ["QuantMuseRiskAdapter", "QuantMuseRiskError"]
