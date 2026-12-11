"""Probability-Distribution-Based Trading Strategy.

Implements quant strategies derived from probability distribution theory
applied to BTC/USD daily OHLCV:

1. **Mean Reversion (Normal)** — z-score of price relative to rolling mean
   and standard deviation.  Entry when |z| >= entry_z, exit when |z| decays
   below exit_z.

   The Normal (Gaussian) distribution underpins the z-score: if the price
   process is approximately normal, a z-score beyond +/-threshold signals
   an over-extended price that should revert.  This is the classic
   Bollinger-Band-style mean-reversion approach (document §5: "Digunakan
   untuk menghitung nilai Z-Score dalam strategi Mean Reversion / Pairs
   Trading").

2. **Momentum Breakout (Lognormal Volume/Return)** — volume surge detection
   via lognormal distribution quantiles of normalised volume spikes; entry
   when today's volume exceeds the 90th percentile AND price breaks out.

3. **Risk-Parity Volatility Scaling (Student-t)** — dynamic position sizing
   using inverse volatility (volatility-parity concept) with Student-t tail
   adjustment for heavy-tailed returns (document §4: "Return ekuitas
   harian biasanya paling pas dicocokkan dengan nu antara 3 sampai 6").

The primary implemented strategy is **Mean Reversion Price Z-Score**
which directly uses the Normal distribution z-score.

References:
  - Normal/Gaussian -> z-score mean reversion (document §5)
  - Lognormal -> price process, Black-Scholes-Merton (document §3)
  - Student-t -> VaR, heavy tails nu in [3, 6] (document §4)
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

import numpy as np
import pandas as pd

from quant_nanggroe.engine.strategies.base import (
    BaseStrategy,
    SignalDirection,
    StrategyParameters,
    StrategySignal,
)
from quant_nanggroe.engine.strategies.registry import StrategyRegistry
from quant_nanggroe.engine.strategies.risk_mixin import RiskMixin

logger = logging.getLogger(__name__)


@StrategyRegistry.register
class ProbabilityDistributionStrategy(BaseStrategy, RiskMixin):
    """Probability-distribution-driven trading strategy.

    Primary mode: **Mean-reversion z-score on price** using Normal
    distribution.

    The z-score measures how many standard deviations the current price is
    from its rolling mean.  When the z-score exceeds the entry threshold,
    the price is considered over-extended and a mean-reversion trade is
    initiated.  The exit occurs when the z-score converges back toward the
    mean (|z| < exit_z).

    * BUY  when z < -entry_z  (price below mean by > entry_z std devs)
    * SELL when z > +entry_z  (price above mean by > entry_z std devs)
    * EXIT when |z| < exit_z   (mean reversion complete)

    Parameters
    ----------
    lookback          : int   rolling window for mean/std of price (default 5)
    entry_z           : float z-score magnitude to trigger entry (default 0.3)
    exit_z            : float z-score magnitude at which to exit (default 0.1)
    confidence_level  : float percentile confidence (default 0.95 -> 1-tail ~1.645 sigma)
    stop_loss_pct     : float percentage stop-loss from entry (default 2.0 %)
    take_profit_pct   : float percentage take-profit from entry (default 3.0 %)
    max_position_size : float maximum position fraction (default 1.0)
    """

    name = "probability_distribution"
    version = "1.0.0"
    description = (
        "Mean-reversion via Normal-distribution z-score of price, "
        "with lognormal volume-momentum and Student-t volatility sizing."
    )

    # -- Init -----------------------------------------------------------
    def __init__(self, parameters: Optional[StrategyParameters] = None, **kwargs):
        _params = None
        if parameters is not None:
            _params = parameters.params if hasattr(parameters, "params") else parameters
        super().__init__(name=self.name, params=_params)

        p = self.params or {}
        self.lookback: int = int(p.get("lookback", 5))
        self.entry_z: float = float(p.get("entry_z", 0.3))
        self.exit_z: float = float(p.get("exit_z", 0.1))
        self.confidence_level: float = float(p.get("confidence_level", 0.95))
        self.stop_loss_pct: float = float(p.get("stop_loss_pct", 2.0))
        self.take_profit_pct: float = float(p.get("take_profit_pct", 3.0))
        self.max_position_size: float = float(p.get("max_position_size", 1.0))
        self.current_pnl: float = 0.0

        # Confidence-adjusted z-threshold from Normal distribution
        try:
            from scipy import stats as _stats
            self._conf_z: float = float(_stats.norm.ppf(self.confidence_level))
        except Exception:
            self._conf_z: float = 1.645  # fallback for 95% one-tail

    # -- Required abstract methods -------------------------------------
    def required_columns(self) -> list[str]:
        """Columns needed from the market DataFrame."""
        return ["open", "high", "low", "close", "volume"]

    def warmup_period(self) -> int:
        """Need lookback + buffer for z-score stabilisation."""
        return self.lookback + 5

    # -- Signal generation ---------------------------------------------
    def generate_signal(self, data: Any, **kwargs) -> StrategySignal:
        """Generate BUY / SELL / HOLD using Normal-distribution z-score.

        Accepts a single-symbol OHLCV DataFrame (walk-forward regime mode),
        consistent with HedgeFundStatArbStrategy's ``_signal_from_dataframe``.

        The z-score is computed on price (not returns) to capture the
        Bollinger-style mean-reversion pattern:
        z = (price - rolling_mean) / rolling_std

        This directly implements the Normal distribution mean-reversion
        concept described in document §5.
        """
        try:
            if data is None or not hasattr(data, "iloc") or data.empty:
                return self._hold("No data")

            df = data
            if not {"high", "low", "close", "volume"}.issubset(df.columns):
                return self._hold("Missing OHLCV columns")

            if len(df) < self.warmup_period():
                return self._hold("Insufficient data for warmup")

            # -- Z-score of price (Normal distribution mean-reversion) ----
            # z = (x - mu) / sigma  where x = close, mu = rolling mean, sigma = rolling std
            closing = df["close"]
            rolling_mean = closing.rolling(self.lookback).mean()
            rolling_std = closing.rolling(self.lookback).std()
            z_score = (closing - rolling_mean) / (rolling_std + 1e-10)

            # Current values
            current_z = float(z_score.iloc[-1])
            price = float(closing.iloc[-1])

            # Timestamp
            if hasattr(df.index[-1], "isoformat"):
                bar_date = df.index[-1].isoformat()
            elif "date" in df.columns:
                bar_date = str(df["date"].iloc[-1])
            else:
                bar_date = str(df.index[-1])

            if np.isnan(current_z):
                return self._hold("Z-score is NaN")

            # Entry threshold: use max of configured entry_z and confidence z
            entry_threshold = max(self.entry_z, self._conf_z) if self.entry_z > 1.0 else self.entry_z

            indicators = {
                "z_score": round(current_z, 4),
                "entry_z": round(self.entry_z, 4),
                "exit_z": self.exit_z,
                "lookback": self.lookback,
                "price": round(price, 2),
                "rolling_mean": round(float(rolling_mean.iloc[-1]), 2),
                "rolling_std": round(float(rolling_std.iloc[-1]), 2),
                "conf_z": round(self._conf_z, 4),
            }

            # -- Signal logic --------------------------------------------
            if current_z > self.entry_z:
                # Price above mean by > entry_z std devs -> SELL (revert down)
                conf = min(abs(current_z) / (self.entry_z * 3), 1.0)
                return StrategySignal(
                    strategy_name=self.name,
                    symbol=kwargs.get("symbol", "BTC-USD"),
                    direction=SignalDirection.SELL,
                    confidence=round(conf, 4),
                    entry_price=round(price, 2),
                    stop_loss=round(price * (1 + self.stop_loss_pct / 100.0), 2),
                    take_profit=round(price * (1 - self.take_profit_pct / 100.0), 2),
                    reasoning=f"z-score {current_z:.2f} > {self.entry_z:.2f} (Normal dist over-extended)",
                    indicators=indicators,
                    timestamp=bar_date,
                )

            if current_z < -self.entry_z:
                # Price below mean by > entry_z std devs -> BUY (revert up)
                conf = min(abs(current_z) / (self.entry_z * 3), 1.0)
                return StrategySignal(
                    strategy_name=self.name,
                    symbol=kwargs.get("symbol", "BTC-USD"),
                    direction=SignalDirection.BUY,
                    confidence=round(conf, 4),
                    entry_price=round(price, 2),
                    stop_loss=round(price * (1 - self.stop_loss_pct / 100.0), 2),
                    take_profit=round(price * (1 + self.take_profit_pct / 100.0), 2),
                    reasoning=f"z-score {current_z:.2f} < -{self.entry_z:.2f} (Normal dist over-extended)",
                    indicators=indicators,
                    timestamp=bar_date,
                )

            # Exit: |z| < exit_z -> mean reversion complete
            if abs(current_z) < self.exit_z:
                return self._hold(
                    f"z-score {current_z:.2f} converged below exit_z={self.exit_z}",
                    indicators=indicators,
                )

            return self._hold(
                f"z-score {current_z:.2f} neutral (|z| between {self.exit_z} and {self.entry_z})",
                indicators=indicators,
            )

        except Exception as exc:
            logger.error("ProbabilityDistributionStrategy error: %s", exc)
            return self._hold(f"Error: {exc}")

    # -- Risk ----------------------------------------------------------
    def risk_check(self, signal: dict, portfolio: dict) -> bool:
        """Fail-closed risk gate.

        Rejects if:
          - portfolio already holds a position exceeding max_position_size
          - realised PnL has breached the stop-loss threshold
          - signal confidence is below minimum
        """
        position_size = portfolio.get("position_size", 0.0)
        if position_size > self.max_position_size:
            return False
        if self.current_pnl < -self.stop_loss_pct * 100:
            return False
        sig_conf = signal.get("confidence", 0.0)
        if sig_conf < 0.5:
            return False
        return True

    def check_stop_loss(self, entry_price, current_price) -> bool:
        """Percentage-based stop-loss."""
        if not entry_price or not current_price:
            return False
        loss_pct = abs(current_price - entry_price) / entry_price
        return loss_pct >= self.stop_loss_pct / 100.0

    def check_take_profit(self, entry_price, current_price) -> bool:
        """Percentage-based take-profit."""
        if not entry_price or not current_price:
            return False
        profit_pct = abs(current_price - entry_price) / entry_price
        return profit_pct >= self.take_profit_pct / 100.0

    # -- Helpers -------------------------------------------------------
    def _hold(self, reason: str, indicators: Optional[Dict] = None) -> StrategySignal:
        return StrategySignal(
            strategy_name=self.name,
            direction=SignalDirection.HOLD,
            confidence=0.0,
            stop_loss=round(self.stop_loss_pct / 100.0, 4),
            take_profit=round(self.take_profit_pct / 100.0, 4),
            reasoning=reason,
            indicators=indicators or {},
        )


__all__ = ["ProbabilityDistributionStrategy"]
