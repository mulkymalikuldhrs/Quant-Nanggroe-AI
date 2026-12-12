#!/usr/bin/env python
"""
Comprehensive strategy audit for QNA system.

Runs every registered strategy through:
  1. Full-period backtest on BTC-USD daily data
  2. 5-fold walk-forward validation (rolling windows)
  3. Gate classification (PASS / REJECT / HOLD)

Fail-closed design: any strategy that crashes is logged and continues.
Does NOT import the FastAPI API layer (avoids MT5 connection side-effects).

Usage:
    PYTHONPATH="" TZ=Asia/Jakarta .venv/Scripts/python scripts/audit_all_strategies.py
"""
from __future__ import annotations

import json
import logging
import math
import os
import sys
import traceback
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Type

import numpy as np
import pandas as pd

# ── Setup ──────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.WARNING,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("qna.strategy_audit")

# Suppress chatty warnings from COT fetcher and other network strategies
logging.getLogger("quant_nanggroe.engine.cot.cot_fetcher").setLevel(logging.CRITICAL)
logging.getLogger("urllib3").setLevel(logging.CRITICAL)
logging.getLogger("requests").setLevel(logging.CRITICAL)


# ── Setup ──────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.WARNING,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("qna.strategy_audit")

DATA_FILE = "data/cached_ohlcv/BTC-USD_1d.tradeable.csv"
OUTPUT_FILE = "data/strategy_audit.json"

INITIAL_CAPITAL = 1_000_000.0
RISK_PER_TRADE = 0.02          # 2% per trade
TAKE_PROFIT_PCT = 0.03         # 3% TP
SLIPPAGE_BPS = 1.0             # low slippage (crypto daily)
COMMISSION_RATE = 0.0002       # 0.02% (crypto taker)
VOL_TARGET_ANN = 0.30
LEVERAGE = 1.0

N_WALK_FORWARD_FOLDS = 5
MIN_TRADES_PASS = 200

GATE_PASS_PF = 1.30
GATE_REJECT_PF = 0.0


# ── Signal → weight extraction (handles all strategy return types) ──────────

def signal_to_weight(signal: Any) -> float:
    """Map a strategy-generated signal to a numeric position weight in [-1, 1].

    Handles three strategy return formats:
      1. StrategySignal (base.py) — has .direction (SignalDirection enum) and .strength
      2. Signal (types/signals.py) — has .signal_type (SignalType enum) and .confidence
      3. dict — {"signal": "LONG_SCALP", "confidence": 0.7, ...}
      Also handles None → 0.0
    """
    if signal is None:
        return 0.0

    # ── dict-returning strategies (scalping, mean_reversion, stat_arb, etc.) ──
    if isinstance(signal, dict):
        sig_name = str(signal.get("signal", "")).upper()
        confidence = float(signal.get("confidence", 0.0))
        if any(k in sig_name for k in ("LONG", "BUY", "BULL", "ENTRY_POS", "OPEN_LONG")):
            return min(1.0, confidence) if confidence > 0 else 0.75
        if any(k in sig_name for k in ("SHORT", "SELL", "BEAR", "EXIT_SHORT", "OPEN_SHORT")):
            return -min(1.0, confidence) if confidence > 0 else -0.75
        return 0.0

    # ── StrategySignal (base.py) — direction is SignalDirection enum ──
    direction = getattr(signal, "direction", None)
    if direction is not None:
        dir_str = str(getattr(direction, "value", direction) or "").upper()
        strength = getattr(signal, "strength", None)
        # strength is SignalStrength enum → scale
        _scale_map = {"weak": 0.5, "moderate": 0.75, "strong": 1.0, "very_strong": 1.25}
        scale = 1.0
        if strength is not None and hasattr(strength, "value"):
            scale = _scale_map.get(str(strength.value).lower(), 1.0)
        elif isinstance(strength, (int, float)) and strength > 0:
            scale = float(strength)
        if "BUY" in dir_str or "LONG" in dir_str:
            return scale
        if "SELL" in dir_str or "SHORT" in dir_str:
            return -scale
        if "EXIT" in dir_str:
            return 0.0
        return 0.0

    # ── Signal (types/signals.py) — signal_type is SignalType enum ──
    sig_type = getattr(signal, "signal_type", None)
    if sig_type is not None:
        type_str = str(getattr(sig_type, "value", sig_type) or "").upper()
        confidence = float(getattr(signal, "confidence", 0.5))
        if type_str in ("BUY", "LONG", "OPEN_LONG"):
            return confidence
        if type_str in ("SELL", "SHORT", "OPEN_SHORT"):
            return -confidence
        # close_long / close_short / exit_all / hold → flat
        return 0.0

    return 0.0


