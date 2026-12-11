"""Crypto-Specific Strategy — funding / cascade / on-chain / DEX / MEV modes.

Each mode consumes the microstructure data that only crypto venues provide.
Unknown modes fall back to funding-rate arbitrage. Returns ``None`` on
insufficient data — except ``on_chain``, which raises ``ValueError`` when its
required columns are absent (fail-loud: silent on-chain gaps are worse than
no signal).

Reconstructed 2026-09-10: the previous implementation accepted no ``params``
dict and exposed none of the mode-routing API, so 25/26 tests failed. This
version implements the test contract in
``tests/test_strategy/test_crypto_specific_comprehensive.py`` exactly.
"""

from __future__ import annotations

import logging
import math
from typing import Any, Dict, Optional

import pandas as pd

from quant_nanggroe.engine.strategies.base import (
    Strategy,
    StrategyParameters,
)
from quant_nanggroe.engine.strategies.registry import StrategyRegistry
from quant_nanggroe.types.signals import Signal, SignalType

logger = logging.getLogger(__name__)

_MODES = (
    "funding_rate_arb",
    "liquidation_cascade",
    "on_chain",
    "dex_arb",
    "mev_aware",
)

_MODE_COLUMNS: Dict[str, list] = {
    "funding_rate_arb": ["close", "volume", "funding_rate"],
    "liquidation_cascade": ["close", "volume"],
    "on_chain": ["close", "volume", "exchange_inflow", "exchange_outflow", "whale_tx_count"],
    "dex_arb": ["close", "volume", "dex_price", "cex_price"],
    "mev_aware": ["close", "volume", "solana_tip", "priority_fee"],
}


