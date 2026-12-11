"""SMC Strategy — Smart Money Concepts trading strategy."""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, Optional

from quant_nanggroe.engine.strategies.base import (
    SignalDirection,
    SignalStrength,
    Strategy,
    StrategyParameters,
    StrategySignal,
)
from quant_nanggroe.engine.strategies.registry import StrategyRegistry

logger = logging.getLogger(__name__)


@StrategyRegistry.register
class SMCStrategy(Strategy):
    """Smart Money Concepts Strategy.

    Detects institutional trading patterns:
    - Order Blocks (OB): Last bearish candle before bullish move (bullish OB)
      or last bullish candle before bearish move (bearish OB)
    - Fair Value Gaps (FVG): 3-candle gap indicating imbalance
    - Break of Structure (BOS): Trend continuation
    - Change of Character (CHOCH): Trend reversal
    - Liquidity Sweeps: Price taking out stops before reversing
    """

    name = "smc"
    description = "Smart Money Concepts: order blocks, FVGs, BOS, CHOCH"
    required_indicators = ["close", "high", "low", "volume"]

    def __init__(self, parameters: Optional[StrategyParameters] = None) -> None:
        params = parameters or StrategyParameters()
        if not params.get("fvg_min_gap_pct"):
            params.set("fvg_min_gap_pct", 0.001)  # 0.1% minimum FVG
        if not params.get("ob_lookback"):
            params.set("ob_lookback", 10)
        if not params.get("liquidity_sweep_pct"):
            params.set("liquidity_sweep_pct", 0.005)  # 0.5% sweep threshold
        if not params.get("req_rrr"):
            params.set("req_rrr", 2.5)  # minimum realized R:R veto
        if not params.get("ema_filter_period"):
            params.set("ema_filter_period", 50)  # EMA period for trend filter
        if not params.get("use_trend_filter"):
            params.set("use_trend_filter", True)  # only trade in direction of EMA trend
        if not params.get("sl_mult"):
            params.set("sl_mult", 5.0)  # stop-loss multiplier (x ATR)
        if not params.get("tp_mult"):
            params.set("tp_mult", 4.0)  # take-profit multiplier (x ATR)
        super().__init__(parameters=params)

    def generate_signal(self, data: Any, **kwargs) -> StrategySignal:
        """Generate SMC-based trading signal."""
        try:
            sl_mult = float(self._parameters.get("sl_mult", 1.5))
            tp_mult = float(self._parameters.get("tp_mult", 3.0))
            if hasattr(data, "iloc"):
                close = data["close"].values
                high = data["high"].values
                low = data["low"].values
                open_prices = data["open"].values if "open" in data else close
            elif isinstance(data, dict):
                close = data.get("close", [])
                high = data.get("high", [])
                low = data.get("low", [])
                open_prices = data.get("open", close)
            else:
                return self._hold("No valid data")

            if len(close) < 5:
                return self._hold("Insufficient data")

            indicators: Dict[str, Any] = {}
            signals_found = []

            # Detect Fair Value Gaps
            fvg = self._detect_fvg(close, high, low)
            if fvg:
                indicators["fvg"] = fvg
                signals_found.append(fvg)

            # Detect Order Blocks
            ob = self._detect_order_block(
                close, high, low, open_prices,
                lookback=int(self._parameters.get("ob_lookback", 10)),
            )
            if ob:
                indicators["order_block"] = ob
                signals_found.append(ob)

            # Detect BOS/CHOCH
            structure = self._detect_structure(close, high, low)
            if structure:
                indicators["structure"] = structure
                signals_found.append(structure)

            # Detect Liquidity Sweep
            sweep = self._detect_liquidity_sweep(close, high, low)
            if sweep:
                indicators["liquidity_sweep"] = sweep
                signals_found.append(sweep)

            # Aggregate signals
            if not signals_found:
                return self._hold("No SMC patterns detected", indicators)

            # Determine direction from signals
            bullish_count = sum(1 for s in signals_found if s.get("direction") == "bullish")
            bearish_count = sum(1 for s in signals_found if s.get("direction") == "bearish")

            # Trend filter: only trade in direction of EMA
            if self._parameters.get("use_trend_filter", True):
                ema_period = int(self._parameters.get("ema_filter_period", 50))
                ema = self._calculate_ema(close, ema_period)
                current_price = close[-1]
                if bullish_count > bearish_count and current_price < ema:
                    return self._hold("Trend filter: bullish signal but price below EMA", indicators)
                if bearish_count > bullish_count and current_price > ema:
                    return self._hold("Trend filter: bearish signal but price above EMA", indicators)

            current_price = close[-1]
            recent_low = min(low[-20:]) if len(low) >= 20 else min(low)
            recent_high = max(high[-20:]) if len(high) >= 20 else max(high)

            # ATR for SL/TP
            if len(close) >= 15:
                tr_vals = []
                for i in range(1, len(close)):
                    tr_vals.append(max(high[i] - low[i], abs(high[i] - close[i-1]), abs(low[i] - close[i-1])))
                atr = sum(tr_vals[-14:]) / min(14, len(tr_vals))
            else:
                atr = (recent_high - recent_low) * 0.01

            if bullish_count > bearish_count:
                direction = SignalDirection.BUY
                sl = current_price - sl_mult * atr
                tp = current_price + tp_mult * atr
                if not self._passes_guard(entry_price=current_price, sl=sl, tp=tp, params=self._parameters):
                    return self._hold("Guard: realized R:R below req_rrr", indicators)
                strength = SignalStrength.STRONG if bullish_count >= 2 else SignalStrength.MODERATE
                confidence = min(0.5 + bullish_count * 0.15, 0.9)
                reasoning = f"SMC Bullish: {bullish_count} bullish patterns ({', '.join(s.get('type','') for s in signals_found if s.get('direction')=='bullish')})"
            elif bearish_count > bullish_count:
                direction = SignalDirection.SELL
                sl = current_price + sl_mult * atr
                tp = current_price - tp_mult * atr
                if not self._passes_guard(entry_price=current_price, sl=sl, tp=tp, params=self._parameters):
                    return self._hold("Guard: realized R:R below req_rrr", indicators)
                strength = SignalStrength.STRONG if bearish_count >= 2 else SignalStrength.MODERATE
                confidence = min(0.5 + bearish_count * 0.15, 0.9)
                reasoning = f"SMC Bearish: {bearish_count} bearish patterns"
            else:
                return self._hold("Mixed SMC signals", indicators)

            return StrategySignal(
                strategy_name=self.name,
                symbol=kwargs.get("symbol", ""),
                direction=direction,
                strength=strength,
                confidence=confidence,
                entry_price=current_price,
                stop_loss=sl,
                take_profit=tp,
                risk_reward_ratio=self.calculate_risk_reward(current_price, sl, tp, direction),
                reasoning=reasoning,
                indicators=indicators,
            )

        except Exception as exc:
            logger.error("SMC strategy error: %s", exc)
            return self._hold(f"Error: {exc}")

    def _detect_fvg(self, close, high, low) -> Optional[Dict]:
        """Detect Fair Value Gap (3-candle imbalance)."""
        if len(high) < 3:
            return None

        min_gap_pct = self._parameters.get("fvg_min_gap_pct", 0.001)
        scan_window = min(20, len(high) - 2)

        # Scan for FVGs in the lookback window
        for offset in range(scan_window):
            idx = -(offset + 3)
            if abs(idx) > len(high):
                break
            # Bullish FVG: gap between candle[i-2].low and candle[i].high
            if low[-1] > high[idx]:
                gap_pct = (low[-1] - high[idx]) / close[-1]
                if gap_pct >= min_gap_pct:
                    return {"type": "fvg_bullish", "direction": "bullish", "gap_pct": round(gap_pct, 4), "bars_back": offset + 3}

            # Bearish FVG: gap between candle[i-2].high and candle[i].low
            if high[-1] < low[idx]:
                gap_pct = (low[idx] - high[-1]) / close[-1]
                if gap_pct >= min_gap_pct:
                    return {"type": "fvg_bearish", "direction": "bearish", "gap_pct": round(gap_pct, 4), "bars_back": offset + 3}

        return None

    def _detect_order_block(self, close, high, low, open_prices, lookback: int = 10) -> Optional[Dict]:
        """Detect the most recent Order Block within ``lookback`` candles.

        ``ob_lookback`` was declared and never read; the scan was hard-wired to the
        previous candle only, so tuning the parameter changed nothing.
        """
        lookback = max(2, min(int(lookback), 200))
        if len(close) < 3 or len(open_prices) < 2:
            return None

        span = min(lookback, len(close) - 1)
        for back in range(2, span + 1):
            prior = -back
            # Bullish OB: last bearish candle before the bullish move into close[-1]
            if close[-1] > close[prior] and close[prior] < open_prices[prior]:
                return {"type": "bullish_ob", "direction": "bullish", "level": high[prior]}
            # Bearish OB: last bullish candle before the bearish move into close[-1]
            if close[-1] < close[prior] and close[prior] > open_prices[prior]:
                return {"type": "bearish_ob", "direction": "bearish", "level": low[prior]}

        return None

    def _detect_structure(self, close, high, low) -> Optional[Dict]:
        """Detect BOS or CHOCH."""
        if len(high) < 6:
            return None

        # Simple structure: compare recent highs/lows
        recent_high = max(high[-5:])
        prev_high = max(high[-10:-5]) if len(high) >= 10 else max(high[:5])
        recent_low = min(low[-5:])
        prev_low = min(low[-10:-5]) if len(low) >= 10 else min(low[:5])

        if recent_high > prev_high and recent_low > prev_low:
            return {"type": "BOS_bullish", "direction": "bullish"}
        elif recent_high < prev_high and recent_low < prev_low:
            return {"type": "BOS_bearish", "direction": "bearish"}
        elif recent_high > prev_high and recent_low < prev_low:
            return {"type": "CHOCH_bullish", "direction": "bullish"}
        elif recent_high < prev_high and recent_low > prev_low:
            return {"type": "CHOCH_bearish", "direction": "bearish"}

        return None

    def _detect_liquidity_sweep(self, close, high, low) -> Optional[Dict]:
        """Detect liquidity sweep."""
        if len(high) < 10:
            return None

        sweep_pct = self._parameters.get("liquidity_sweep_pct", 0.005)
        recent_low = min(low[-10:-1])
        recent_high = max(high[-10:-1])

        # Bullish sweep: price dipped below recent low then reversed
        if low[-1] < recent_low and close[-1] > recent_low:
            return {"type": "bullish_sweep", "direction": "bullish", "swept_level": recent_low}

        # Bearish sweep: price spiked above recent high then reversed
        if high[-1] > recent_high and close[-1] < recent_high:
            return {"type": "bearish_sweep", "direction": "bearish", "swept_level": recent_high}

        return None

    def _calculate_ema(self, close, period):
        """Calculate EMA for trend filter."""
        if len(close) < period:
            return close[-1] if len(close) > 0 else 0.0
        alpha = 2.0 / (period + 1.0)
        ema = close[0]
        for price in close[1:]:
            ema = alpha * price + (1.0 - alpha) * ema
        return ema

    def _passes_guard(self, entry_price: float, sl: float, tp: float, params: Any) -> bool:
        """Fail-closed guard: reject entries below the required realized R:R."""
        req_rrr = float(params.get("req_rrr", os.environ.get("SMC_GUARD_RRR", 2.5)) or 2.5)
        # Long: profit / risk
        if tp > entry_price:
            risk = abs(entry_price - sl)
            if risk <= 0:
                return False
            return (tp - entry_price) / risk >= req_rrr
        # Short: profit / risk
        if sl > entry_price:
            risk = abs(entry_price - sl)
            if risk <= 0:
                return False
            return (sl - entry_price) / risk >= req_rrr
        return False

    def _hold(self, reason: str, indicators: Optional[Dict] = None) -> StrategySignal:
        return StrategySignal(
            strategy_name=self.name,
            direction=SignalDirection.HOLD,
            reasoning=reason,
            indicators=indicators or {},
        )


__all__ = ["SMCStrategy"]
