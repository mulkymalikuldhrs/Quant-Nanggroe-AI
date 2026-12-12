"""Amihud illiquidity reversal — illiquidity spikes mean-revert.

Amihud (2002) illiquidity = |return| / dollar volume. Spikes in illiquidity
signal one-sided flow without depth; prices pushed by thin flow revert
(Amihud, Hameed & Wang liquidity-reversal factor). Long after illiquidity
spikes into a down move, short after spikes into an up move.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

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
class AmihudReversalStrategy(Strategy):
    """Reversal conditioned on Amihud illiquidity spikes."""
    required_indicators = ["close", "volume"]

    name = "amihud_reversal"
    description = "Amihud illiquidity-spike reversal: thin-flow moves revert"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.lookback: int = int(self._parameters.get("lookback", 60))
        self.spike_pct: float = float(self._parameters.get("spike_pct", 90))
        self.move_pct: float = float(self._parameters.get("move_pct", 1.5))

    def generate_signal(self, data: Any, **kwargs) -> StrategySignal:
        try:
            if not hasattr(data, "iloc") or data is None or data.empty:
                return self._hold("No data")
            need = {"close", "volume"}
            if not need.issubset(set(data.columns)):
                return self._hold("Missing close/volume columns")
            c = data["close"]
            v = data["volume"]
            if len(c) < self.lookback + 5:
                return self._hold("Insufficient data")
            rets = c.pct_change()
            dollar_vol = (v * c).iloc[-self.lookback :].astype(float)
            if float(dollar_vol.iloc[1:].sum()) <= 0:
                return self._hold("Zero dollar volume")
            illiq = (rets.iloc[-self.lookback :].abs() / dollar_vol.replace(0, np.nan)).dropna()
            if len(illiq) < 10:
                return self._hold("Unmeasurable illiquidity")
            threshold = float(np.nanpercentile(illiq, self.spike_pct))
            spike = bool(illiq.iloc[-1] >= threshold)
            price = float(c.iloc[-1])
            move = float(c.iloc[-1] / c.iloc[-5] - 1.0)
            if not spike:
                return self._hold("No illiquidity spike")
            conf = min(abs(move) * 10.0, 1.0)
            if move < -abs(self.move_pct) / 100.0:
                return StrategySignal(
                    strategy_name=self.name,
                    symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.BUY,
                    confidence=conf,
                    entry_price=round(price, 6),
                    reasoning=f"Illiquidity spike into down move {move:.2%}: reversal long",
                    indicators={"illiq": float(illiq.iloc[-1]), "threshold": threshold, "move": round(move, 4)},
                )
            if move > abs(self.move_pct) / 100.0:
                return StrategySignal(
                    strategy_name=self.name,
                    symbol=kwargs.get("symbol", ""),
                    direction=SignalDirection.SELL,
                    confidence=conf,
                    entry_price=round(price, 6),
                    reasoning=f"Illiquidity spike into up move {move:.2%}: reversal short",
                    indicators={"illiq": float(illiq.iloc[-1]), "threshold": threshold, "move": round(move, 4)},
                )
            return self._hold(f"Spike but move {move:.2%} below threshold")
        except Exception as exc:
            logger.error("AmihudReversal error: %s", exc)
            return self._hold(f"Error: {exc}")

    def _hold(self, reason: str, indicators: Optional[dict] = None) -> StrategySignal:
        return StrategySignal(
            strategy_name=self.name,
            direction=SignalDirection.HOLD,
            reasoning=reason,
            indicators=indicators or {},
        )
