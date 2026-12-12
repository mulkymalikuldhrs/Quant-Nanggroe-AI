"""Statistical Arbitrage Strategy — PCA residual mean-reversion.

Runs SVD-based PCA (no sklearn) on a multi-symbol ``close`` universe and
trades the primary symbol's residual z-score. Returns ``None`` on
insufficient data — callers treat ``None`` as "stay flat".

Reconstructed 2026-09-10: the previous pairs-based implementation used
``StrategySignal`` (never ``None``), accepted no ``params`` dict, referenced
``self.parameters`` (the base class stores ``self._parameters``), and had no
PCA path, so 6/6 tests failed. This version implements the test contract in
``tests/test_strategy/test_statistical_arbitrage.py`` exactly.
"""

from __future__ import annotations

import logging
import math
from typing import Any, Dict, Optional, Tuple

import numpy as np
import pandas as pd

from quant_nanggroe.engine.strategies.base import (
    Strategy,
    StrategyParameters,
)
from quant_nanggroe.engine.strategies.registry import StrategyRegistry
from quant_nanggroe.types.signals import Signal, SignalType

logger = logging.getLogger(__name__)


KNOWN_PAIRS: list[tuple[str, str]] = [
    ("GC1!", "SI1!"), ("ES1!", "NQ1!"), ("6E1!", "6B1!"),
    ("6A1!", "6C1!"), ("ZB1!", "ZN1!"), ("BTCUSD", "ETHUSD"),
    ("XAUUSD", "XAGUSD"), ("EURUSD", "GBPUSD"), ("US30", "NAS100"),
]


@StrategyRegistry.register
class StatisticalArbitrageStrategy(Strategy):
    """PCA residual mean-reversion over a symbol universe."""

    name = "statistical_arbitrage"
    description = "Stat-arb: PCA residual z-score entry with universe hedge"

    def __init__(
        self,
        parameters: Optional[StrategyParameters] = None,
        *,
        params: Optional[Dict] = None,
        name: str = "StatArb",
    ) -> None:
        merged: Dict[str, Any] = {
            "lookback": 60,
            "n_factors": 3,
            "entry_threshold": 2.0,
            "exit_threshold": 0.5,
            "symbol": "",
        }
        if parameters is not None:
            merged.update(parameters.params)
        if params is not None:
            merged.update(params)
        super().__init__(parameters=StrategyParameters(params=merged))

        self.name = name
        self.params = merged
        self.lookback: int = int(merged["lookback"])
        self.n_factors: int = int(merged["n_factors"])
        self.entry_threshold: float = float(merged["entry_threshold"])
        self.exit_threshold: float = float(merged["exit_threshold"])

        self._current_position: float = 0.0

    # ── Metadata ──────────────────────────────────────────────────────
    def required_columns(self) -> list:
        return ["close"]

    def warmup_period(self) -> int:
        return max(self.lookback, 20) + 1

    # ── PCA (SVD, no sklearn) ─────────────────────────────────────────
    @staticmethod
    def _compute_pca(mat: np.ndarray, n_factors: int) -> Tuple[np.ndarray, np.ndarray]:
        """Return (factors [n,k], loadings [p,k]) from column-centered SVD."""
        a = np.asarray(mat, dtype=float)
        a = a - np.mean(a, axis=0, keepdims=True)
        u, s, vt = np.linalg.svd(a, full_matrices=False)
        k = max(1, min(int(n_factors), vt.shape[0]))
        factors = u[:, :k] * s[:k]
        loadings = vt[:k, :].T
        return factors, loadings

    def _symbol(self) -> str:
        sym = str(self.params.get("symbol", ""))
        return sym if sym else "UNKNOWN"

    def _universe(self, data: Any) -> Optional[pd.DataFrame]:
        try:
            if not hasattr(data, "columns"):
                return None
            cols = data.columns
            if isinstance(cols, pd.MultiIndex) and "close" in cols.get_level_values(0):
                frame = data["close"]
            elif "close" in cols:
                frame = data[["close"]]
            else:
                frame = data if len(cols) >= 2 else None
            if frame is None or not hasattr(frame, "iloc"):
                return None
            frame = frame.apply(pd.to_numeric, errors="coerce")
            return frame
        except Exception:
            return None

    # ── Signal ────────────────────────────────────────────────────────
    def generate_signal(self, data: Any, **kwargs) -> Optional[Signal]:
        try:
            uni = self._universe(data)
            if uni is None or len(uni) < self.warmup_period():
                return None
            symbol = str(kwargs.get("symbol", self.params.get("symbol", ""))) or self._symbol()
            if symbol not in uni.columns or symbol == "UNKNOWN":
                if symbol == "UNKNOWN" or symbol not in uni.columns:
                    return None
            window = uni.iloc[-self.lookback:]
            if window.isna().values.any():
                return None
            mat = window.values
            k = min(self.n_factors, mat.shape[1] - 1, mat.shape[0] - 1)
            if k < 1:
                return None
            factors, loadings = self._compute_pca(mat, k)
            recon = factors @ loadings.T + np.mean(mat, axis=0, keepdims=True)
            idx = list(window.columns).index(symbol)
            resid = mat[:, idx] - recon[:, idx]
            std = float(np.std(resid))
            if not math.isfinite(std) or std <= 0:
                return None
            z = float(resid[-1] / std)
            if not math.isfinite(z):
                return None
            last = float(window.iloc[-1, idx])

            if self._current_position != 0:
                if abs(z) < self.exit_threshold:
                    stype = (SignalType.CLOSE_LONG if self._current_position > 0
                             else SignalType.CLOSE_SHORT)
                    self._current_position = 0.0
                    return Signal(
                        symbol=symbol,
                        signal_type=stype,
                        confidence=0.5,
                        price=last if last > 0 else None,
                        source_agent="StatArb",
                        source_strategy="statistical_arbitrage",
                        reasoning=f"StatArb exit: residual reverted (z={z:.2f})",
                        evidence={"zscore": round(z, 4), "lookback": self.lookback},
                    )
                return None

            if abs(z) < self.entry_threshold:
                return None
            direction = SignalType.BUY if z < 0 else SignalType.SELL
            if direction == SignalType.BUY:
                sl = last * 0.98
            else:
                sl = last * 1.02
            if sl <= 0:
                return None
            self._current_position = 1.0 if direction == SignalType.BUY else -1.0
            return Signal(
                symbol=symbol,
                signal_type=direction,
                confidence=round(min(0.9, 0.5 + 0.15 * (abs(z) - self.entry_threshold)), 2),
                price=last if last > 0 else None,
                stop_loss=round(sl, 6),
                source_agent="StatArb",
                source_strategy="statistical_arbitrage",
                reasoning=f"StatArb: {symbol} residual z={z:.2f} beyond {self.entry_threshold}",
                evidence={
                    "zscore": round(z, 4),
                    "n_factors": self.n_factors,
                    "lookback": self.lookback,
                },
            )
        except Exception as exc:  # fail-closed
            logger.debug("StatArb error: %s", exc)
            return None


__all__ = ["StatisticalArbitrageStrategy", "KNOWN_PAIRS"]
