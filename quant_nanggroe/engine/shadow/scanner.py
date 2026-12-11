"""Shadow Scanner — Shadow signal scanner for extracted strategies.

Real-trade-ready: scans live market data against extracted strategy rules,
produces shadow signals for paper validation before live admission.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from quant_nanggroe.engine.shadow.extractor import ExtractedRule, ExtractedStrategy, StrategyExtractor

logger = logging.getLogger(__name__)


@dataclass
class ShadowSignal:
    """Signal from shadow scanner."""
    strategy_id: str
    rule_id: str
    symbol: str
    direction: str  # 'long' or 'short'
    entry_price: float
    stop_loss: Optional[float]
    take_profit: Optional[float]
    confidence: float
    timestamp: datetime
    rule_text: str


@dataclass
class ShadowScanResult:
    """Result of scanning a symbol against a strategy."""
    strategy_id: str
    symbol: str
    signals: List[ShadowSignal]
    scan_time: datetime
    data_points: int


class ShadowScanner:
    """Shadow signal scanner.

    Takes extracted strategies and scans live market data to generate
    paper signals for validation. No live execution — observation only.
    """

    def __init__(self, extractor: Optional[StrategyExtractor] = None):
        self.extractor = extractor or StrategyExtractor()
        self._strategies: Dict[str, ExtractedStrategy] = {}
        self._scan_history: List[ShadowScanResult] = []

    def register_strategy(self, strategy: ExtractedStrategy) -> None:
        """Register an extracted strategy for scanning."""
        self._strategies[strategy.strategy_id] = strategy
        logger.info("Registered shadow strategy: %s (%d rules)", strategy.strategy_id, len(strategy.rules))

    def register_strategy_from_text(self, text: str) -> ExtractedStrategy:
        """Extract and register a strategy from text."""
        strategy = self.extractor.extract(text)
        is_valid, errors = self.extractor.validate_strategy(strategy)
        if not is_valid:
            logger.warning("Strategy validation failed: %s", errors)
        self.register_strategy(strategy)
        return strategy

    def scan_symbol(
        self,
        strategy_id: str,
        symbol: str,
        ohlcv: pd.DataFrame,
        current_price: float,
    ) -> ShadowScanResult:
        """Scan a symbol against a registered strategy.

        Args:
            strategy_id: ID of registered strategy
            symbol: Trading symbol
            ohlcv: DataFrame with columns [open, high, low, close, volume]
            current_price: Current market price

        Returns:
            ShadowScanResult with any generated signals
        """
        if strategy_id not in self._strategies:
            return ShadowScanResult(
                strategy_id=strategy_id,
                symbol=symbol,
                signals=[],
                scan_time=datetime.now(),
                data_points=len(ohlcv),
            )

        strategy = self._strategies[strategy_id]
        signals: List[ShadowSignal] = []

        for rule in strategy.rules:
            signal = self._evaluate_rule(strategy_id, rule, symbol, ohlcv, current_price)
            if signal:
                signals.append(signal)

        result = ShadowScanResult(
            strategy_id=strategy_id,
            symbol=symbol,
            signals=signals,
            scan_time=datetime.now(),
            data_points=len(ohlcv),
        )

        self._scan_history.append(result)
        return result

    def _evaluate_rule(
        self,
        strategy_id: str,
        rule: ExtractedRule,
        symbol: str,
        ohlcv: pd.DataFrame,
        current_price: float,
    ) -> Optional[ShadowSignal]:
        """Evaluate a single rule against market data."""
        if len(ohlcv) < 2:
            return None

        # Get latest values
        latest = ohlcv.iloc[-1]
        prev = ohlcv.iloc[-2]

        close = latest["close"]
        high = latest["high"]
        low = latest["low"]
        open_ = latest["open"]
        volume = latest["volume"]

        # Check entry conditions
        entry_met = self._check_conditions(rule.entry_conditions, ohlcv, close, high, low, open_, volume)
        if not entry_met:
            return None

        # Calculate SL/TP from exit conditions
        stop_loss = None
        take_profit = None

        for cond_name, cond_data in rule.exit_conditions.items():
            value = cond_data.get("value")
            if cond_name == "stop_loss" and value:
                if rule.direction == "long":
                    stop_loss = float(value)
                else:
                    stop_loss = float(value)
            elif cond_name == "take_profit" and value:
                if rule.direction == "long":
                    take_profit = float(value)
                else:
                    take_profit = float(value)

        # Default SL/TP if not specified (ATR-based)
        if stop_loss is None or take_profit is None:
            atr = self._calculate_atr(ohlcv, 14)
            if atr:
                if rule.direction == "long":
                    if stop_loss is None:
                        stop_loss = close - 2 * atr
                    if take_profit is None:
                        take_profit = close + 3 * atr
                else:
                    if stop_loss is None:
                        stop_loss = close + 2 * atr
                    if take_profit is None:
                        take_profit = close - 3 * atr

        return ShadowSignal(
            strategy_id=strategy_id,
            rule_id=rule.rule_id,
            symbol=symbol,
            direction=rule.direction,
            entry_price=close,
            stop_loss=stop_loss,
            take_profit=take_profit,
            confidence=rule.confidence,
            timestamp=datetime.now(),
            rule_text=rule.human_text,
        )

    def _check_conditions(
        self,
        conditions: Dict[str, Dict],
        ohlcv: pd.DataFrame,
        close: float,
        high: float,
        low: float,
        open_: float,
        volume: float,
    ) -> bool:
        """Check if all entry conditions are met."""
        if not conditions:
            return False

        for indicator, cond_data in conditions.items():
            operator = cond_data.get("operator", "gt")
            value = cond_data.get("value")

            if indicator == "rsi":
                rsi = self._calculate_rsi(ohlcv, 14)
                if rsi is None:
                    return False
                if operator == "lt" and rsi >= value:
                    return False
                if operator == "gt" and rsi <= value:
                    return False

            elif indicator in ("sma_cross_above", "sma_cross_below"):
                period = int(value) if isinstance(value, (int, float)) else 20
                sma = self._calculate_sma(ohlcv, period)
                if sma is None:
                    return False
                prev_close = ohlcv.iloc[-2]["close"]
                if indicator == "sma_cross_above":
                    if not (prev_close <= sma and close > sma):
                        return False
                else:
                    if not (prev_close >= sma and close < sma):
                        return False

            elif indicator == "volume_ratio":
                avg_volume = ohlcv["volume"].rolling(20).mean().iloc[-1]
                if avg_volume == 0:
                    return False
                ratio = volume / avg_volume
                if operator == "gt" and ratio <= value:
                    return False

            elif indicator == "macd_crossover":
                macd, signal = self._calculate_macd(ohlcv)
                if macd is None or signal is None:
                    return False
                prev_macd = self._calculate_macd(ohlcv.iloc[:-1])[0]
                if prev_macd is None:
                    return False
                if operator == "gt":
                    if not (prev_macd <= signal and macd > signal):
                        return False
                else:
                    if not (prev_macd >= signal and macd < signal):
                        return False

            elif indicator in ("breakout_above", "breakdown_below"):
                level = float(value)
                if indicator == "breakout_above" and high <= level:
                    return False
                if indicator == "breakdown_below" and low >= level:
                    return False

            elif indicator in ("support", "resistance"):
                level = float(value)
                tolerance = 0.001 * close  # 0.1% tolerance
                if abs(close - level) > tolerance:
                    return False

        return True

    def _calculate_rsi(self, ohlcv: pd.DataFrame, period: int = 14) -> Optional[float]:
        """Calculate RSI."""
        if len(ohlcv) < period + 1:
            return None
        delta = ohlcv["close"].diff()
        gain = delta.where(delta > 0, 0).rolling(period).mean()
        loss = -delta.where(delta < 0, 0).rolling(period).mean()
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))
        return float(rsi.iloc[-1]) if not np.isnan(rsi.iloc[-1]) else None

    def _calculate_sma(self, ohlcv: pd.DataFrame, period: int) -> Optional[float]:
        """Calculate SMA."""
        if len(ohlcv) < period:
            return None
        sma = ohlcv["close"].rolling(period).mean()
        return float(sma.iloc[-1]) if not np.isnan(sma.iloc[-1]) else None

    def _calculate_macd(self, ohlcv: pd.DataFrame) -> tuple[Optional[float], Optional[float]]:
        """Calculate MACD and signal line."""
        if len(ohlcv) < 26:
            return None, None
        ema12 = ohlcv["close"].ewm(span=12, adjust=False).mean()
        ema26 = ohlcv["close"].ewm(span=26, adjust=False).mean()
        macd_line = ema12 - ema26
        signal_line = macd_line.ewm(span=9, adjust=False).mean()
        return (
            float(macd_line.iloc[-1]) if not np.isnan(macd_line.iloc[-1]) else None,
            float(signal_line.iloc[-1]) if not np.isnan(signal_line.iloc[-1]) else None,
        )

    def _calculate_atr(self, ohlcv: pd.DataFrame, period: int = 14) -> Optional[float]:
        """Calculate ATR."""
        if len(ohlcv) < period + 1:
            return None
        high = ohlcv["high"]
        low = ohlcv["low"]
        close = ohlcv["close"]

        tr1 = high - low
        tr2 = abs(high - close.shift(1))
        tr3 = abs(low - close.shift(1))

        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        atr = tr.rolling(period).mean()
        return float(atr.iloc[-1]) if not np.isnan(atr.iloc[-1]) else None

    def scan_all_symbols(
        self,
        strategy_id: str,
        market_data: Dict[str, pd.DataFrame],
        current_prices: Dict[str, float],
    ) -> List[ShadowScanResult]:
        """Scan all symbols against a strategy."""
        results: List[ShadowScanResult] = []
        for symbol, ohlcv in market_data.items():
            if symbol in current_prices:
                result = self.scan_symbol(strategy_id, symbol, ohlcv, current_prices[symbol])
                results.append(result)
        return results

    def get_signals_summary(self, strategy_id: str, hours: int = 24) -> Dict:
        """Get summary of signals for a strategy in the last N hours."""
        cutoff = datetime.now().timestamp() - (hours * 3600)
        recent = [r for r in self._scan_history if r.scan_time.timestamp() > cutoff and r.strategy_id == strategy_id]

        total_signals = sum(len(r.signals) for r in recent)
        long_signals = sum(1 for r in recent for s in r.signals if s.direction == "long")
        short_signals = sum(1 for r in recent for s in r.signals if s.direction == "short")

        return {
            "strategy_id": strategy_id,
            "hours": hours,
            "scans": len(recent),
            "total_signals": total_signals,
            "long_signals": long_signals,
            "short_signals": short_signals,
        }


def scan_shadow_strategies(
    strategies_text: List[str],
    market_data: Dict[str, pd.DataFrame],
    current_prices: Dict[str, float],
) -> List[ShadowScanResult]:
    """Convenience function to extract and scan multiple strategies."""
    scanner = ShadowScanner()
    all_results: List[ShadowScanResult] = []

    for text in strategies_text:
        strategy = scanner.register_strategy_from_text(text)
        results = scanner.scan_all_symbols(strategy.strategy_id, market_data, current_prices)
        all_results.extend(results)

    return all_results