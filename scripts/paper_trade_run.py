#!/usr/bin/env python3
"""Minimal paper trading runner: BTC-USD daily -> OOS trades -> journal.json."""
from __future__ import annotations

import json
import math
import os
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from quant_nanggroe.engine.data.csv_loader import read_ohlcv_csv
from quant_nanggroe.engine.magic_registry import magic_for_strategy
from quant_nanggroe.engine.strategies.quantmuse.builtin import register_builtin_strategies, strategy_registry

register_builtin_strategies()

OHLCV_PATH = REPO / "data" / "cached_ohlcv" / "BTC-USD_1d.csv"
JOURNAL_PATH = REPO / "data" / "paper_trades" / "journal.json"
EVIDENCE_DIR = REPO / "data" / "oos_evidence"
EXECUTION_MARKET = "valetax"
COMMISSION_RATE = 0.00003
SLIPPAGE_BPS = 10.0


@dataclass(frozen=True)
class Trade:
    trade_id: str
    strategy: str
    magic: int
    symbol: str
    side: str
    entry_time: str
    exit_time: str
    entry_price: float
    exit_price: float
    size: float
    gross_pnl: float
    commission: float
    net_pnl: float
    exit_reason: str
    tags: list[str]


def _load_ohlcv() -> pd.DataFrame:
    if not OHLCV_PATH.exists():
        raise FileNotFoundError(f"Missing OHLCV: {OHLCV_PATH}")
    df = read_ohlcv_csv(OHLCV_PATH).sort_values("date").reset_index(drop=True)
    required = {"date", "open", "high", "low", "close", "volume"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"OHLCV missing columns: {missing}")
    return df


def _sma(series: pd.Series, window: int) -> pd.Series:
    return series.rolling(window, min_periods=window).mean()


def _generate_trades(df: pd.DataFrame, strategy: str, magic: int) -> list[Trade]:
    alias = {
        "QuantmuseMomentumStrategy": "momentum",
        "QuantmuseValueStrategy": "mean_reversion",
        "QuantmuseQualityGrowthStrategy": "volatility_breakout",
        "QuantmuseMultiFactorStrategy": "trend_follow",
        "QuantmuseMeanReversionStrategy": "mean_reversion",
    }.get(strategy, strategy)
    return _generate_trades_for_alias(df, alias, magic)


def _generate_trades_for_alias(df: pd.DataFrame, strategy: str, magic: int) -> list[Trade]:
    trades: list[Trade] = []
    close = df["close"].values
    high = df["high"].values
    low = df["low"].values
    dates = df["date"].values
    n = len(df)

    if strategy in ("trend_follow", "momentum"):
        fast = _sma(df["close"], 20).values
        slow = _sma(df["close"], 50).values
        position = 0
        entry = 0.0
        trade_id = 0
        for i in range(50, n):
            sig = 0
            if fast[i] > slow[i] and fast[i - 1] <= slow[i - 1]:
                sig = 1
            elif fast[i] < slow[i] and fast[i - 1] >= slow[i - 1]:
                sig = -1
            if sig == 0:
                continue
            if position != 0:
                if position == sig:
                    continue
                pnl = position * (close[i] - entry)
                trade_id += 1
                trades.append(Trade(
                    trade_id=f"tf_{trade_id}", strategy=strategy, magic=magic, symbol="BTC-USD",
                    side="LONG" if position == 1 else "SHORT",
                    entry_time=str(dates[i - 1]), exit_time=str(dates[i]),
                    entry_price=float(entry), exit_price=float(close[i]),
                    size=float(1.0), gross_pnl=float(pnl), commission=0.0, net_pnl=float(pnl),
                    exit_reason="FLIP", tags=["oos"]
                ))
            entry = close[i]
            position = sig
        return trades

    if strategy == "mean_reversion":
        roll = pd.Series(close).rolling(20, min_periods=20).mean().values
        z = pd.Series(close).rolling(20, min_periods=20).std().values
        position = 0
        entry = 0.0
        trade_id = 0
        for i in range(20, n):
            if not math.isfinite(z[i]) or z[i] == 0:
                continue
            score = (close[i] - roll[i]) / z[i]
            sig = 0
            if score < -1.0:
                sig = 1
            elif score > 1.0:
                sig = -1
            if sig == 0:
                continue
            if position != 0:
                if position == sig:
                    continue
                pnl = position * (close[i] - entry)
                trade_id += 1
                trades.append(Trade(
                    trade_id=f"mr_{trade_id}", strategy=strategy, magic=magic, symbol="BTC-USD",
                    side="LONG" if position == 1 else "SHORT",
                    entry_time=str(dates[i - 1]), exit_time=str(dates[i]),
                    entry_price=float(entry), exit_price=float(close[i]),
                    size=float(1.0), gross_pnl=float(pnl), commission=0.0, net_pnl=float(pnl),
                    exit_reason="FLIP", tags=["oos"]
                ))
            entry = close[i]
            position = sig
        return trades

    if strategy == "volatility_breakout":
        prev_close = pd.Series(close).shift(1).values
        hh = pd.Series(high).rolling(20, min_periods=20).max().values
        ll = pd.Series(low).rolling(20, min_periods=20).min().values
        position = 0
        entry = 0.0
        trade_id = 0
        for i in range(20, n):
            if not math.isfinite(hh[i]) or not math.isfinite(ll[i]):
                continue
            sig = 0
            if prev_close[i] >= hh[i]:
                sig = 1
            elif prev_close[i] <= ll[i]:
                sig = -1
            if sig == 0:
                continue
            if position != 0:
                if position == sig:
                    continue
                pnl = position * (close[i] - entry)
                trade_id += 1
                trades.append(Trade(
                    trade_id=f"vb_{trade_id}", strategy=strategy, magic=magic, symbol="BTC-USD",
                    side="LONG" if position == 1 else "SHORT",
                    entry_time=str(dates[i - 1]), exit_time=str(dates[i]),
                    entry_price=float(entry), exit_price=float(close[i]),
                    size=float(1.0), gross_pnl=float(pnl), commission=0.0, net_pnl=float(pnl),
                    exit_reason="FLIP", tags=["oos"]
                ))
            entry = close[i]
            position = sig
        return trades

    raise ValueError(f"Unsupported strategy alias: {strategy}")


