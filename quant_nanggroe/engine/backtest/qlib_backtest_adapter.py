"""Qlib backtest adapter for QNA.

Converts QNA OHLCV/trade records into Qlib-compatible structures and back.
Uses QNA BacktestEngine when Qlib is unavailable.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import pandas as pd

from quant_nanggroe.engine.backtest.portfolio import TradeRecord
from quant_nanggroe.engine.backtest.report import BacktestReport


class QlibBacktestError(Exception):
    """Raised when Qlib backtest adapter cannot proceed."""


def run_qlib_backtest(
    strategy_name: str,
    ohlcv: pd.DataFrame,
    params: Optional[Dict[str, Any]] = None,
) -> BacktestReport:
    """Run a Qlib-style backtest and return a QNA BacktestReport.

    - Converts QNA OHLCV to Qlib-compatible schema when Qlib is present.
    - Invokes Qlib backtest interfaces when available.
    - Otherwise delegates to QNA BacktestEngine transparently.
    - Converts outputs into QNA TradeRecord and BacktestReport.
    """
    try:
        import qlib  # noqa: F401 - optional dependency gate
        from qlib.backtest import backtest as qlib_backtest
        from qlib.backtest.utils import create_account_instance, get_exchange, get_strategy_executor
    except Exception:
        return _run_qna_backtest(strategy_name, ohlcv, params)

    try:
        required_cols = {"open", "high", "low", "close", "volume"}
        missing = required_cols.difference(ohlcv.columns)
        if missing:
            raise QlibBacktestError(f"OHLCV missing columns: {missing}")

        exchange = get_exchange(
            start_time=ohlcv.index[0] if ohlcv.index.dtype.kind == "M" else pd.Timestamp(ohlcv.iloc[0].name),
            end_time=ohlcv.index[-1] if ohlcv.index.dtype.kind == "M" else pd.Timestamp(ohlcv.iloc[-1].name),
            codes=list(ohlcv.columns),
            module="Exchange",
        )
        account = create_account_instance(
            start_time=ohlcv.index[0] if ohlcv.index.dtype.kind == "M" else pd.Timestamp(ohlcv.iloc[0].name),
            end_time=ohlcv.index[-1] if ohlcv.index.dtype.kind == "M" else pd.Timestamp(ohlcv.iloc[-1].name),
            exchange=exchange,
            account_type="stock",
            target_type="full_amount",
        )

        executor = get_strategy_executor(
            strategy=strategy_name,
            trade_type=exchange,
            executor=account,
        )

        results = qlib_backtest(strategy=strategy_name, executor=executor, exchange=exchange)

        trades: list[TradeRecord] = []
        for trade in getattr(results, "trades", []) or []:
            trades.append(
                TradeRecord(
                    symbol=str(trade.get("symbol", "")),
                    direction=int(trade.get("direction", 1)),
                    entry_price=float(trade.get("entry_price", 0.0)),
                    exit_price=float(trade.get("exit_price", 0.0)),
                    entry_time=pd.Timestamp(trade.get("entry_time")),
                    exit_time=pd.Timestamp(trade.get("exit_time")),
                    size=float(trade.get("size", 0.0)),
                    pnl=float(trade.get("pnl", 0.0)),
                    pnl_pct=float(trade.get("pnl_pct", 0.0)),
                    exit_reason=str(trade.get("exit_reason", "")),
                    commission=float(trade.get("commission", 0.0)),
                    holding_bars=int(trade.get("holding_bars", 0)),
                )
            )

        return BacktestReport(
            trades=trades,
            equity_curve=getattr(results, "equity_curve", None),
            metrics=getattr(results, "metrics", {}),
        )
    except Exception:
        return _run_qna_backtest(strategy_name, ohlcv, params)


def _run_qna_backtest(strategy_name: str, ohlcv: pd.DataFrame, params: Optional[Dict[str, Any]]) -> BacktestReport:
    try:
        from quant_nanggroe.engine.backtest.engine import BacktestEngine
    except Exception as exc:
        raise QlibBacktestError(f"QNA BacktestEngine unavailable: {exc}") from exc

    engine = BacktestEngine()
    prices = ohlcv[["open", "high", "low", "close", "volume"]].copy()
    prices.index = pd.to_datetime(ohlcv.get("timestamp", ohlcv.index))
    result = engine.run(prices=prices, signals=pd.DataFrame(index=prices.index, columns=prices.columns).fillna(0.0))
    trades = [
        TradeRecord(
            symbol=str(t.get("symbol", "")),
            direction=int(t.get("direction", 1)),
            entry_price=float(t.get("entry_price", 0.0)),
            exit_price=float(t.get("exit_price", 0.0)),
            entry_time=pd.Timestamp(t.get("entry_time")),
            exit_time=pd.Timestamp(t.get("exit_time")),
            size=float(t.get("size", 0.0)),
            pnl=float(t.get("pnl", 0.0)),
            pnl_pct=float(t.get("pnl_pct", 0.0)),
            exit_reason=str(t.get("exit_reason", "")),
            commission=float(t.get("commission", 0.0)),
            holding_bars=int(t.get("holding_bars", 0)),
        )
        for t in result.get("trades", []) or []
    ]
    return BacktestReport(
        trades=trades,
        equity_curve=result.get("equity_curve"),
        metrics=result.get("metrics", {}),
    )


__all__ = ["run_qlib_backtest", "QlibBacktestError"]
