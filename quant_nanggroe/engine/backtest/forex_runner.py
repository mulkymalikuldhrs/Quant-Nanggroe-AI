"""Forex-specific backtest runner with pip-spread costs and intrabar SL/TP.

This is deliberately separate from ``BacktestEngine(market=FOREX)``: that
engine applies percent-of-notional commission/slippage, which is not a forex
cost model. Here the rule provider is :class:`ForexEngine`, whose
``apply_slippage_for_symbol`` charges half the pair spread plus the configured
slippage in pips.

Execution semantics:
- A decision observed on bar ``t`` is executed at bar ``t+1`` open.
- SL/TP are checked intrabar against high/low after entry.
- If SL and TP are both touched in the same bar, SL wins (conservative).
- Every fill pays adverse spread+slippage, including take-profit fills.
- Swap is disabled by default; evidence must state that overnight financing
  is not modelled.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from quant_nanggroe.engine.backtest.engines.forex_engine import ForexEngine
from quant_nanggroe.engine.fx_symbols import normalize_fx_symbol


@dataclass(frozen=True)
class ForexBacktestConfig:
    initial_capital: float = 100_000.0
    units: float = 100_000.0
    leverage: float = 30.0
    slippage_pips: float = 0.3
    spread_pips_override: Optional[float] = None
    bars_per_year: Optional[float] = None
    allow_short: bool = True
    conservative_same_bar: bool = True
    swap_enabled: bool = False


@dataclass(frozen=True)
class ForexTrade:
    symbol: str
    direction: int
    entry_time: pd.Timestamp
    exit_time: pd.Timestamp
    entry_mid: float
    exit_mid: float
    entry_price: float
    exit_price: float
    size: float
    stop_loss: Optional[float]
    take_profit: Optional[float]
    gross_pnl: float
    net_pnl: float
    costs: float
    exit_reason: str
    holding_bars: int

    def as_dict(self) -> Dict[str, Any]:
        payload = asdict(self)
        payload["entry_time"] = self.entry_time.isoformat()
        payload["exit_time"] = self.exit_time.isoformat()
        return payload


@dataclass
class ForexBacktestResult:
    symbol: str
    trades: List[ForexTrade]
    equity_curve: pd.Series
    metrics: Dict[str, Any]
    config: Dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "symbol": self.symbol,
            "metrics": self.metrics,
            "trades": [trade.as_dict() for trade in self.trades],
            "config": self.config,
        }


class ForexRunner:
    """Run one instrument at a time with a fixed unit size."""

    def __init__(self, symbol: str, config: Optional[ForexBacktestConfig] = None) -> None:
        self.symbol = normalize_fx_symbol(symbol)
        self.config = config or ForexBacktestConfig()
        engine_config: Dict[str, Any] = {
            "initial_cash": self.config.initial_capital,
            "leverage": self.config.leverage,
            "lot_size": self.config.units,
            "swap_enabled": self.config.swap_enabled,
            "slippage_pips": self.config.slippage_pips,
        }
        if self.config.spread_pips_override is not None:
            engine_config["spread_pips_override"] = self.config.spread_pips_override
        self.engine = ForexEngine(engine_config)

    # ── public API ───────────────────────────────────────────────────────

    def run(self, prices: pd.DataFrame, signals: pd.DataFrame | pd.Series) -> ForexBacktestResult:
        bars = self._prepare_prices(prices)
        sig = self._prepare_signals(signals, bars.index)

        cash = float(self.config.initial_capital)
        closed_net = 0.0
        position: Optional[Dict[str, Any]] = None
        trades: List[ForexTrade] = []
        equity_values: List[float] = []

        for i in range(len(bars)):
            bar = bars.iloc[i]
            ts = bars.index[i]
            open_mid = float(bar["open"])
            high = float(bar["high"])
            low = float(bar["low"])
            close_mid = float(bar["close"])

            desired = 0
            sl_value = None
            tp_value = None
            if i > 0:
                row = sig.iloc[i - 1]
                desired = self._direction(row.get("signal", 0.0))
                sl_value = self._maybe_float(row.get("stop_loss"))
                tp_value = self._maybe_float(row.get("take_profit"))

            # 1. A signal at t-1 can close/reverse the position at t open.
            if position is not None:
                if desired == 0 or desired != position["direction"]:
                    exit_mid = open_mid
                    exit_price = self._adverse_fill(exit_mid, -position["direction"])
                    trade = self._close(position, ts, i, exit_mid, exit_price, "signal")
                    trades.append(trade)
                    closed_net += trade.net_pnl
                    position = None

            # 2. An existing position is exposed to this bar's SL/TP.
            if position is not None:
                hit = self._bracket_hit(position, open_mid, high, low)
                if hit is not None:
                    exit_mid, reason = hit
                    exit_price = self._adverse_fill(exit_mid, -position["direction"])
                    trade = self._close(position, ts, i, exit_mid, exit_price, reason)
                    trades.append(trade)
                    closed_net += trade.net_pnl
                    position = None

            # 3. Open a new position at this bar's open.
            if position is None and desired != 0:
                if desired < 0 and not self.config.allow_short:
                    desired = 0
                if desired != 0:
                    entry_price = self._adverse_fill(open_mid, desired)
                    stop_loss = self._valid_stop(desired, open_mid, sl_value)
                    take_profit = self._valid_target(desired, open_mid, tp_value)
                    position = {
                        "direction": desired,
                        "entry_time": ts,
                        "entry_bar": i,
                        "entry_mid": open_mid,
                        "entry_price": entry_price,
                        "size": float(self.config.units),
                        "stop_loss": stop_loss,
                        "take_profit": take_profit,
                    }
                    # The entry bar can still hit SL/TP after the open.
                    hit = self._bracket_hit(position, open_mid, high, low)
                    if hit is not None:
                        exit_mid, reason = hit
                        exit_price = self._adverse_fill(exit_mid, -desired)
                        trade = self._close(position, ts, i, exit_mid, exit_price, reason)
                        trades.append(trade)
                        closed_net += trade.net_pnl
                        position = None

            # 4. Mark to market at the close.
            if position is None:
                equity_values.append(cash + closed_net)
            else:
                unrealized_net = position["direction"] * position["size"] * (
                    close_mid - position["entry_price"]
                )
                exit_slip = abs(
                    self._adverse_fill(close_mid, -position["direction"]) - close_mid
                )
                estimated_exit_cost = exit_slip * position["size"]
                equity_values.append(cash + closed_net + unrealized_net - estimated_exit_cost)

        # 5. Force-close any open position at the final close.
        if position is not None:
            last_close = float(bars["close"].iloc[-1])
            ts = bars.index[-1]
            exit_price = self._adverse_fill(last_close, -position["direction"])
            trade = self._close(position, ts, len(bars) - 1, last_close, exit_price, "end_of_data")
            trades.append(trade)
            closed_net += trade.net_pnl
            position = None
            if equity_values:
                equity_values[-1] = cash + closed_net

        equity = pd.Series(equity_values, index=bars.index, name="equity")
        metrics = self._metrics(trades, equity, bars.index)
        return ForexBacktestResult(
            symbol=self.symbol,
            trades=trades,
            equity_curve=equity,
            metrics=metrics,
            config=asdict(self.config),
        )

    # ── preparation ──────────────────────────────────────────────────────

    @staticmethod
    def _prepare_prices(prices: pd.DataFrame) -> pd.DataFrame:
        if not isinstance(prices, pd.DataFrame):
            raise TypeError("prices must be a DataFrame")
        frame = prices.copy()
        frame.columns = [str(col).lower() for col in frame.columns]
        required = {"open", "high", "low", "close"}
        missing = required - set(frame.columns)
        if missing:
            raise ValueError(f"prices missing columns: {sorted(missing)}")
        frame.index = pd.to_datetime(frame.index)
        frame = frame[~frame.index.duplicated(keep="last")].sort_index()
        frame = frame[["open", "high", "low", "close"]].astype(float)
        frame = frame.dropna()
        if frame.empty:
            raise ValueError("prices are empty after cleaning")
        bad = (frame["high"] < frame["low"]) | (frame["high"] < frame[["open", "close"]].max(axis=1)) | (
            frame["low"] > frame[["open", "close"]].min(axis=1)
        )
        if bool(bad.any()):
            raise ValueError(f"prices contain {int(bad.sum())} invalid OHLC bars")
        return frame

    @staticmethod
    def _prepare_signals(signals: pd.DataFrame | pd.Series, index: pd.Index) -> pd.DataFrame:
        if isinstance(signals, pd.Series):
            frame = signals.to_frame(name="signal")
        elif isinstance(signals, pd.DataFrame):
            frame = signals.copy()
        else:
            raise TypeError("signals must be a Series or DataFrame")
        if "signal" not in frame.columns:
            raise ValueError("signals must contain a 'signal' column")
        for column in ("stop_loss", "take_profit"):
            if column not in frame.columns:
                frame[column] = np.nan
        frame.index = pd.to_datetime(frame.index)
        frame = frame.reindex(index)
        frame["signal"] = frame["signal"].fillna(0.0)
        return frame[["signal", "stop_loss", "take_profit"]]

    # ── execution helpers ────────────────────────────────────────────────

    @staticmethod
    def _direction(value: Any) -> int:
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            return 0
        if not np.isfinite(numeric):
            return 0
        if numeric > 0:
            return 1
        if numeric < 0:
            return -1
        return 0

    @staticmethod
    def _maybe_float(value: Any) -> Optional[float]:
        if value is None:
            return None
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            return None
        return numeric if np.isfinite(numeric) else None

    def _adverse_fill(self, price: float, direction: int) -> float:
        return float(self.engine.apply_slippage_for_symbol(self.symbol, price, direction))

    @staticmethod
    def _valid_stop(direction: int, entry_mid: float, stop: Optional[float]) -> Optional[float]:
        if stop is None:
            return None
        if direction > 0 and stop < entry_mid:
            return stop
        if direction < 0 and stop > entry_mid:
            return stop
        return None

    @staticmethod
    def _valid_target(direction: int, entry_mid: float, target: Optional[float]) -> Optional[float]:
        if target is None:
            return None
        if direction > 0 and target > entry_mid:
            return target
        if direction < 0 and target < entry_mid:
            return target
        return None

    def _bracket_hit(
        self, position: Dict[str, Any], open_mid: float, high: float, low: float
    ) -> Optional[tuple[float, str]]:
        direction = position["direction"]
        stop = position["stop_loss"]
        target = position["take_profit"]

        if direction > 0:
            if stop is not None and open_mid <= stop:
                return open_mid, "stop_loss_gap"
            if target is not None and open_mid >= target:
                return target, "take_profit"
            stop_hit = stop is not None and low <= stop
            target_hit = target is not None and high >= target
        else:
            if stop is not None and open_mid >= stop:
                return open_mid, "stop_loss_gap"
            if target is not None and open_mid <= target:
                return target, "take_profit"
            stop_hit = stop is not None and high >= stop
            target_hit = target is not None and low <= target

        if stop_hit and target_hit:
            if self.config.conservative_same_bar:
                return stop, "stop_loss"
            return target, "take_profit"
        if stop_hit:
            return stop, "stop_loss"
        if target_hit:
            return target, "take_profit"
        return None

    @staticmethod
    def _gross_pnl(position: Dict[str, Any], exit_mid: float) -> float:
        return position["direction"] * position["size"] * (exit_mid - position["entry_mid"])

    def _close(
        self,
        position: Dict[str, Any],
        exit_time: pd.Timestamp,
        exit_bar: int,
        exit_mid: float,
        exit_price: float,
        reason: str,
    ) -> ForexTrade:
        direction = position["direction"]
        size = position["size"]
        gross = direction * size * (exit_mid - position["entry_mid"])
        net = direction * size * (exit_price - position["entry_price"])
        return ForexTrade(
            symbol=self.symbol,
            direction=direction,
            entry_time=position["entry_time"],
            exit_time=exit_time,
            entry_mid=position["entry_mid"],
            exit_mid=exit_mid,
            entry_price=position["entry_price"],
            exit_price=exit_price,
            size=size,
            stop_loss=position["stop_loss"],
            take_profit=position["take_profit"],
            gross_pnl=float(gross),
            net_pnl=float(net),
            costs=float(gross - net),
            exit_reason=reason,
            holding_bars=int(exit_bar - position["entry_bar"]),
        )

    # ── metrics ──────────────────────────────────────────────────────────

    def _metrics(
        self, trades: List[ForexTrade], equity: pd.Series, index: pd.Index
    ) -> Dict[str, Any]:
        net = np.array([trade.net_pnl for trade in trades], dtype=float)
        gross = np.array([trade.gross_pnl for trade in trades], dtype=float)
        wins = net[net > 0]
        losses = net[net < 0]
        gross_wins = gross[gross > 0]
        gross_losses = gross[gross < 0]

        def pf(positive: np.ndarray, negative: np.ndarray) -> Optional[float]:
            if len(negative) == 0:
                return None
            return float(positive.sum() / abs(negative.sum()))

        equity_values = equity.to_numpy(dtype=float)
        peak = np.maximum.accumulate(equity_values) if len(equity_values) else np.array([])
        drawdowns = (equity_values - peak) / peak if len(equity_values) else np.array([])
        returns = np.diff(equity_values) / equity_values[:-1] if len(equity_values) > 1 else np.array([])

        bars_per_year = self.config.bars_per_year or self._infer_bars_per_year(index)
        sharpe = None
        if len(returns) > 1 and float(np.std(returns, ddof=1)) > 0:
            sharpe = float(np.mean(returns) / np.std(returns, ddof=1) * np.sqrt(bars_per_year))

        years = 0.0
        if len(index) > 1:
            years = (index[-1] - index[0]).total_seconds() / (365.25 * 24 * 3600)
        total_return = float(equity_values[-1] / self.config.initial_capital - 1) if len(equity_values) else 0.0
        cagr = None
        if years > 0 and equity_values[-1] > 0:
            cagr = float((equity_values[-1] / self.config.initial_capital) ** (1 / years) - 1)

        return {
            "total_trades": int(len(trades)),
            "net_pnl": float(net.sum()) if len(net) else 0.0,
            "gross_pnl": float(gross.sum()) if len(gross) else 0.0,
            "costs": float(gross.sum() - net.sum()) if len(net) else 0.0,
            "net_profit_factor": pf(wins, losses),
            "gross_profit_factor": pf(gross_wins, gross_losses),
            "win_rate": float(len(wins) / len(net)) if len(net) else None,
            "avg_trade_net": float(net.mean()) if len(net) else None,
            "avg_win": float(wins.mean()) if len(wins) else None,
            "avg_loss": float(losses.mean()) if len(losses) else None,
            "max_drawdown": float(drawdowns.min()) if len(drawdowns) else None,
            "sharpe_ratio": sharpe,
            "total_return": total_return,
            "cagr": cagr,
            "exposure_pct": float(
                sum(1 for trade in trades for _ in range(trade.holding_bars)) / max(len(index), 1)
            ),
            "bars": int(len(index)),
            "start": index[0].isoformat() if len(index) else None,
            "end": index[-1].isoformat() if len(index) else None,
            "bars_per_year": bars_per_year,
        }

    @staticmethod
    def _infer_bars_per_year(index: pd.Index) -> float:
        if len(index) < 2:
            return 6240.0
        deltas = pd.Series(index).diff().dropna().dt.total_seconds()
        median_hours = float(deltas.median()) / 3600 if len(deltas) else 1.0
        if median_hours >= 20:
            return 260.0
        return 6240.0