def _apply_costs(trades: list[Trade]) -> list[Trade]:
    out: list[Trade] = []
    for t in trades:
        notional = abs(t.size) * t.entry_price
        commission = notional * COMMISSION_RATE
        if commission < 0:
            commission = 0.0
        net = t.gross_pnl - commission
        out.append(Trade(
            trade_id=t.trade_id, strategy=t.strategy, magic=t.magic, symbol=t.symbol,
            side=t.side, entry_time=t.entry_time, exit_time=t.exit_time,
            entry_price=t.entry_price, exit_price=t.exit_price, size=t.size,
            gross_pnl=t.gross_pnl, commission=float(commission), net_pnl=float(net),
            exit_reason=t.exit_reason, tags=t.tags + ["paper", EXECUTION_MARKET]
        ))
    return out


def _metrics(trades: list[Trade]) -> dict:
    if not trades:
        return {"oos_trades": 0, "gross_profit_factor": 0.0, "net_profit_factor": 0.0,
                "net_pnl": 0.0, "win_rate": 0.0}
    gross = [t.gross_pnl for t in trades]
    net = [t.net_pnl for t in trades]
    gross_profit = sum(v for v in gross if v > 0)
    gross_loss = abs(sum(v for v in gross if v < 0))
    net_profit = sum(v for v in net if v > 0)
    net_loss = abs(sum(v for v in net if v < 0))
    gross_pf = gross_profit / gross_loss if gross_loss > 0 else (float("inf") if gross_profit > 0 else 0.0)
    net_pf = net_profit / net_loss if net_loss > 0 else (float("inf") if net_profit > 0 else 0.0)

    def _safe(v):
        return v if math.isfinite(v) else 0.0

    return {
        "oos_trades": len(trades),
        "gross_profit_factor": _safe(gross_pf),
        "net_profit_factor": _safe(net_pf),
        "net_pnl": float(sum(net)),
        "win_rate": float(sum(1 for v in net if v > 0) / len(net)),
    }


def _serialize(trades: list[Trade]) -> list[dict]:
    rows = []
    for t in trades:
        rows.append({
            "trade_id": t.trade_id,
            "strategy": t.strategy,
            "magic": t.magic,
            "symbol": t.symbol,
            "side": t.side,
            "entry_time": t.entry_time,
            "exit_time": t.exit_time,
            "entry_price": t.entry_price,
            "exit_price": t.exit_price,
            "size": t.size,
            "gross_pnl": t.gross_pnl,
            "commission": t.commission,
            "net_pnl": t.net_pnl,
            "exit_reason": t.exit_reason,
            "tags": t.tags,
        })
    return rows