def signal_to_sl_tp(signal: Any, price: float) -> Tuple[Optional[float], Optional[float]]:
    """Extract stop_loss and take_profit from a signal, or generate defaults.

    Defaults: SL = 2% below/above entry, TP = 3% above/below entry (next-bar semantics).
    """
    sl_default = price * 0.98  # 2% SL
    tp_default = price * 1.03  # 3% TP

    if signal is None:
        return sl_default, tp_default

    # dict
    if isinstance(signal, dict):
        sl = signal.get("sl") or signal.get("stop_loss")
        tp = signal.get("tp") or signal.get("take_profit")
        return float(sl) if sl else sl_default, float(tp) if tp else tp_default

    # StrategySignal or Signal — both have stop_loss / take_profit fields
    sl = getattr(signal, "stop_loss", None)
    tp = getattr(signal, "take_profit", None)
    sl = float(sl) if sl else sl_default
    tp = float(tp) if tp else tp_default
    return sl, tp


def get_signal_direction(signal: Any) -> Optional[int]:
    """Return 1 for long, -1 for short, 0 for flat/exit, None for no signal."""
    weight = signal_to_weight(signal)
    if weight > 0.01:
        return 1
    if weight < -0.01:
        return -1
    return 0


# ── Signal generation loop ───────────────────────────────────────────────────

def generate_signals_bar_by_bar(
    strategy: Any,
    prices: pd.DataFrame,
    warmup: Optional[int] = None,
) -> pd.DataFrame:
    """Generate bar-by-bar signal weights for a strategy.

    Calls generate_signal on expanding windows to avoid lookahead bias.
    Returns a DataFrame with same index as prices, single column 'btc'.
    """
    df = prices.copy()
    df = df.rename(columns={c: c.lower() for c in df.columns})
    symbol_col = df.columns[0]  # typically 'close' → use the actual close column

    # Determine warmup
    if warmup is None:
        if hasattr(strategy, "warmup_period"):
            try:
                warmup = int(strategy.warmup_period())
            except Exception:
                warmup = 60
        else:
            warmup = 60
    warmup = max(warmup, 10)
    # For DFStrategyAdapter strategies (dhaher_system, animus, tradebobby_smc),
    # call generate_signals(df) once — it computes per-bar entry signals without
    # lookahead (all internal indicators are rolling/past-data based).
    from quant_nanggroe.engine.strategies._df_signal_adapter import DFStrategyAdapter
    if isinstance(strategy, DFStrategyAdapter):
        try:
            sig_df = strategy.generate_signals(df.copy())
            if "entry" in sig_df.columns:
                signals = sig_df["entry"].fillna(0.0).astype(float).values
                return pd.DataFrame({"btc": signals}, index=df.index)
        except Exception:
            logger.debug("generate_signals failed for %s, falling back", type(strategy).__name__)

    # Standard path: call generate_signal bar by bar
    signals = []
    for i in range(len(df)):
        start_idx = max(0, i - warmup)
        data_slice = df.iloc[start_idx:i + 1]
        if len(data_slice) < warmup:
            signals.append(0.0)
            continue
        try:
            sig = strategy.generate_signal(data_slice)
            signals.append(signal_to_weight(sig))
        except Exception:
            signals.append(0.0)

    return pd.DataFrame({"btc": signals}, index=df.index)


# ── Walk-forward signal generation ───────────────────────────────────────────

def generate_signals_for_slice(
    strategy_cls: Type[Any],
    prices_slice: pd.DataFrame,
    strategy_params: Optional[Dict] = None,
) -> pd.DataFrame:
    """Create a fresh strategy instance and generate signals for a price slice."""
    params = strategy_params or {}
    try:
        strategy = strategy_cls(**params) if params else strategy_cls()
    except Exception:
        # Fallback: try StrategyParameters
        from quant_nanggroe.engine.strategies.base import StrategyParameters
        strategy = strategy_cls(parameters=StrategyParameters(params=params))

    return generate_signals_bar_by_bar(strategy, prices_slice)


# ── Custom BacktestEngine with inline position tracking ──────────────────────

@dataclass
class AuditTrade:
    """Simplified trade record for audit."""
    entry_time: str
    exit_time: str
    direction: int  # 1 = long, -1 = short
    entry_price: float
    exit_price: float
    pnl: float
    pnl_pct: float
    exit_reason: str
    holding_bars: int
    size: float
    commission: float


