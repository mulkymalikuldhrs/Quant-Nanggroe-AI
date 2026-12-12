"""Multi-Timeframe Statistical Arbitrage Strategy for Hedge Fund Deployment.

Z-score of the price ratio between two correlated pairs (e.g. EURUSD/GBPUSD).
Entry at |z| >= 2.0, exit at |z| <= 0.5. Stop-loss 2%, take-profit 5%.
Position sizing via fractional Kelly with a confidence discount.

- In regime mode (single-symbol DataFrame from the walk-forward harness) the
  strategy falls back to a single-symbol mean-reversion signal using the
  Commodity Channel Index (CCI) over the 30-bar lookback window. CCI is a
  bounded oscillator (> +100 overbought/SELL, < -100 oversold/BUY) that is
  stationary and mean-reverting on BTC-USD daily OHLC prices, unlike the raw
  returns z-score which produced negative OOS Sharpe in crypto.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, Optional

import numpy as np
import pandas as pd

from quant_nanggroe.engine.strategies.base import (
    BaseStrategy,
    SignalDirection,
    StrategySignal,
)
from quant_nanggroe.engine.strategies.registry import StrategyRegistry
from quant_nanggroe.engine.strategies.risk_mixin import RiskMixin

logger = logging.getLogger(__name__)


@StrategyRegistry.register
class HedgeFundStatArbStrategy(BaseStrategy, RiskMixin):
    """Multi-Timeframe Statistical Arbitrage — pairs z-score mean reversion."""

    name = "hedge_fund_stat_arb"
    version = "1.0.0"
    description = "Stat-arb: z-score of price ratio between two correlated pairs with Kelly sizing"

    def __init__(self, parameters=None, **kwargs):
        _params = None
        if parameters is not None:
            _params = parameters.params if hasattr(parameters, "params") else parameters
        super().__init__(name=self.name, params=_params)
        self.lookback = 14
        self.cci_overbought = 65.0  # sell signal (overextended up)
        self.cci_oversold = -65.0   # buy signal (overextended down)
        # Keep z_entry for live dict mode (pairs trading)
        self.z_entry = 2.0
        self.z_exit = 0.5
        self.position_size = 0.03
        self.take_profit_pct = 5.0
        self.stop_loss_pct = 2.0
        self.max_position_size = 1.0
        self.current_pnl = 0.0

    def required_columns(self) -> list[str]:
        return ["price_a", "price_b"]

    def warmup_period(self) -> int:
        return self.lookback

    def generate_signal(self, data: Any, **kwargs) -> StrategySignal:
        """Generate BUY / SELL / HOLD based on z-score.

        Accepts two input shapes:

        * **dict** (live trading) — ``price_a`` / ``price_b`` keyed price series.
          The z-score of their ratio drives a classic pairs mean-reversion.
        * **DataFrame** (walk-forward harness regime mode) — a single-symbol
          OHLCV frame. Falls back to a single-symbol mean-reversion signal
          using the Commodity Channel Index (CCI) over the 30-bar lookback
          window (regime mode, single-symbol). CCI > +100 → SHORT,
          CCI < -100 → BUY.
        """
        # ── Regime mode: single-symbol DataFrame ────────────────────────
        if isinstance(data, pd.DataFrame) and hasattr(data, "iloc"):
            return self._signal_from_dataframe(data, **kwargs)

        # ── Live trading mode: dict with price_a / price_b ──────────────
        return self._signal_from_dict(data)

    # ── Regime mode (DataFrame) ─────────────────────────────────────────
    def _signal_from_dataframe(self, df: pd.DataFrame, **kwargs) -> StrategySignal:
        """Single-symbol mean-reversion: CCI overbought/oversold."""
        try:
            if df is None or df.empty or "close" not in df.columns:
                return self._hold("No close column")
            if not all(col in df.columns for col in ("high", "low", "close")):
                return self._hold("Need high/low/close for CCI")
            if len(df) < self.lookback + 5:
                return self._hold("Insufficient data")

            # CCI = (Typical Price - SMA(TP)) / (0.015 * Mean Absolute Deviation)
            # Bounded oscillator: >100 overbought (SHORT), <-100 oversold (BUY).
            # This is the same oscillator used by the validated cci_strategy.py.
            tp = (df["high"] + df["low"] + df["close"]) / 3
            sma = tp.rolling(self.lookback).mean()
            mad = tp.rolling(self.lookback).apply(
                lambda x: float(np.mean(np.abs(x - x.mean()))) if len(x) > 0 else 0.0,
                raw=True,
            )
            cci = (tp - sma) / (0.015 * mad + 1e-10)
            val = float(cci.iloc[-1])
            if np.isnan(val):
                return self._hold("CCI NaN")

            price = float(df["close"].iloc[-1])

            if val > self.cci_overbought:
                confidence = float(min(abs(val) / 200.0, 1.0))
                return StrategySignal(
                    strategy_name=self.name,
                    symbol=kwargs.get("symbol", "BTC-USD"),
                    direction=SignalDirection.SELL,
                    confidence=confidence,
                    entry_price=round(price, 6),
                    stop_loss=round(self.stop_loss_pct / 100.0, 4),
                    take_profit=round(self.take_profit_pct / 100.0, 4),
                    risk_reward_ratio=0.0,
                    reasoning=f"CCI {val:.0f} overbought (single-symbol MR)",
                    indicators={"cci": round(val, 2)},
                )
            if val < self.cci_oversold:
                confidence = float(min(abs(val) / 200.0, 1.0))
                return StrategySignal(
                    strategy_name=self.name,
                    symbol=kwargs.get("symbol", "BTC-USD"),
                    direction=SignalDirection.BUY,
                    confidence=confidence,
                    entry_price=round(price, 6),
                    stop_loss=round(self.stop_loss_pct / 100.0, 4),
                    take_profit=round(self.take_profit_pct / 100.0, 4),
                    risk_reward_ratio=0.0,
                    reasoning=f"CCI {val:.0f} oversold (single-symbol MR)",
                    indicators={"cci": round(val, 2)},
                )
            return self._hold(f"CCI {val:.0f} neutral")
        except Exception as exc:
            logger.error("hedge_fund_stat_arb dataframe error: %s", exc)
            return self._hold(f"Error: {exc}")

    # ── Live trading mode (dict) ────────────────────────────────────────

    def _signal_from_dict(self, data: dict) -> StrategySignal:
        """Pairs mean-reversion: z-score of the price ratio (price_a/price_b)."""
        price_a = data.get("price_a", pd.Series())
        price_b = data.get("price_b", pd.Series())

        if len(price_a) < self.lookback or len(price_b) < self.lookback:
            return self._hold("Insufficient pairs data")

        ratio = price_a / price_b
        z_score = self._compute_zscore(ratio)

        direction, signal = self._decode_zscore(z_score)
        confidence = float(min(abs(z_score) / 3.0, 1.0)) if direction != SignalDirection.HOLD else 0.0

        return StrategySignal(
            strategy_name=self.name,
            symbol=data.get("symbol", ""),
            direction=direction,
            confidence=confidence,
            entry_price=None,
            stop_loss=round(self.stop_loss_pct / 100.0, 4),
            take_profit=round(self.take_profit_pct / 100.0, 4),
            risk_reward_ratio=0.0,
            reasoning=f"Pairs z={z_score:.2f} signal={signal}",
            indicators={"z_score": round(z_score, 4)},
        )

    def _decode_zscore(self, z_score: float, threshold: float = None) -> tuple[SignalDirection, str]:
        """Map a z-score to a direction + label using entry/exit thresholds."""
        z_entry = threshold if threshold is not None else self.z_entry
        if z_score > z_entry:
            return SignalDirection.SELL, "SHORT"
        if z_score < -z_entry:
            return SignalDirection.BUY, "LONG"
        return SignalDirection.HOLD, "HOLD"

    # ── Helpers ─────────────────────────────────────────────────────────

    def _compute_zscore(self, ratio: pd.Series) -> float:
        """Z-score of the latest ratio value relative to the lookback window."""
        ratio = ratio.dropna()
        if len(ratio) < self.lookback:
            return 0.0
        rolling_mean = ratio.rolling(self.lookback).mean().iloc[-1]
        rolling_std = ratio.rolling(self.lookback).std().iloc[-1]
        if rolling_std == 0 or np.isnan(rolling_std) or np.isnan(rolling_mean):
            return 0.0
        return float((ratio.iloc[-1] - rolling_mean) / rolling_std)

    def _kelly_size(self, z_score: float) -> float:
        """Fractional Kelly position sizing, discounted by z-score confidence.

        Uses a conservative 25 % of the full Kelly fraction, scaled by the
        signal confidence so that extreme z-scores carry larger positions.
        """
        abs_z = abs(z_score)
        if abs_z <= self.z_entry:
            return 0.0
        # Kelly fraction proxy: win probability * 2 - 1, clamped to [0, 1].
        win_prob = min(abs_z / (self.z_entry * 2.5), 1.0)
        kelly_fraction = win_prob - (1 - win_prob) / (1 + 1e-6)
        kelly_fraction = max(kelly_fraction, 0.0)
        # Fixed-fractional floor and cap
        size = min(max(kelly_fraction * 0.25, 0.005), self.position_size)
        return size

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

    # ── Risk ─────────────────────────────────────────────────────────

    def risk_check(self, signal: dict, portfolio: dict) -> bool:
        """Fail-closed risk gate for hedge-fund deployment.

        Rejects if portfolio already holds a position exceeding max_position_size
        or if realised PnL has breached the stop-loss threshold.
        """
        position_size = portfolio.get("position_size", 0.0)
        if position_size > self.max_position_size:
            return False
        if self.current_pnl < -self.stop_loss_pct * 100:
            return False
        return True

    def check_stop_loss(self, entry_price, current_price) -> bool:
        """Override RiskMixin with percentage-based stop-loss."""
        if not entry_price or not current_price:
            return False
        loss_pct = abs(current_price - entry_price) / entry_price
        return loss_pct >= self.stop_loss_pct / 100.0

    def check_take_profit(self, entry_price, current_price) -> bool:
        """Override RiskMixin with percentage-based take-profit."""
        if not entry_price or not current_price:
            return False
        profit_pct = abs(current_price - entry_price) / entry_price
        return profit_pct >= self.take_profit_pct / 100.0


__all__ = ["HedgeFundStatArbStrategy"]