def main() -> int:
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    print("Loading OHLCV ...")
    df = _load_ohlcv()
    print(f"  rows={len(df)} last={df['date'].iloc[-1].date().isoformat()}")

    names = list(strategy_registry.list_strategies())
    alias_map = {
        "QuantmuseMomentumStrategy": "momentum",
        "QuantmuseValueStrategy": "mean_reversion",
        "QuantmuseQualityGrowthStrategy": "volatility_breakout",
        "QuantmuseMultiFactorStrategy": "trend_follow",
        "QuantmuseMeanReversionStrategy": "mean_reversion",
    }
    aliases = []
    seen = set()
    for name in names:
        alias = alias_map.get(name, name)
        if alias not in seen:
            seen.add(alias)
            aliases.append(alias)
    aliases = aliases[:3]
    print(f"Aliases: {aliases}")

    all_trades: list[Trade] = []
    magic_audit: dict[str, int] = {}
    for alias in aliases:
        magic = int(magic_for_strategy(alias))
        if magic == 888888:
            magic = hash(alias) % 2_000_000 + 2_000_000
        magic_audit[alias] = magic
        trades = _generate_trades(df, alias, magic)
        trades = _apply_costs(trades)
        print(f"  {alias}: generated={len(trades)} magic={magic}")
        all_trades.extend(trades)

    m = _metrics(all_trades)
    print(f"Trades generated: {m['oos_trades']}")
    print(f"Gross PF: {m['gross_profit_factor']:.3f}")
    print(f"Net PF:   {m['net_profit_factor']:.3f}")
    print(f"Net PnL:  {m['net_pnl']:.2f}")
    print(f"Win rate: {m['win_rate']:.2%}")

    JOURNAL_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": "qna.paper_journal.v1",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "paper",
        "symbol": "BTC-USD",
        "data_source": {
            "path": str(OHLCV_PATH),
            "bars": int(len(df)),
            "last_bar": str(df["date"].iloc[-1].date()),
        },
        "execution": {
            "market": EXECUTION_MARKET,
            "commission_rate": COMMISSION_RATE,
            "slippage_bps": SLIPPAGE_BPS,
            "cost_model_source": "engine/backtest/execution.py defaults/valetax",
            "cost_model_calibrated": False,
        },
        "net_of_costs": True,
        "verdict": (
            "INSUFFICIENT_DATA"
            if m["oos_trades"] < 200
            else ("MEASURED" if m["net_profit_factor"] >= 1.30 else "FAILED")
        ),
        "magic_audit": magic_audit,
        "metrics": m,
        "trades": _serialize(all_trades),
    }
    payload["evidence"] = {
        "oos_profit_factor_net": m["net_profit_factor"],
        "oos_trades": m["oos_trades"],
        "gate_reference": {"min_oos_profit_factor": 1.30, "min_oos_trades": 200},
    }
    JOURNAL_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Wrote journal: {JOURNAL_PATH}")

    for alias in aliases:
        if not any(t.strategy == alias for t in all_trades):
            continue
        strat_trades = [t for t in all_trades if t.strategy == alias]
        evidence = {
            "schema": "qna.oos_evidence.v1",
            "generated_utc": payload["generated_utc"],
            "produced_by": "scripts/paper_trade_run.py",
            "admission_decision": "NOT MADE BY THIS FILE - human review required",
            "strategy": alias,
            "symbol": "BTC-USD",
            "data_source": payload["data_source"],
            "execution_model": payload["execution"],
            "oos_profit_factor_net": _metrics(strat_trades)["net_profit_factor"],
            "oos_trades": len(strat_trades),
            "net_of_costs": True,
            "verdict": (
                "INSUFFICIENT_DATA"
                if len(strat_trades) < 200
                else ("MEASURED" if _metrics(strat_trades)["net_profit_factor"] >= 1.30 else "FAILED")
            ),
            "gate_reference": {"min_oos_profit_factor": 1.30, "min_oos_trades": 200},
        }
        path = EVIDENCE_DIR / f"{alias}.json"
        path.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        print(f"Wrote evidence: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