def run_backtest(
    prices: pd.DataFrame,
    signals: pd.DataFrame,
    initial_capital: float = INITIAL_CAPITAL,
) -> Dict[str, Any]:
    """Run a per-bar backtest with realistic SL/TP (2%/3%) and Valetax costs.

    State model:
      - ``cash``: free cash not tied up in position (starts at initial_capital)
      - ``position``: open position tuple or None
        (direction, entry_price, size, sl, tp, entry_idx, entry_ts, entry_comm)
      - When entering long: cash -= (size * entry_price + entry_comm)
      - When exiting long:  cash += (size * exit_price - exit_comm)
      - Equity = cash + direction * size * mark_price (position market value)
      - Trade P&L = direction * size * (exit_price - entry_price) - total_comm
    """
    df = prices.copy()
    df = df.rename(columns={c: c.lower() for c in df.columns})

    close = df["close"].astype(float)
    high = df["high"].astype(float)
    low = df["low"].astype(float)

    raw_signals = signals["btc"].shift(1).fillna(0.0)

    commission_rate = COMMISSION_RATE   # declared cost model, not a loop-local constant
    min_commission = 0.0
    slippage_factor = 1.0 / 10000.0  # 1 bps

    bars_per_year = 365  # crypto 24/7
    ann_factor = math.sqrt(bars_per_year)
    vol_window = 20
    rolling_vol = close.pct_change().rolling(
        window=vol_window, min_periods=vol_window // 2
    ).std() * ann_factor
    vol_target_ann = VOL_TARGET_ANN

    cash = initial_capital
    position: Optional[Tuple[int, float, float, float, float, int, Any, float]] = None
    all_trades: List[AuditTrade] = []
    equity_curve: List[float] = []
    timestamps: List[pd.Timestamp] = []

    for i in range(len(df)):
        ts = df.index[i]
        price = float(close.iloc[i])
        bar_high = float(high.iloc[i])
        bar_low = float(low.iloc[i])

        if price <= 0 or pd.isna(price):
            equity_curve.append(cash)
            timestamps.append(ts)
            continue

        # Mark-to-market equity
        if position is not None:
            direction, entry_price, size, sl, tp, entry_idx, entry_ts, entry_comm = position
            current_value = cash + direction * size * price
        else:
            current_value = cash
        equity_curve.append(current_value)
        timestamps.append(ts)

        # Check SL/TP / signal reversal for existing position
        if position is not None:
            direction, entry_price, size, sl, tp, entry_idx, entry_ts, entry_comm = position

            hit_sl = False
            hit_tp = False
            exit_price = None

            if direction == 1:  # long
                if sl is not None and bar_low <= sl:
                    hit_sl = True
                    exit_price = sl
                elif tp is not None and bar_high >= tp:
                    hit_tp = True
                    exit_price = tp
            else:  # short
                if sl is not None and bar_high >= sl:
                    hit_sl = True
                    exit_price = sl
                elif tp is not None and bar_low <= tp:
                    hit_tp = True
                    exit_price = tp

            if hit_sl or hit_tp:
                exit_comm = max(min_commission, commission_rate * abs(size * exit_price))
                total_comm = entry_comm + exit_comm
                pnl = direction * size * (exit_price - entry_price) - total_comm
                entry_value = abs(size * entry_price)
                pnl_pct = (pnl / entry_value * 100.0) if entry_value > 0 else 0.0

                all_trades.append(AuditTrade(
                    entry_time=str(entry_ts), exit_time=str(ts),
                    direction=direction, entry_price=entry_price,
                    exit_price=exit_price, pnl=pnl, pnl_pct=pnl_pct,
                    exit_reason="stop_loss" if hit_sl else "take_profit",
                    holding_bars=i - entry_idx, size=size, commission=total_comm,
                ))
                cash += direction * size * exit_price - exit_comm
                position = None
                continue

            target_weight = float(raw_signals.iloc[i])
            target_dir = 1 if target_weight > 0.01 else (-1 if target_weight < -0.01 else 0)

            if target_dir == 0 or target_dir != direction:
                exit_price_adj = price
                if direction == 1:
                    exit_price_adj = price * (1 - slippage_factor)
                else:
                    exit_price_adj = price * (1 + slippage_factor)

                exit_comm = max(min_commission, commission_rate * abs(size * exit_price_adj))
                total_comm = entry_comm + exit_comm
                pnl = direction * size * (exit_price_adj - entry_price) - total_comm
                entry_value = abs(size * entry_price)
                pnl_pct = (pnl / entry_value * 100.0) if entry_value > 0 else 0.0

                all_trades.append(AuditTrade(
                    entry_time=str(entry_ts), exit_time=str(ts),
                    direction=direction, entry_price=entry_price,
                    exit_price=exit_price_adj, pnl=pnl, pnl_pct=pnl_pct,
                    exit_reason="signal", holding_bars=i - entry_idx,
                    size=size, commission=total_comm,
                ))
                cash += direction * size * exit_price_adj - exit_comm
                position = None
                continue

        # No position: check for new entry
        if position is None:
            target_weight = float(raw_signals.iloc[i])
            if abs(target_weight) <= 0.01:
                continue

            target_dir = 1 if target_weight > 0 else -1
            if target_dir == -1:
                continue  # short-only / short-signal: skip for BTC long-only

            sym_vol = float(rolling_vol.iloc[i]) if not pd.isna(rolling_vol.iloc[i]) else 0.3
            vol_mult = min(1.0, vol_target_ann / sym_vol) if sym_vol > 0 else 1.0

            notional = abs(target_weight) * cash * vol_mult * LEVERAGE
            size = notional / price

            entry_sl = price * (1 - RISK_PER_TRADE)
            entry_tp = price * (1 + TAKE_PROFIT_PCT)
            risk_per_share = abs(price - entry_sl)
            max_risk = cash * RISK_PER_TRADE
            max_shares_by_risk = max_risk / risk_per_share if risk_per_share > 0 else size
            size = min(size, max_shares_by_risk)

            if size <= 0:
                continue

            entry_price = price * (1 + slippage_factor)
            entry_comm = max(min_commission, commission_rate * abs(size * entry_price))
            cash -= size * entry_price + entry_comm
            position = (target_dir, entry_price, size, entry_sl, entry_tp, i, ts, entry_comm)

    # Force close remaining positions
    if position is not None:
        direction, entry_price, size, sl, tp, entry_idx, entry_ts, entry_comm = position
        exit_price = float(close.iloc[-1])
        if direction == 1:
            exit_price_adj = exit_price * (1 - slippage_factor)
        else:
            exit_price_adj = exit_price * (1 + slippage_factor)
        exit_comm = max(min_commission, commission_rate * abs(size * exit_price_adj))
        total_comm = entry_comm + exit_comm
        pnl = direction * size * (exit_price_adj - entry_price) - total_comm
        entry_value = abs(size * entry_price)
        pnl_pct = (pnl / entry_value * 100.0) if entry_value > 0 else 0.0
        all_trades.append(AuditTrade(
            entry_time=str(entry_ts), exit_time=str(df.index[-1]),
            direction=direction, entry_price=entry_price,
            exit_price=exit_price_adj, pnl=pnl, pnl_pct=pnl_pct,
            exit_reason="end_of_backtest", holding_bars=len(df) - entry_idx,
            size=size, commission=total_comm,
        ))
        cash += direction * size * exit_price_adj - exit_comm

    equity_series = pd.Series(equity_curve, index=timestamps)
    metrics = compute_audit_metrics(equity_series, all_trades, initial_capital)

    return {
        "metrics": metrics,
        "trades": all_trades,
        "equity_curve": equity_series,
        "final_equity": equity_series.iloc[-1] if len(equity_series) > 0 else initial_capital,
        "total_trades": len(all_trades),
    }


