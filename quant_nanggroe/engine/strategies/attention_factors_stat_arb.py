"""Attention Factors Statistical Arbitrage (simplified)."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from quant_nanggroe.engine.strategies.base import (
    SignalDirection,
    Strategy,
    StrategyParameters,
    StrategySignal,
)
from quant_nanggroe.engine.strategies.registry import StrategyRegistry

logger = logging.getLogger(__name__)


@StrategyRegistry.register
class AttentionFactorsStatArbStrategy(Strategy):
    required_indicators = ["close", "volume"]
    name = "attention_factors_stat_arb"
    description = "Attention-weighted factor scores residual stat arb"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.lookback: int = int(self._parameters.get("lookback", 20))
        self.n_factors: int = int(self._parameters.get("n_factors", 5))
        self.rebalance_freq: int = int(self._parameters.get("rebalance_freq", 5))
        self.cost_bps: float = float(self._parameters.get("cost_bps", 1.0))

    def compute_macd(self, close, fast=12, slow=26, signal=9):
        ema_fast = close.ewm(span=fast, adjust=False).mean()
        ema_slow = close.ewm(span=slow, adjust=False).mean()
        macd = ema_fast - ema_slow
        sig = macd.ewm(span=signal, adjust=False).mean()
        hist = macd - sig
        return macd, sig, hist

    def generate_signal(self, data: Any, **kwargs) -> StrategySignal:
        try:
            if not hasattr(data, "iloc") or data is None or data.empty:
                return self._hold("No data")
            if len(data) < self.lookback + 5:
                return self._hold("Insufficient data")
            close = data["close"].astype(float)
            rsi = (100 - (100 / (1 + close.pct_change().clip(lower=0).rolling(14).mean() /
                      (close.pct_change().clip(upper=0).abs().rolling(14).mean() + 1e-10)))).fillna(50)
            macd, sig, hist = self.compute_macd(close)
            vol = close.pct_change().rolling(self.lookback).std().fillna(0)
            volume = data["volume"].astype(float) if "volume" in data else pd.Series(1.0, index=data.index)
            vol_z = (volume - volume.rolling(self.lookback).mean()) / (volume.rolling(self.lookback).std() + 1e-10)
            factors = pd.DataFrame({"rsi": rsi, "macd": hist, "vol": vol, "vol_z": vol_z})
            # attention weights via softmax over factor abs corr with returns
            ret = close.pct_change().fillna(0)
            weights = []
            for c in factors.columns:
                w = factors[c].corr(ret)
                weights.append(abs(w) if pd.notna(w) else 0.0)
            w = np.array(weights)
            w = np.exp(w) / (np.exp(w).sum() + 1e-10)
            score = (factors.fillna(0).values * w).sum(axis=1)
            score = pd.Series(score, index=data.index)
            # residual: price minus predicted (linear on score)
            predicted = score.rolling(self.lookback).mean()
            residual = close - predicted.fillna(close.mean())
            z = (residual - residual.rolling(self.lookback).mean()) / (residual.rolling(self.lookback).std() + 1e-10)
            zv = float(z.iloc[-1]) if not np.isnan(z.iloc[-1]) else 0.0
            price = float(close.iloc[-1])
            if zv < -1.0:
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""), direction=SignalDirection.BUY,
                                     confidence=min(0.9, 0.5 + abs(zv) * 0.1), entry_price=round(price, 6),
                                     reasoning=f"residual z {zv:.2f}", indicators={"z": round(zv, 3)})
            if zv > 1.0:
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""), direction=SignalDirection.SELL,
                                     confidence=min(0.9, 0.5 + abs(zv) * 0.1), entry_price=round(price, 6),
                                     reasoning=f"residual z {zv:.2f}", indicators={"z": round(zv, 3)})
            return self._hold(f"z {zv:.2f}")
        except Exception as exc:
            logger.error("AFSA error: %s", exc)
            return self._hold(f"Error: {exc}")

    def generate_signals(self, df: pd.DataFrame) -> List[Dict[str, Any]]:
        out = []
        for i in range(self.lookback + 5, len(df)):
            sig = self.generate_signal(df.iloc[: i + 1])
            out.append({"timestamp": str(df.index[i]), "signal": sig.direction.value, "confidence": sig.confidence, "price": float(df["close"].iloc[i])})
        return out

    def _hold(self, reason: str, indicators=None) -> StrategySignal:
        return StrategySignal(strategy_name=self.name, direction=SignalDirection.HOLD, reasoning=reason, indicators=indicators or {})