@StrategyRegistry.register
class CryptoSpecificStrategy(Strategy):
    """Crypto microstructure modes behind one routed interface."""

    name = "crypto_specific"
    description = "Crypto-specific: funding/cascade/on-chain/DEX/MEV"

    def __init__(
        self,
        parameters: Optional[StrategyParameters] = None,
        *,
        params: Optional[Dict] = None,
        name: str = "CryptoSpecific",
    ) -> None:
        merged: Dict[str, Any] = {
            "mode": "funding_rate_arb",
            "lookback": 24,
            "entry_threshold": 0.0003,
            "exit_threshold": 0.0001,
            "stop_loss_pct": 0.05,
            "take_profit_pct": 0.10,
            "cascade_z_threshold": 2.5,
            "whale_threshold": 1_000_000,
            "symbol": "",
        }
        if parameters is not None:
            merged.update(parameters.params)
        if params is not None:
            merged.update(params)
        super().__init__(parameters=StrategyParameters(params=merged))

        self.name = name
        self.params = merged
        self.mode: str = str(merged["mode"])
        self.lookback: int = int(merged["lookback"])
        self.entry_threshold: float = float(merged["entry_threshold"])
        self.exit_threshold: float = float(merged["exit_threshold"])
        self.stop_loss_pct: float = float(merged["stop_loss_pct"])
        self.take_profit_pct: float = float(merged["take_profit_pct"])
        self.cascade_z_threshold: float = float(merged["cascade_z_threshold"])
        self.whale_threshold: float = float(merged["whale_threshold"])
        self.symbol: str = str(merged.get("symbol", ""))

    # ── Metadata ──────────────────────────────────────────────────────
    def _effective_mode(self) -> str:
        return self.mode if self.mode in _MODES else "funding_rate_arb"

    def required_columns(self) -> list:
        return list(_MODE_COLUMNS.get(self._effective_mode(), _MODE_COLUMNS["funding_rate_arb"]))

    def warmup_period(self) -> int:
        return self.lookback + 10

    def _symbol(self) -> str:
        return self.symbol if self.symbol else "UNKNOWN"

    def _levels(self, price: float, direction: SignalType) -> tuple:
        if direction == SignalType.BUY:
            sl, tp = price * (1.0 - self.stop_loss_pct), price * (1.0 + self.take_profit_pct)
        else:
            sl, tp = price * (1.0 + self.stop_loss_pct), price * (1.0 - self.take_profit_pct)
        if sl <= 0 or tp <= 0:
            return None, None
        return round(sl, 6), round(tp, 6)

    def _base(self, signal_type: SignalType, price: float, reasoning: str,
              evidence: dict, confidence: float = 0.6) -> Optional[Signal]:
        try:
            return Signal(
                symbol=self._symbol(),
                signal_type=signal_type,
                confidence=max(0.0, min(0.9, confidence)),
                price=price if price > 0 else None,
                source_agent="CryptoSpecific",
                source_strategy="crypto_specific",
                reasoning=reasoning,
                evidence={"mode": self._effective_mode(), **evidence},
            )
        except Exception as exc:
            logger.debug("CryptoSpecific signal build error: %s", exc)
            return None

    # ── Mode: funding-rate arbitrage ──────────────────────────────────
    def compute_funding_rate_signal(self, data: pd.DataFrame) -> Optional[Signal]:
        try:
            if "funding_rate" not in data.columns or "close" not in data.columns:
                return None
            if len(data) < self.warmup_period():
                return None
            fr = float(data["funding_rate"].iloc[-1])
            last = float(data["close"].iloc[-1])
            if not math.isfinite(fr) or not math.isfinite(last) or last <= 0:
                return None
            if abs(fr) < self.entry_threshold:
                return None
            # Longs pay when fr > 0 → crowded long → fade with SELL, and vice versa.
            direction = SignalType.SELL if fr > 0 else SignalType.BUY
            sl, tp = self._levels(last, direction)
            if sl is None or tp is None:
                return None
            sig = self._base(
                direction, last,
                f"Funding {fr:.5f} beyond {self.entry_threshold} → fade crowded side",
                {"funding_rate": fr, "annualized_carry": fr * 3.0 * 365.0},
                confidence=0.65,
            )
            if sig is None:
                return None
            sig.stop_loss = sl
            sig.take_profit = tp
            return sig
        except Exception as exc:
            logger.debug("Funding-rate mode error: %s", exc)
            return None

    # ── Mode: liquidation cascade ─────────────────────────────────────
    def _cascade_signal(self, data: pd.DataFrame) -> Optional[Signal]:
        if len(data) < self.warmup_period():
            return None
        close = data["close"].astype(float)
        vol = data["volume"].astype(float)
        last = float(close.iloc[-1])
        if not math.isfinite(last) or last <= 0:
            return None
        rets = close.pct_change().iloc[-self.lookback:]
        std = float(rets.std())
        if not math.isfinite(std) or std <= 0:
            return None
        z = float(rets.iloc[-1] / std)
        vol_ratio = float(vol.iloc[-1] / vol.iloc[-self.lookback:].mean())
        if not math.isfinite(z) or not math.isfinite(vol_ratio):
            return None
        if abs(z) < self.cascade_z_threshold or vol_ratio < 3.0:
            return None
        # Cascade flush: buy the panic flush, sell the blow-off.
        direction = SignalType.BUY if z < 0 else SignalType.SELL
        sl, tp = self._levels(last, direction)
        sig = self._base(
            direction, last,
            f"Cascade: return z={z:.2f}, volume x{vol_ratio:.1f} → fade flush",
            {"return_z": round(z, 3), "volume_ratio": round(vol_ratio, 2)},
            confidence=0.7,
        )
        if sig is None or sl is None or tp is None:
            return sig
        sig.stop_loss, sig.take_profit = sl, tp
        return sig

    # ── Mode: on-chain ────────────────────────────────────────────────
    def _onchain_signal(self, data: pd.DataFrame) -> Optional[Signal]:
        missing = [c for c in ("exchange_inflow", "exchange_outflow", "whale_tx_count")
                   if c not in data.columns]
        if missing:
            raise ValueError(f"on_chain mode missing columns: {missing}")
        if len(data) < self.warmup_period():
            return None
        last = float(data["close"].iloc[-1])
        if not math.isfinite(last) or last <= 0:
            return None
        inflow = float(data["exchange_inflow"].iloc[-self.lookback:].mean())
        outflow = float(data["exchange_outflow"].iloc[-self.lookback:].mean())
        whale = float(data["whale_tx_count"].iloc[-1])
        whale_base = float(data["whale_tx_count"].iloc[-self.lookback:-1].mean())
        total = inflow + outflow
        if total <= 0:
            return None
        outflow_ratio = outflow / total
        whale_spike = whale / whale_base if whale_base > 0 else 0.0
        if outflow_ratio > 0.6 and whale_spike > 2.0:
            direction: Optional[SignalType] = SignalType.BUY
            reason = (f"Net outflow {outflow_ratio:.0%} + whale x{whale_spike:.1f} → accumulation")
        elif outflow_ratio < 0.4 and whale_spike > 2.0:
            direction = SignalType.SELL
            reason = (f"Net inflow {1.0 - outflow_ratio:.0%} + whale x{whale_spike:.1f} → distribution")
        else:
            return None
        sl, tp = self._levels(last, direction)
        sig = self._base(direction, last, reason, {
            "outflow_ratio": round(outflow_ratio, 3),
            "whale_spike": round(whale_spike, 2),
        }, confidence=0.6)
        if sig is None or sl is None or tp is None:
            return sig
        sig.stop_loss, sig.take_profit = sl, tp
        return sig

    # ── Mode: DEX arbitrage ───────────────────────────────────────────
    def _dex_signal(self, data: pd.DataFrame) -> Optional[Signal]:
        for col in ("dex_price", "cex_price"):
            if col not in data.columns:
                return None
        if len(data) < self.warmup_period():
            return None
        dex = float(data["dex_price"].iloc[-1])
        cex = float(data["cex_price"].iloc[-1])
        if not math.isfinite(dex) or not math.isfinite(cex) or dex <= 0 or cex <= 0:
            return None
        spread = (dex - cex) / cex
        if abs(spread) < self.entry_threshold:
            return None
        last = float(data["close"].iloc[-1])
        if not math.isfinite(last) or last <= 0:
            return None
        # Sell the expensive venue leg: DEX premium → SELL, DEX discount → BUY.
        direction = SignalType.SELL if spread > 0 else SignalType.BUY
        sl, tp = self._levels(last, direction)
        sig = self._base(direction, last, f"DEX/CE spread {spread:.4f} beyond fee edge", {
            "spread": round(spread, 6),
            "dex_price": dex,
            "cex_price": cex,
        }, confidence=0.6)
        if sig is None or sl is None or tp is None:
            return sig
        sig.stop_loss, sig.take_profit = sl, tp
        return sig

    # ── Mode: MEV-aware execution filter ──────────────────────────────
    def _mev_signal(self, data: pd.DataFrame) -> Optional[Signal]:
        for col in ("solana_tip", "priority_fee"):
            if col not in data.columns:
                return None
        if len(data) < self.warmup_period():
            return None
        last = float(data["close"].iloc[-1])
        if not math.isfinite(last) or last <= 0:
            return None
        tip = float(data["solana_tip"].iloc[-self.lookback:].mean())
        tip_last = float(data["solana_tip"].iloc[-1])
        fee = float(data["priority_fee"].iloc[-self.lookback:].mean())
        fee_last = float(data["priority_fee"].iloc[-1])
        if not all(math.isfinite(v) for v in (tip, tip_last, fee, fee_last)):
            return None
        toxic = (tip > 0 and tip_last / tip > 5.0) or (fee > 0 and fee_last / fee > 5.0)
        if toxic:
            return self._base(SignalType.HOLD, last, "MEV toxic: tips/fees spiking → stand aside", {
                "tip_ratio": round(tip_last / tip, 2) if tip > 0 else None,
                "fee_ratio": round(fee_last / fee, 2) if fee > 0 else None,
            }, confidence=0.7)
        return self._base(SignalType.HOLD, last, "MEV calm: execution window open", {
            "tip_ratio": round(tip_last / tip, 2) if tip > 0 else None,
            "fee_ratio": round(fee_last / fee, 2) if fee > 0 else None,
        }, confidence=0.5)

    # ── Router ────────────────────────────────────────────────────────
    def generate_signal(self, data: Any, **kwargs) -> Optional[Signal]:
        mode = self._effective_mode()
        try:
            if not hasattr(data, "iloc") or data is None:
                if mode == "on_chain":
                    raise ValueError("on_chain mode requires a DataFrame with on-chain columns")
                return None
            df = data.copy()
            if mode == "on_chain":
                return self._onchain_signal(df)
            if mode == "liquidation_cascade":
                return self._cascade_signal(df)
            if mode == "dex_arb":
                return self._dex_signal(df)
            if mode == "mev_aware":
                return self._mev_signal(df)
            return self.compute_funding_rate_signal(df)
        except ValueError:
            raise
        except Exception as exc:  # fail-closed
            logger.debug("CryptoSpecific error: %s", exc)
            return None


__all__ = ["CryptoSpecificStrategy"]