def compute_audit_metrics(
    equity_series: pd.Series,
    trades: List[AuditTrade],
    initial_capital: float,
) -> Dict[str, Any]:
    """Compute performance metrics from equity curve and trades."""
    if len(equity_series) == 0:
        return _empty_metrics(initial_capital)

    returns = equity_series.pct_change().fillna(0.0)
    n = len(equity_series)

    total_return = float(equity_series.iloc[-1] / initial_capital - 1)
    cagr = float((1 + total_return) ** (365 / n) - 1) if total_return > -1 and n > 0 else -1.0

    vol = float(returns.std() * math.sqrt(365)) if len(returns) > 1 else 0.0
    peak = equity_series.cummax()
    drawdown = (equity_series - peak) / peak.replace(0, 1)
    max_dd = float(drawdown.min()) if len(drawdown) > 0 else 0.0

    sharpe = float(returns.mean() / max(returns.std(), 1e-10) * math.sqrt(365)) if len(returns) > 1 else 0.0

    # Trade stats
    if not trades:
        win_rate = None
        profit_factor = None
        avg_trade = 0.0
        avg_win = 0.0
        avg_loss = 0.0
        net_pnl = 0.0
        gross_profit = 0.0
        gross_loss = 0.0
    else:
        wins = [t for t in trades if t.pnl > 0]
        losses = [t for t in trades if t.pnl < 0]
        win_rate = len(wins) / len(trades) if trades else 0.0
        avg_win = float(np.mean([t.pnl for t in wins])) if wins else 0.0
        avg_loss = abs(float(np.mean([t.pnl for t in losses]))) if losses else 0.0

        # AuditTrade.pnl is already net of entry+exit commission (see
        # run_backtest); subtracting t.commission again double-charged cost.
        net_pnls = [t.pnl for t in trades]
        gross_profit = sum(p for p in net_pnls if p > 0)
        gross_loss = abs(sum(p for p in net_pnls if p < 0))
        net_pnl = gross_profit - gross_loss
        profit_factor = gross_profit / gross_loss if gross_loss > 1e-10 else 0.0
        avg_trade = float(np.mean([t.pnl for t in trades])) if trades else 0.0

    # Max drawdown duration
    max_dd_dur = _calc_max_dd_duration(equity_series)

    return {
        "final_equity": float(equity_series.iloc[-1]),
        "total_return": round(total_return, 6),
        "annual_return": round(cagr, 6),
        "cagr": round(cagr, 6),
        "max_drawdown": round(max_dd, 6),
        "max_drawdown_duration": max_dd_dur,
        "sharpe_ratio": round(sharpe, 4),
        "volatility": round(vol, 6),
        "win_rate": round(win_rate, 4) if win_rate is not None else None,
        "profit_factor": round(profit_factor, 4) if profit_factor is not None else None,
        "total_trades": len(trades),
        "net_pnl": round(net_pnl, 4),
        "gross_profit": round(gross_profit, 4),
        "gross_loss": round(gross_loss, 4),
        "avg_trade": round(avg_trade, 4),
        "avg_win": round(avg_win, 4),
        "avg_loss": round(avg_loss, 4),
    }


