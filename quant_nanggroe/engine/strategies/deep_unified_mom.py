"""DeepUnifiedMom (simplified)."""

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
class DeepUnifiedMomStrategy(Strategy):
    required_indicators = ["close"]
    name = "deep_unified_mom"
    description = "Multi-horizon momentum with gating"

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        super().__init__(parameters=parameters or StrategyParameters())
        self.horizons: List[int] = list(self._parameters.get("horizons", [5, 10, 20, 40]))
        self.n_gates: int = int(self._parameters.get("n_gates", 4))
        self.vol_target: float = float(self._parameters.get("vol_target", 0.15))

    def generate_signal(self, data: Any, **kwargs) -> StrategySignal:
        try:
            if not hasattr(data, "iloc") or data is None or data.empty:
                return self._hold("No data")
            close = data["close"].astype(float)
            mom = {}
            for h in self.horizons:
                mom[h] = close.pct_change(h).fillna(0)
            # gating via softmax of recent vol-adjusted returns
            recent = {h: float(mom[h].iloc[-1]) for h in self.horizons}
            vol = float(close.pct_change().rolling(20).std().iloc[-1] or 1e-6)
            gates = np.array([recent[h] for h in self.horizons])
            gates = np.exp(gates * 10) / (np.exp(gates * 10).sum() + 1e-10)
            score = float(sum(gates[i] * recent[self.horizons[i]] for i in range(len(self.horizons))))
            # vol target scaling
            pos = score / (vol + 1e-6) * self.vol_target
            price = float(close.iloc[-1])
            if pos > 0.01:
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""), direction=SignalDirection.BUY,
                                     confidence=min(0.9, 0.5 + abs(pos)), entry_price=round(price, 6),
                                     reasoning=f"mom score {score:.4f}", indicators={"pos": round(pos, 4)})
            if pos < -0.01:
                return StrategySignal(strategy_name=self.name, symbol=kwargs.get("symbol", ""), direction=SignalDirection.SELL,
                                     confidence=min(0.9, 0.5 + abs(pos)), entry_price=round(price, 6),
                                     reasoning=f"mom score {score:.4f}", indicators={"pos": round(pos, 4)})
            return self._hold(f"score {score:.4f}")
        except Exception as exc:
            logger.error("DUM error: %s", exc)
            return self._hold(f"Error: {exc}")

    def generate_signals(self, df: pd.DataFrame) -> List[Dict[str, Any]]:
        out = []
        for i in range(40, len(df)):
            sig = self.generate_signal(df.iloc[: i + 1])
            out.append({"timestamp": str(df.index[i]), "signal": sig.direction.value, "confidence": sig.confidence, "price": float(df["close"].iloc[i])})
        return out

    def _hold(self, reason: str, indicators=None) -> StrategySignal:
        return StrategySignal(strategy_name=self.name, direction=SignalDirection.HOLD, reasoning=reason, indicators=indicators or {})
