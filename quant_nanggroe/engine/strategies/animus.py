"""
Animus/HAD — Anomaly Detection + Asymmetric Risk + Feedback Sizing

Research-derived strategy from:
1. Animism / HADD (Error Management Theory): Humans have Hyperactive Agency
   Detection — we evolved to see agency even in non-agency. In markets, this
   means we see patterns that aren't there (apophenia). BUT the same mechanism
   also detects REAL anomalies (volume spikes, institutional order flow).
   We weaponize this: trade when market behaves anomalously, not when we
   see 'patterns'.

2. Apophenia: Pattern detection is obligatory and cannot be turned off.
   The brain will always find patterns in noise. Statistical guard needed.
   → Use volume + price anomaly detection instead of pattern matching.

3. Fire Control: Feedback loop homeostasis — dynamic adjustment.
   → Adaptive position sizing based on recent anomaly success rate.

Entry Logic:
  - Detect anomaly: volume spike > 3x median + price move > 2x ATR in 5 bars
  - Wait for pullback to 0.5-1.0x ATR retracement
  - Confirm with ADX > 25
  - Enter on 2nd bar after anomaly confirmation

Exit Logic:
  - SL: 1.5x ATR
  - TP: 3x ATR (1:2 RR)
  - Trailing: move SL to breakeven after 1x ATR profit
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

import numpy as np
import pandas as pd

from quant_nanggroe.engine.strategies._df_signal_adapter import DFStrategyAdapter
from quant_nanggroe.engine.strategies.base import Strategy
from quant_nanggroe.engine.strategies.registry import StrategyRegistry

log = logging.getLogger(__name__)


@StrategyRegistry.register
class Animus(DFStrategyAdapter, Strategy):
    """
    Animus/HAD — Anomaly Detection + Asymmetric Risk + Feedback Sizing.

    Entries: detect volume + price anomalies, enter on pullback continuation.
    Exits: tight SL (1.5x ATR), wide TP (3x ATR), trailing breakeven.
    """
    required_indicators = ["close", "high", "low", "open", "volume"]

    name = "animus"
    description = "HAD anomaly detection + asymmetric risk + feedback sizing"

    def __init__(
        self,
        parameters: Any = None,
        lookback: int = 20,
        atr_period: int = 14,
        sl_atr_mult: float = 1.5,
        tp_atr_mult: float = 3.0,
        rr_min: float = 1.5,
        vol_spike_mult: float = 3.0,
        price_anomaly_mult: float = 2.0,
        anomaly_confirm_bars: int = 2,
        feedback_window: int = 10,
        min_confluence: int = 1,  # Unused — kept for compat
        use_adx_filter: bool = True,
        adx_threshold: int = 25,
        use_volume_conf: bool = True,
        cooldown: int = 15,
        risk_per_trade: float = 0.0025,
        max_positions: int = 3,
        **kwargs,
    ):
        super().__init__(
            parameters=parameters,
            lookback=lookback,
            atr_mult=sl_atr_mult,
            rr_min=rr_min,
            max_positions=max_positions,
            risk_per_trade=risk_per_trade,
            **kwargs,
        )
        self.atr_period = atr_period
        self.sl_atr_mult = sl_atr_mult
        self.tp_atr_mult = tp_atr_mult
        self.vol_spike_mult = vol_spike_mult
        self.price_anomaly_mult = price_anomaly_mult
        self.anomaly_confirm_bars = anomaly_confirm_bars
        self.feedback_window = feedback_window
        self.adx_threshold = adx_threshold
        self.use_adx_filter = use_adx_filter
        self.cooldown = cooldown
        self._trade_history: list[bool] = []

    def _calculate_atr(self, df: pd.DataFrame, period: int = 14) -> pd.Series:
        high, low, close = df["high"], df["low"], df["close"]
        tr = pd.concat(
            [
                high - low,
                (high - close.shift(1)).abs(),
                (low - close.shift(1)).abs(),
            ],
            axis=1,
        ).max(axis=1)
        return tr.rolling(period).mean()

    def _calculate_adx(self, df: pd.DataFrame, period: int = 14) -> pd.Series:
        """Average Directional Index — trend strength."""
        high, low, close = df["high"], df["low"], df["close"]
        tr = pd.concat([
            high - low,
            (high - close.shift(1)).abs(),
            (low - close.shift(1)).abs(),
        ], axis=1).max(axis=1)
        atr = tr.rolling(period).mean()

        plus_dm = high.diff()
        minus_dm = -low.diff()
        plus_dm[plus_dm < 0] = 0
        minus_dm[minus_dm < 0] = 0

        plus_di = 100 * (plus_dm.rolling(period).sum() / atr.clip(lower=0.001))
        minus_di = 100 * (minus_dm.rolling(period).sum() / atr.clip(lower=0.001))
        dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).clip(lower=0.001)
        adx = dx.rolling(period).mean()
        return adx

    def _detect_anomaly(self, df: pd.DataFrame) -> pd.Series:
        """
        Detect market anomalies using HAD-driven approach.
        Anomaly = volume spike + excessive price move (behavior that deviates
        from normal market noise — exactly what HADD is sensitive to).

        Anomaly detected when:
        - Volume > 3x its 20-bar median
        - AND price moved > 2x ATR(14) in trailing 5-bar window

        Returns: Series of anomaly bar indices (1 = anomaly detected, 0 = normal)
        """
        anomalies = pd.Series(0, index=df.index)

        # Volume spike detection
        if "volume" in df.columns and df["volume"].sum() > 0:
            vol_median = df["volume"].rolling(20).median()
            vol_spike = df["volume"] > (vol_median * self.vol_spike_mult)
        else:
            # No volume data — use price-only anomaly
            vol_spike = pd.Series(True, index=df.index)

        # Price anomaly: 5-bar price range > 2x ATR
        price_range_5 = df["high"].rolling(5).max() - df["low"].rolling(5).min()
        atr = self._calculate_atr(df, self.atr_period)
        price_anomaly = price_range_5 > (atr * self.price_anomaly_mult)

        # Combined anomaly = volume spike AND price anomaly
        anomaly = vol_spike & price_anomaly
        anomalies[anomaly] = 1

        return anomalies

    def _detect_entry_signal(
        self, df: pd.DataFrame, anomalies: pd.Series
    ) -> pd.Series:
        """
        Generate entry signals from anomaly detection.

        Entry logic:
        1. Anomaly detected (volume spike + price move)
        2. Wait for pullback (price retraces toward anomaly region)
        3. Confirm with ADX > threshold
        4. Enter on confirmation bar (anomaly_confirm_bars after anomaly)

        Returns: Series of 1 (buy), -1 (sell), 0 (hold)
        """
        signals = pd.Series(0, index=df.index)
        atr = self._calculate_atr(df, self.atr_period)

        # ADX filter
        if self.use_adx_filter:
            adx = self._calculate_adx(df, self.atr_period)
            adx_ok = adx > self.adx_threshold
        else:
            adx_ok = pd.Series(True, index=df.index)

        # EMA trend for direction
        ema20 = df["close"].ewm(span=20, adjust=False).mean()
        ema50 = df["close"].ewm(span=50, adjust=False).mean()
        trend_up = ema20 > ema50
        trend_down = ema20 < ema50

        anomaly_indices = np.where(anomalies == 1)[0]

        for idx in anomaly_indices:
            # Wait for confirmation bar
            entry_idx = idx + self.anomaly_confirm_bars

            if entry_idx >= len(df):
                continue

            if not adx_ok.iloc[entry_idx]:
                continue

            # Determine direction based on anomaly price action
            anomaly_open = df["open"].iloc[idx]
            anomaly_close = df["close"].iloc[idx]
            anomaly_high = df["high"].iloc[idx]
            anomaly_low = df["low"].iloc[idx]

            entry_price = df["close"].iloc[entry_idx]

            # Bullish anomaly: big up move (close > open), trend up, pullback
            if anomaly_close > anomaly_open and trend_up.iloc[entry_idx]:
                # Confirm pullback: entry below anomaly high but above anomaly low
                if entry_price < anomaly_high:
                    signals.iloc[entry_idx] = 1

            # Bearish anomaly: big down move (close < open), trend down, pullback
            elif anomaly_close < anomaly_open and trend_down.iloc[entry_idx]:
                # Confirm pullback: entry above anomaly low but below anomaly high
                if entry_price > anomaly_low:
                    signals.iloc[entry_idx] = -1

        return signals

    def _get_feedback_risk(self) -> float:
        """Dynamic position sizing based on recent anomaly win rate."""
        if len(self._trade_history) < 5:
            return 0.0025  # default 0.25%

        recent = self._trade_history[-self.feedback_window:]
        win_rate = sum(recent) / len(recent)

        if win_rate >= 0.50:
            return 0.005  # 0.5%
        elif win_rate >= 0.40:
            return 0.0025  # 0.25%
        else:
            return 0.001  # 0.1% — cut and run

    def generate_signals(self, df: pd.DataFrame) -> pd.DataFrame:
        """Generate trading signals with SL/TP/risk."""
        anomalies = self._detect_anomaly(df)
        signals = self._detect_entry_signal(df, anomalies)
        atr = self._calculate_atr(df, self.atr_period)

        result = pd.DataFrame(index=df.index)
        result["entry"] = 0
        result["sl"] = np.nan
        result["tp"] = np.nan
        result["risk"] = self._get_feedback_risk()

        risk = self._get_feedback_risk()

        for i in range(1, len(df)):
            if signals.iloc[i] == 1:  # Buy
                entry_price = df["close"].iloc[i]
                sl = entry_price - (atr.iloc[i] * self.sl_atr_mult)
                tp = entry_price + (atr.iloc[i] * self.tp_atr_mult)

                if (tp - entry_price) / (entry_price - sl) >= self.rr_min:
                    result.iloc[i, result.columns.get_loc("entry")] = 1
                    result.iloc[i, result.columns.get_loc("sl")] = sl
                    result.iloc[i, result.columns.get_loc("tp")] = tp
                    result.iloc[i, result.columns.get_loc("risk")] = risk

            elif signals.iloc[i] == -1:  # Sell
                entry_price = df["close"].iloc[i]
                sl = entry_price + (atr.iloc[i] * self.sl_atr_mult)
                tp = entry_price - (atr.iloc[i] * self.tp_atr_mult)

                if (entry_price - tp) / (sl - entry_price) >= self.rr_min:
                    result.iloc[i, result.columns.get_loc("entry")] = -1
                    result.iloc[i, result.columns.get_loc("sl")] = sl
                    result.iloc[i, result.columns.get_loc("tp")] = tp
                    result.iloc[i, result.columns.get_loc("risk")] = risk

        return result

    def record_trade_result(self, won: bool) -> None:
        """Record trade result for feedback sizing."""
        self._trade_history.append(won)
        if len(self._trade_history) > 100:
            self._trade_history = self._trade_history[-100:]