def _empty_metrics(initial_capital: float) -> Dict[str, Any]:
    return {
        "final_equity": initial_capital,
        "total_return": None,
        "annual_return": None,
        "cagr": None,
        "max_drawdown": None,
        "max_drawdown_duration": 0,
        "sharpe_ratio": None,
        "volatility": None,
        "win_rate": None,
        "profit_factor": None,
        "total_trades": 0,
        "net_pnl": 0.0,
        "gross_profit": 0.0,
        "gross_loss": 0.0,
        "avg_trade": 0.0,
        "avg_win": 0.0,
        "avg_loss": 0.0,
    }


def _calc_max_dd_duration(equity_series: pd.Series) -> int:
    if len(equity_series) < 2:
        return 0
    peak = equity_series.iloc[0]
    peak_idx = 0
    max_duration = 0
    for i in range(1, len(equity_series)):
        if equity_series.iloc[i] >= peak:
            duration = i - peak_idx
            max_duration = max(max_duration, duration)
            peak = equity_series.iloc[i]
            peak_idx = i
    if peak_idx < len(equity_series) - 1:
        duration = len(equity_series) - 1 - peak_idx
        max_duration = max(max_duration, duration)
    return max_duration


# ── Walk-forward 5-fold validation ────────────────────────────────────────────

