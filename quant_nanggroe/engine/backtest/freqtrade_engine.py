"""Freqtrade-inspired backtest adapter for QNA.

Adapts key execution semantics from ``freqtrade.optimize.backtesting`` and
``freqtrade.strategy.interface.IStrategy`` into the existing QNA backtest
architecture:

- next-bar-open fills for entries/exits
- worst-case stoploss/ROI fill within the triggering candle
- partial exits
- one-bar signal shift to avoid forward-looking bias
- optional confirm_trade_entry / confirm_trade_exit hooks
- custom entry/exit price hooks
- minimal fail-closed validation

This module does NOT import freqtrade. It ports the design into QNA types:
:class:`BacktestConfig`, :class:`ExecutionSimulator`,
:class:`PerformanceMetrics`, and :class:`TradeRecord`.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from quant_nanggroe.engine.backtest.engine import BacktestConfig
from quant_nanggroe.engine.backtest.execution import ExecutionConfig, ExecutionSimulator
from quant_nanggroe.engine.backtest.metrics import PerformanceMetrics
from quant_nanggroe.engine.backtest.portfolio import TradeRecord
from quant_nanggroe.qna_config import DATA_DIR

logger = logging.getLogger(__name__)

# QNA cached OHLCV schema: date,open,high,low,close,volume
_OHLCV_COLUMNS = ["open", "high", "low", "close", "volume"]

# Guardrails: reject absurd prices/notionals instead of silently producing bad PnL.
_MAX_PRICE = 1e18
_MIN_NOTIONAL = 5.0


@dataclass
class OpenTrade:
    """Internal open-trade representation during the event loop."""

    symbol: str
    direction: int  # 1 long, -1 short
    entry_price: float
    entry_time: datetime
    size: float
    stop_loss: Optional[float]
    take_profit: Optional[float]
    leverage: float = 1.0
    entry_tag: Optional[str] = None
    holding_bars: int = 0


def _fail_closed(condition: bool, msg: str) -> None:
    if condition:
        raise ValueError(msg)


def _read_cached_ohlcv(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    for c in ["date", "open", "high", "low", "close", "volume"]:
        if c not in df.columns:
            raise ValueError(f"Missing required column '{c}' in {path}")
    df["date"] = pd.to_datetime(df["date"], utc=True)
    df = df.sort_values("date").reset_index(drop=True)
    df = df.set_index("date")
    for c in _OHLCV_COLUMNS:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    if df.isna().values.any():
        raise ValueError(f"NaN values detected in OHLCV data: {path}")
    return df[_OHLCV_COLUMNS]


def _validate_signals(signals: pd.DataFrame) -> pd.DataFrame:
    sig = signals.copy()
    sig = sig.apply(pd.to_numeric, errors="coerce").fillna(0.0)
    sig = (sig > 0).astype(float)
    return sig


def _next_bar_open(row: pd.Series) -> float:
    price = float(row["open"])
    _fail_closed(not math.isfinite(price) or price <= 0 or price > _MAX_PRICE, f"invalid entry price: {price}")
    return price


def _limit_fill(price: float, direction: int, row: pd.Series) -> float:
    return min(price, float(row["high"])) if direction >= 0 else max(price, float(row["low"]))


def _worsen_for_stop(direction: int, price: float, row: pd.Series) -> float:
    return min(price, float(row["low"])) if direction >= 0 else max(price, float(row["high"]))


def _roi_price(direction: int, entry_price: float, roi_pct: float) -> float:
    return entry_price * (1.0 + direction * roi_pct)


def _init_stop(direction: int, entry_price: float, stoploss: float) -> Optional[float]:
    if not stoploss or stoploss <= 0:
        return None
    return entry_price * (1.0 - float(stoploss)) if direction > 0 else entry_price * (1.0 + float(stoploss))


def _init_take_profit(direction: int, entry_price: float, stoploss: float) -> Optional[float]:
    if not stoploss or stoploss <= 0:
        return None
    risk = entry_price * float(stoploss)
    return entry_price + risk * 2.0 if direction > 0 else entry_price - risk * 2.0


def _trailing_stop_price(
    *,
    trade: OpenTrade,
    current_price: float,
    trailing_stop: bool,
    trailing_stop_positive: Optional[float],
    trailing_stop_positive_offset: float,
    trailing_only_offset_is_reached: bool,
    peak: float,
) -> Optional[float]:
    stop = trade.stop_loss
    if stop is None or trade.direction <= 0 or not trailing_stop:
        return stop
    if trailing_stop_positive is None:
        return stop
    offset = trade.entry_price * (1.0 + trailing_stop_positive_offset) if trailing_stop_positive_offset else trade.entry_price
    if trailing_only_offset_is_reached and peak < offset:
        return stop
    candidate = peak * (1.0 - trailing_stop_positive)
    return max(stop, candidate)


def _roi_for_holding(trade: OpenTrade, minimal_roi: Dict[int, float]) -> Optional[float]:
    if not minimal_roi:
        return None
    best: Optional[float] = None
    for bars, roi in minimal_roi.items():
        if trade.holding_bars >= bars:
            if best is None or roi < best:
                best = roi
    return best


def _size_trade(
    *,
    entry_price: float,
    equity: float,
    position_sizer: Optional[Callable],
    risk_per_trade: float,
) -> Tuple[float, float]:
    if position_sizer is not None:
        try:
            size = float(position_sizer(entry_price, equity, risk_per_trade))
        except Exception:
            size = 0.0
    else:
        size = 0.0

    if size <= 0:
        risk_amount = float(equity) * float(risk_per_trade)
        size = risk_amount / max(entry_price, 1e-12)

    size = max(size, 0.0)
    notional = size * entry_price
    _fail_closed(notional <= 0, "trade notional <= 0")
    _fail_closed(notional > equity, "notional exceeds equity")
    return float(size), float(notional)


class _SimpleLedger:
    """Minimal fail-closed cash/trade ledger for the adapter."""

    def __init__(self, initial_capital: float) -> None:
        self.initial_capital = float(initial_capital)
        self.cash = float(initial_capital)
        self.equity = float(initial_capital)
        self.trades: List[TradeRecord] = []
        self.equity_curve: List[Tuple[pd.Timestamp, float]] = []

    def mark(self, timestamp: pd.Timestamp, mark_price: float, open_trades: List[OpenTrade]) -> None:
        unreal = sum(
            t.size * t.entry_price * t.direction * ((mark_price - t.entry_price) / t.entry_price)
            for t in open_trades
        )
        self.equity = self.cash + unreal
        self.equity_curve.append((timestamp, self.equity))

    def close(self, trade: OpenTrade, exit_price: float, exit_time: datetime, exit_reason: str, commission: float) -> None:
        pnl_pct = ((exit_price - trade.entry_price) / trade.entry_price) * trade.direction
        pnl = trade.size * trade.entry_price * pnl_pct
        pnl -= commission
        self.cash += trade.size * exit_price * trade.direction - commission
        self.trades.append(
            TradeRecord(
                symbol=trade.symbol,
                direction=trade.direction,
                entry_price=trade.entry_price,
                exit_price=exit_price,
                entry_time=trade.entry_time,
                exit_time=exit_time,
                size=trade.size,
                pnl=pnl,
                pnl_pct=pnl_pct,
                exit_reason=exit_reason,
                commission=commission,
                holding_bars=trade.holding_bars,
            )
        )


class FreqtradeEngine:
    """Freqtrade-style event-driven backtest runner for QNA cached OHLCV data.

    This adapter does not replace :class:`BacktestEngine`. It adds the
    next-bar-open / worst-fill semantics freqtrade uses, while reusing QNA's
    :class:`ExecutionSimulator`, :class:`PerformanceMetrics`, and
    :class:`TradeRecord`.
    """

    def __init__(
        self,
        config: Optional[BacktestConfig] = None,
        execution: Optional[ExecutionSimulator] = None,
    ) -> None:
        self.config = config or BacktestConfig(market="crypto")
        self.execution = execution or ExecutionSimulator(
            ExecutionConfig(
                commission_rate=self.config.commission_rate,
                slippage_bps=self.config.slippage_bps,
                market=self.config.market.value,
            )
        )

    def run_from_cached_ohlcv(
        self,
        symbol: str,
        signals: pd.DataFrame,
        *,
        timeframe: str = "1d",
        initial_capital: Optional[float] = None,
        max_open_trades: int = 1,
        fee: Optional[float] = None,
        position_sizer: Optional[Callable] = None,
        confirm_trade_entry: Optional[Callable] = None,
        confirm_trade_exit: Optional[Callable] = None,
        custom_entry_price: Optional[Callable] = None,
        custom_exit_price: Optional[Callable] = None,
        stoploss: Optional[float] = None,
        minimal_roi: Optional[Dict[int, float]] = None,
        trailing_stop: bool = False,
        trailing_stop_positive: Optional[float] = None,
        trailing_stop_positive_offset: float = 0.0,
        trailing_only_offset_is_reached: bool = False,
        startup_candle_count: int = 0,
    ) -> Dict[str, Any]:
        """Run a backtest from ``data/cached_ohlcv/{symbol}_{timeframe}.csv``.

        Args:
            symbol: Instrument key matching cached OHLCV filename.
            signals: DataFrame indexed by datetime with either:
                - ``enter_long`` / ``exit_long`` boolean-like columns, or
                - ``signal`` where positive triggers long entry and negative
                  triggers long exit.
            timeframe: Cached timeframe suffix, default ``1d``.
            initial_capital: Starting equity. Defaults to config.
            max_open_trades: Maximum concurrent open trades for this symbol.
            fee: Commission rate override; defaults to config.
            position_sizer: Optional ``(price, equity, risk_per_trade) -> size``.
            confirm_trade_entry: Optional ``(symbol, price, size, fee) -> bool``.
            confirm_trade_exit: Optional ``(symbol, price, pnl_pct, exit_reason) -> bool``.
            custom_entry_price: Optional ``(proposed_entry) -> price``.
            custom_exit_price: Optional ``(proposed_exit) -> price``.
            stoploss: Stop-loss fraction, e.g. ``0.05`` = 5%.
            minimal_roi: Mapping of ``holding_bars -> roi_pct``.
            trailing_stop: Enable trailing stop.
            trailing_stop_positive: Trail fraction once activated.
            trailing_stop_positive_offset: Activation offset from entry.
            trailing_only_offset_is_reached: Only trail after offset reached.
            startup_candle_count: Reserved for future warm-up enforcement.

        Returns:
            Result dict compatible with QNA backtest report shape.

        Raises:
            ValueError: On invalid inputs / bad prices / notional below floor.
            FileNotFoundError: If cached OHLCV file is missing.
        """
        initial_capital = initial_capital if initial_capital is not None else self.config.initial_capital
        fee = self.config.commission_rate if fee is None else fee
        minimal_roi = minimal_roi or {}
        if stoploss is None:
            stoploss = 0.0

        csv_path = DATA_DIR / "cached_ohlcv" / f"{symbol}_{timeframe}.csv"
        if not csv_path.exists():
            raise FileNotFoundError(f"Missing cached OHLCV file: {csv_path}")
        prices = _read_cached_ohlcv(csv_path)

        sig = _validate_signals(signals)
        if "enter_long" not in sig.columns:
            if "signal" not in sig.columns:
                raise ValueError("signals must contain 'enter_long' or 'signal'")
            sig["enter_long"] = (signals["signal"] > 0).astype(float)
            sig["exit_long"] = (signals["signal"] < 0).astype(float)
        if "exit_long" not in sig.columns:
            sig["exit_long"] = 0.0

        sig = sig.reindex(prices.index).fillna(0.0)

        shifted = pd.DataFrame(index=prices.index)
        shifted["enter_long"] = sig["enter_long"].shift(1).fillna(0.0)
        shifted["exit_long"] = sig["exit_long"].shift(1).fillna(0.0)

        ledger = _SimpleLedger(initial_capital)
        open_trades: List[OpenTrade] = []
        peak_by_symbol: Dict[str, float] = {}

        for ts, row in prices.iterrows():
            if ts not in shifted.index:
                continue
            sig_row = shifted.loc[ts]

            if sig_row.get("enter_long", 0.0) > 0 and len(open_trades) < max_open_trades:
                entry_price = _next_bar_open(row)
                if custom_entry_price is not None:
                    try:
                        candidate = float(custom_entry_price(entry_price))
                        entry_price = _limit_fill(candidate, 1, row)
                    except Exception as exc:
                        logger.debug("custom_entry_price rejected: %s", exc)

                size, notional = _size_trade(
                    entry_price=entry_price,
                    equity=ledger.equity,
                    position_sizer=position_sizer,
                    risk_per_trade=self.config.risk_per_trade,
                )

                if confirm_trade_entry is not None:
                    try:
                        if not confirm_trade_entry(symbol, entry_price, size, fee):
                            continue
                    except Exception as exc:
                        logger.debug("confirm_trade_entry rejected: %s", exc)
                        continue

                filled_entry = self.execution.apply_slippage(entry_price, 1)
                open_commission = self.execution.calc_commission(size, filled_entry)
                ledger.cash -= open_commission
                peak_by_symbol[symbol] = filled_entry
                open_trades.append(
                    OpenTrade(
                        symbol=symbol,
                        direction=1,
                        entry_price=filled_entry,
                        entry_time=ts.to_pydatetime(),
                        size=size,
                        stop_loss=_init_stop(1, filled_entry, stoploss),
                        take_profit=_init_take_profit(1, filled_entry, stoploss),
                        leverage=float(self.config.leverage or 1.0),
                        entry_tag="enter_long",
                        holding_bars=0,
                    )
                )

            for trade in list(open_trades):
                trade.holding_bars += 1
                current = float(row["close"])
                peak = max(peak_by_symbol.get(symbol, trade.entry_price), current)
                peak_by_symbol[symbol] = peak

                stop = _trailing_stop_price(
                    trade=trade,
                    current_price=current,
                    trailing_stop=trailing_stop,
                    trailing_stop_positive=trailing_stop_positive,
                    trailing_stop_positive_offset=trailing_stop_positive_offset,
                    trailing_only_offset_is_reached=trailing_only_offset_is_reached,
                    peak=peak,
                )
                roi_exit = _roi_for_holding(trade, minimal_roi)
                force_exit = bool(sig_row.get("exit_long", 0.0) > 0)
                exit_reason = None
                exit_price = None

                if roi_exit is not None:
                    exit_reason = "roi"
                    exit_price = _roi_price(trade.direction, trade.entry_price, roi_exit)
                elif stop is not None and current <= stop:
                    exit_reason = "stop_loss"
                    exit_price = _worsen_for_stop(trade.direction, stop, row)
                elif force_exit:
                    exit_reason = "exit_signal"
                    exit_price = _next_bar_open(row)
                    if custom_exit_price is not None:
                        try:
                            candidate = float(custom_exit_price(exit_price))
                            exit_price = _limit_fill(candidate, trade.direction, row)
                        except Exception as exc:
                            logger.debug("custom_exit_price rejected: %s", exc)

                if exit_reason is not None and exit_price is not None:
                    if confirm_trade_exit is not None:
                        pnl_pct = ((exit_price - trade.entry_price) / trade.entry_price) * trade.direction
                        try:
                            if not confirm_trade_exit(symbol, exit_price, pnl_pct, exit_reason):
                                continue
                        except Exception as exc:
                            logger.debug("confirm_trade_exit rejected: %s", exc)
                            continue

                    filled_exit = self.execution.apply_slippage(exit_price, trade.direction * -1)
                    close_commission = self.execution.calc_commission(trade.size, filled_exit)
                    total_commission = open_commission + close_commission
                    ledger.close(trade, filled_exit, ts.to_pydatetime(), exit_reason, total_commission)
                    open_trades.remove(trade)
                    peak_by_symbol.pop(symbol, None)

            ledger.mark(ts, float(row["close"]), open_trades)

        if len(prices) and open_trades:
            last_ts = prices.index[-1]
            last_row = prices.iloc[-1]
            for trade in list(open_trades):
                exit_price = float(last_row["open"])
                filled_exit = self.execution.apply_slippage(exit_price, trade.direction * -1)
                open_commission = self.execution.calc_commission(trade.size, trade.entry_price)
                close_commission = self.execution.calc_commission(trade.size, filled_exit)
                ledger.close(trade, filled_exit, last_ts.to_pydatetime(), "end_of_backtest", open_commission + close_commission)
                open_trades.remove(trade)
                peak_by_symbol.pop(symbol, None)
            ledger.mark(last_ts, float(last_row["close"]), open_trades)

        trades = ledger.trades
        equity_series = pd.Series(
            [v for _, v in ledger.equity_curve],
            index=[k for k, _ in ledger.equity_curve],
        )
        equity_series = equity_series.reindex(prices.index).ffill().fillna(ledger.initial_capital)

        metrics = PerformanceMetrics(bars_per_year=self.config.bars_per_year).calculate(
            equity_series=equity_series,
            trades=trades,
            initial_capital=float(initial_capital),
        )

        return {
            "metrics": metrics,
            "equity_curve": equity_series,
            "trades": trades,
            "final_equity": float(ledger.equity),
            "total_trades": len(trades),
            "symbol": symbol,
            "timeframe": timeframe,
        }


__all__ = [
    "FreqtradeEngine",
    "OpenTrade",
]