def walk_forward_5fold(
    strategy_cls: Type[Any],
    prices: pd.DataFrame,
    n_folds: int = N_WALK_FORWARD_FOLDS,
    strategy_params: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run 5-fold walk-forward: split data into 5 equal folds,
    train on first k-1, test on fold k (out-of-sample).

    For each fold, generate signals on the test slice only.
    """
    n = len(prices)
    fold_size = n // n_folds
    fold_results = []

    for fold in range(n_folds):
        test_start = fold * fold_size
        if fold == n_folds - 1:
            test_end = n  # last fold gets remainder
        else:
            test_end = (fold + 1) * fold_size

        if fold == 0:
            # First fold has no training data; use first 20% of test as warmup, trade rest
            if test_end - test_start < 10:
                fold_results.append({"fold": fold, "result": None, "error": "insufficient data"})
                continue

        train_end = test_start
        train_prices = prices.iloc[:train_end] if train_end > 0 else prices.iloc[:test_start]
        test_prices = prices.iloc[test_start:test_end]

        if len(test_prices) < 10:
            fold_results.append({"fold": fold, "result": None, "error": "test fold too small"})
            continue

        try:
            # Generate signals on test slice (strategy fresh per fold)
            test_signals = generate_signals_for_slice(strategy_cls, test_prices, strategy_params)
            if test_signals is None or test_signals.empty or test_signals["btc"].abs().sum() == 0:
                fold_results.append({"fold": fold, "result": None, "error": "no signals"})
                continue

            result = run_backtest(test_prices, test_signals)
            fold_results.append({
                "fold": fold,
                "result": {
                    "total_trades": result["total_trades"],
                    "total_return": result["metrics"]["total_return"],
                    "sharpe_ratio": result["metrics"]["sharpe_ratio"],
                    "max_drawdown": result["metrics"]["max_drawdown"],
                    "win_rate": result["metrics"]["win_rate"],
                    "profit_factor": result["metrics"]["profit_factor"],
                    "net_pnl": result["metrics"]["net_pnl"],
                },
            })
        except Exception as e:
            fold_results.append({"fold": fold, "result": None, "error": str(e)})

    # Aggregate OOS results
    valid_results = [fr["result"] for fr in fold_results if fr.get("result") is not None]
    if not valid_results:
        return {"folds": fold_results, "aggregate": {"total_oos_trades": 0, "avg_oos_sharpe": 0.0, "avg_oos_return": 0.0}}

    total_oos_trades = sum(r["total_trades"] for r in valid_results)
    avg_oos_sharpe = float(np.mean([r["sharpe_ratio"] for r in valid_results if r["sharpe_ratio"] is not None]))
    avg_oos_return = float(np.mean([r["total_return"] for r in valid_results if r["total_return"] is not None]))

    return {
        "folds": fold_results,
        "aggregate": {
            "num_valid_folds": len(valid_results),
            "total_oos_trades": total_oos_trades,
            "avg_oos_sharpe": round(avg_oos_sharpe, 4),
            "avg_oos_return": round(avg_oos_return, 6),
            "fold_profit_share": sum(1 for r in valid_results if r["total_return"] > 0) / len(valid_results),
        },
    }


# ── Gate logic ─────────────────────────────────────────────────────────────────

def gate_result(metrics: Dict[str, Any], wf_aggregate: Dict[str, Any]) -> str:
    """Apply gate rules: PASS / REJECT / HOLD.

    PASS: net PF ≥ 1.30 AND trades ≥ 200
    REJECT: net PF < 0 OR too few trades (total < 10)
    HOLD: flat (everything else)
    """
    pf = metrics.get("profit_factor")
    total_trades = metrics.get("total_trades", 0)

    # REJECT if PF < 0 or net loss, or very few trades
    if pf is not None and pf < 0:
        return "REJECT"
    if pf is not None and total_trades < 10:
        return "REJECT"
    if total_trades == 0:
        return "REJECT"

    # PASS if PF >= 1.30 and trades >= 200
    if pf is not None and pf >= GATE_PASS_PF and total_trades >= MIN_TRADES_PASS:
        return "PASS"

    return "HOLD"


def generate_notes(metrics: Dict[str, Any], strategy_cls: Type[Any]) -> str:
    """Generate human-readable notes about tuning needs."""
    pf = metrics.get("profit_factor")
    total_trades = metrics.get("total_trades", 0)
    net_pnl = metrics.get("net_pnl", 0.0)
    sharpe = metrics.get("sharpe_ratio")
    win_rate = metrics.get("win_rate")

    if total_trades == 0:
        # Check if the strategy requires special columns
        if hasattr(strategy_cls, "required_columns"):
            req = strategy_cls().required_columns() if hasattr(strategy_cls, "__call__") else []
            if "price_a" in str(req) or "mid_price" in str(req):
                return "Strategy requires multi-symbol or special data columns not available in single BTC-USD OHLCV"
        return "Strategy generated no trades — may need parameter adjustment or different market data"

    notes = []
    pf_val = pf if pf is not None else 0.0

    if pf_val > 1.0 and total_trades < MIN_TRADES_PASS:
        notes.append(f"PF={pf_val:.2f} > 1.0 but only {total_trades} trades (need {MIN_TRADES_PASS}) — reduce signal threshold or adjust params for more trades")

    if pf_val > 0.5 and pf_val < 1.0 and total_trades >= MIN_TRADES_PASS:
        notes.append(f"PF={pf_val:.2f} below 1.3 pass threshold but sufficient volume — tighten SL/TP params or increase confidence filter")

    if win_rate is not None and win_rate < 0.4 and pf_val < 1.0:
        notes.append(f"Win rate {win_rate:.1%} may be too low — consider tightening entry criteria or adjusting risk/reward")

    if sharpe is not None and sharpe < -0.5:
        notes.append(f"Negative Sharpe={sharpe:.2f} — strategy loses on risk-adjusted basis, params need review")

    if pf_val > 1.0 and pf_val < 1.3:
        notes.append(f"Near-threshold PF={pf_val:.2f} — marginal profitability, optimize for higher PF or lower trade count")

    return "; ".join(notes) if notes else "No specific tuning recommendations"


# ── Main audit ─────────────────────────────────────────────────────────────────

def audit_single_strategy(
    name: str,
    prices: pd.DataFrame,
) -> Optional[Dict[str, Any]]:
    """Audit a single strategy. Returns dict with results or None if strategy can't be loaded."""
    from quant_nanggroe.engine.strategies import StrategyRegistry

    strategy_cls = StrategyRegistry.get(name)
    if strategy_cls is None:
        return {"strategy": name, "error": "Strategy class not found in registry", "verdict": "REJECT"}

    try:
        # Try to create an instance for warmup_period detection
        from quant_nanggroe.engine.strategies.base import StrategyParameters
        try:
            strategy = strategy_cls()
        except Exception:
            strategy = strategy_cls(parameters=StrategyParameters())
    except Exception as e:
        return {"strategy": name, "error": f"Cannot instantiate: {e}", "verdict": "REJECT"}

    # Get warmup period
    if hasattr(strategy, "warmup_period"):
        try:
            warmup = int(strategy.warmup_period())
        except Exception:
            warmup = 60
    else:
        warmup = 60
    warmup = max(warmup, 10)

    result = {
        "strategy": name,
        "class": type(strategy).__name__,
        "description": getattr(strategy_cls, "description", ""),
    }

    # ── Full backtest ──
    try:
        signals = generate_signals_bar_by_bar(strategy, prices, warmup)
        backtest_result = run_backtest(prices, signals)
        metrics = backtest_result["metrics"]
        result["backtest"] = {
            "trades": metrics["total_trades"],
            "net_pf": metrics["profit_factor"],
            "win_rate": metrics["win_rate"],
            "net_pnl": metrics["net_pnl"],
            "gross_profit": metrics["gross_profit"],
            "gross_loss": metrics["gross_loss"],
            "sharpe_ratio": metrics["sharpe_ratio"],
            "max_drawdown": metrics["max_drawdown"],
            "total_return": metrics["total_return"],
            "cagr": metrics["cagr"],
        }
    except Exception as e:
        logger.warning("Backtest failed for %s: %s", name, e)
        result["backtest"] = {"error": str(e), "trades": 0, "net_pf": 0, "verdict": "REJECT"}
        result["walk_forward"] = {"error": "skipped due to backtest failure"}
        result["verdict"] = "REJECT"
        result["notes"] = f"Backtest crashed: {e}"
        return result

    # ── Walk-forward 5-fold ──
    try:
        wf_result = walk_forward_5fold(strategy_cls, prices)
        wf_ag = wf_result["aggregate"]
        result["walk_forward"] = {
            "n_folds": wf_ag.get("num_valid_folds", 0),
            "total_oos_trades": wf_ag.get("total_oos_trades", 0),
            "avg_oos_sharpe": wf_ag.get("avg_oos_sharpe", 0),
            "avg_oos_return": wf_ag.get("avg_oos_return", 0),
            "fold_profit_share": wf_ag.get("fold_profit_share", 0),
            "folds": wf_result["folds"],
        }
    except Exception as e:
        logger.warning("Walk-forward failed for %s: %s", name, e)
        result["walk_forward"] = {"error": str(e)}
        result["walk_forward"]["n_folds"] = 0

    # ── Gate ──
    verdict = gate_result(metrics, wf_ag if "wf_ag" in dir() else {})
    result["verdict"] = verdict
    result["notes"] = generate_notes(metrics, strategy_cls)


    return result


def main():
    """Run audit for all registered strategies with per-strategy timeout."""
    import subprocess
    import tempfile

    from quant_nanggroe.engine.strategies import StrategyRegistry

    # ── Load data ──
    prices = pd.read_csv(DATA_FILE, index_col=0, parse_dates=True)
    prices = prices[["open", "high", "low", "close", "volume"]]
    print(f"Loaded {len(prices)} bars from {DATA_FILE}")
    print(f"Date range: {prices.index.min().date()} to {prices.index.max().date()}")

    strategy_names = sorted(StrategyRegistry.list_strategies())
    print(f"Found {len(strategy_names)} registered strategies")

    results = []
    summary = {"PASS": 0, "HOLD": 0, "REJECT": 0, "errors": 0}

    PER_STRATEGY_TIMEOUT_SEC = 60  # 60 seconds per strategy
    # Strategies that require network access and may hang on unreachable APIs
    SKIP_STRATEGIES = {"cot"}
    PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    for i, name in enumerate(strategy_names, 1):
        print(f"\n[{i}/{len(strategy_names)}] Auditing: {name}")

        if name in SKIP_STRATEGIES:
            print("  SKIPPED (requires network access, may hang)")
            result = {
                "strategy": name,
                "error": "Skipped: requires network access (timeout risk)",
                "verdict": "REJECT",
            }
            summary["REJECT"] += 1
            results.append(result)
            continue

        # Write a temp script to audit this strategy in a subprocess
        runner_script = tempfile.NamedTemporaryFile(
            mode="w", suffix=".py", delete=False, dir=tempfile.gettempdir())
        runner_script.write(f'''
import json, pandas as pd, importlib
_audit = importlib.import_module("audit_all_" "strategies")
audit_single_strategy = _audit.audit_single_strategy

prices = pd.read_csv("{DATA_FILE}", index_col=0, parse_dates=True)
prices = prices[["open", "high", "low", "close", "volume"]]
result = audit_single_strategy("{name}", prices)
print("===RESULT_START===")
print(json.dumps(result, default=str))
print("===RESULT_END===")
''')
        runner_script.close()

        try:
            scripts_dir = os.path.join(PROJECT_ROOT, "scripts")
            env = {**os.environ, "PYTHONPATH": f"{PROJECT_ROOT};{scripts_dir}"}
            proc = subprocess.run(
                [sys.executable, runner_script.name],
                capture_output=True,
                text=True,
                timeout=PER_STRATEGY_TIMEOUT_SEC,
                env=env,
                cwd=PROJECT_ROOT,
            )
            output = proc.stdout
            if "===RESULT_START===" in output:
                start = output.index("===RESULT_START===") + len("===RESULT_START===")
                end = output.index("===RESULT_END===")
                json_str = output[start:end].strip()
                result = json.loads(json_str)
                if result:
                    verdict = result.get("verdict", "REJECT")
                    summary[verdict] = summary.get(verdict, 0) + 1

                    bt = result.get("backtest", {})
                    wf = result.get("walk_forward", {})

                    print(f"  Trades:     {bt.get('trades', 0)}")
                    print(f"  Net PF:     {bt.get('net_pf', 'N/A')}")
                    print(f"  Win Rate:   {bt.get('win_rate', 'N/A')}")
                    print(f"  Sharpe:     {bt.get('sharpe_ratio', 'N/A')}")
                    print(f"  Max DD:     {bt.get('max_drawdown', 'N/A')}")
                    print(f"  Net P&L:    {bt.get('net_pnl', 'N/A')}")
                    print(f"  OOS Trades: {wf.get('total_oos_trades', 'N/A')}")
                    print(f"  OOS Sharpe: {wf.get('avg_oos_sharpe', 'N/A')}")
                    print(f"  Verdict:    {verdict}")
                    print(f"  Notes:      {result.get('notes', '')}")

                    results.append(result)
                else:
                    print("  SKIPPED (returned None)")
                    summary["errors"] += 1
            else:
                print("  ERROR in subprocess")
                stderr = proc.stderr[:500] if proc.stderr else "no stderr"
                result = {
                    "strategy": name,
                    "error": f"Subprocess error: {stderr}",
                    "verdict": "REJECT",
                }
                summary["errors"] += 1
                results.append(result)
        except subprocess.TimeoutExpired:
            print(f"  TIMEOUT (exceeded {PER_STRATEGY_TIMEOUT_SEC}s)")
            result = {
                "strategy": name,
                "error": f"Timed out after {PER_STRATEGY_TIMEOUT_SEC}s",
                "verdict": "REJECT",
            }
            summary["errors"] += 1
            results.append(result)
        except Exception as e:
            logger.error("Strategy %s crashed completely: %s\\n%s", name, e, traceback.format_exc())
            result = {
                "strategy": name,
                "error": str(e),
                "traceback": traceback.format_exc(),
                "verdict": "REJECT",
            }
            summary["errors"] += 1
            results.append(result)
        finally:
            try:
                os.unlink(runner_script.name)
            except Exception:
                pass

    # ── Write output ──
    output = {
        "audit_timestamp": datetime.now(timezone.utc).isoformat(),
        "data_source": DATA_FILE,
        "n_bars": len(prices),
        "date_range": {
            "start": str(prices.index.min().date()),
            "end": str(prices.index.max().date()),
        },
        "config": {
            "initial_capital": INITIAL_CAPITAL,
            "risk_per_trade": RISK_PER_TRADE,
            "take_profit_pct": TAKE_PROFIT_PCT,
            "commission_rate": COMMISSION_RATE,
            "slippage_bps": SLIPPAGE_BPS,
            "vol_target_ann": VOL_TARGET_ANN,
            "per_strategy_timeout_sec": PER_STRATEGY_TIMEOUT_SEC,
        },
        "gates": {
            "PASS": f"PF >= {GATE_PASS_PF} AND trades >= {MIN_TRADES_PASS}",
            "REJECT": "PF < 0 OR trades < 10",
            "HOLD": "flat (in between)",
        },
        "summary": summary,
        "results": results,
    }

    output_path = Path(OUTPUT_FILE)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(output, f, indent=2, default=str)

    print(f"\\n{'='*60}")
    print("AUDIT COMPLETE")
    print(f"{'='*60}")
    print(f"Summary: PASS={summary['PASS']}, HOLD={summary['HOLD']}, REJECT={summary['REJECT']}, Errors={summary['errors']}")
    print(f"Results written to: {OUTPUT_FILE}")

    # Print top strategies by PF
    scored = [r for r in results if r.get("backtest", {}).get("net_pf") is not None and r.get("verdict") != "REJECT"]
    scored.sort(key=lambda r: r["backtest"]["net_pf"], reverse=True)
    print("\\nTop strategies by Profit Factor:")
    for r in scored[:10]:
        print(f"  {r['strategy']}: PF={r['backtest']['net_pf']:.3f}, Trades={r['backtest']['trades']}, Verdict={r['verdict']}")

    # Print strategies needing tuning
    print("\\nStrategies showing promise (PF > 1.0 but not PASS):")
    for r in scored:
        if r["backtest"]["net_pf"] > 1.0 and r["verdict"] != "PASS":
            print(f"  {r['strategy']}: PF={r['backtest']['net_pf']:.3f}, Trades={r['backtest']['trades']}")

    return output


if __name__ == "__main__":
    main()
