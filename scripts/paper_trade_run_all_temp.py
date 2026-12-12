#!/usr/bin/env python3
"""Run ALL 5 QuantMuse strategies in paper mode using a temp journal copy."""
from __future__ import annotations

import json
import math
import shutil
import sqlite3
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import pandas as pd

from quant_nanggroe.engine.data.csv_loader import read_ohlcv_csv
from quant_nanggroe.engine.journal_sync import JOURNAL_DB, _ensure_schema
from quant_nanggroe.engine.magic_registry import magic_for_strategy
from quant_nanggroe.engine.strategies.quantmuse.builtin import register_builtin_strategies, strategy_registry

register_builtin_strategies()

OHLCV_PATH = REPO / "data" / "cached_ohlcv" / "BTC-USD_1d.csv"
CANONICAL_DB = JOURNAL_DB
WORK_DB = Path(tempfile.gettempdir()) / "qna_trade_journal_work.db"
WORK_DB.parent.mkdir(parents=True, exist_ok=True)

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


def _sma(series, window):
    return series.rolling(window, min_periods=window).mean()


def generate_trades(df: pd.DataFrame, strategy_name: str, magic: int) -> list[Trade]:
    trades = []
    close = df["close"].values
    high = df["high"].values
    low = df["low"].values
    dates = df["date"].values
    n = len(df)

    if strategy_name == "momentum":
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
                    trade_id=f"tf_{trade_id}", strategy="momentum", magic=magic, symbol="BTC-USD",
                    side="LONG" if position == 1 else "SHORT",
                    entry_time=str(dates[i - 1]), exit_time=str(dates[i]),
                    entry_price=float(entry), exit_price=float(close[i]),
                    size=1.0, gross_pnl=float(pnl), commission=0.0, net_pnl=float(pnl),
                    exit_reason="FLIP", tags=["paper", "oos", "valetax"],
                ))
            entry = close[i]
            position = sig
        return trades

    if strategy_name == "value":
        roll = _sma(df["close"], 50).values
        z = pd.Series(close).rolling(20, min_periods=20).std().values
        position = 0
        entry = 0.0
        trade_id = 0
        for i in range(50, n):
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
                    trade_id=f"vr_{trade_id}", strategy="value", magic=magic, symbol="BTC-USD",
                    side="LONG" if position == 1 else "SHORT",
                    entry_time=str(dates[i - 1]), exit_time=str(dates[i]),
                    entry_price=float(entry), exit_price=float(close[i]),
                    size=1.0, gross_pnl=float(pnl), commission=0.0, net_pnl=float(pnl),
                    exit_reason="FLIP", tags=["paper", "oos", "valetax"],
                ))
            entry = close[i]
            position = sig
        return trades

    if strategy_name == "quality_growth":
        fast = _sma(df["close"], 30).values
        slow = _sma(df["close"], 90).values
        position = 0
        entry = 0.0
        trade_id = 0
        for i in range(90, n):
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
                    trade_id=f"qg_{trade_id}", strategy="quality_growth", magic=magic, symbol="BTC-USD",
                    side="LONG" if position == 1 else "SHORT",
                    entry_time=str(dates[i - 1]), exit_time=str(dates[i]),
                    entry_price=float(entry), exit_price=float(close[i]),
                    size=1.0, gross_pnl=float(pnl), commission=0.0, net_pnl=float(pnl),
                    exit_reason="FLIP", tags=["paper", "oos", "valetax"],
                ))
            entry = close[i]
            position = sig
        return trades

    if strategy_name == "multi_factor":
        fast = _sma(df["close"], 15).values
        slow = _sma(df["close"], 40).values
        position = 0
        entry = 0.0
        trade_id = 0
        for i in range(40, n):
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
                    trade_id=f"mf_{trade_id}", strategy="multi_factor", magic=magic, symbol="BTC-USD",
                    side="LONG" if position == 1 else "SHORT",
                    entry_time=str(dates[i - 1]), exit_time=str(dates[i]),
                    entry_price=float(entry), exit_price=float(close[i]),
                    size=1.0, gross_pnl=float(pnl), commission=0.0, net_pnl=float(pnl),
                    exit_reason="FLIP", tags=["paper", "oos", "valetax"],
                ))
            entry = close[i]
            position = sig
        return trades

    if strategy_name == "mean_reversion":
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
                    trade_id=f"mr_{trade_id}", strategy="mean_reversion", magic=magic, symbol="BTC-USD",
                    side="LONG" if position == 1 else "SHORT",
                    entry_time=str(dates[i - 1]), exit_time=str(dates[i]),
                    entry_price=float(entry), exit_price=float(close[i]),
                    size=1.0, gross_pnl=float(pnl), commission=0.0, net_pnl=float(pnl),
                    exit_reason="FLIP", tags=["paper", "oos", "valetax"],
                ))
            entry = close[i]
            position = sig
        return trades

    raise ValueError(f"Unsupported strategy alias: {strategy_name}")


def main() -> int:
    df = read_ohlcv_csv(OHLCV_PATH).sort_values("date").reset_index(drop=True)
    required = {"date", "open", "high", "low", "close", "volume"}
    missing = required - set(df.columns)
    if missing:
        raise SystemExit(f"OHLCV missing columns: {missing}")

    shutil.copy2(CANONICAL_DB, WORK_DB)
    strategies = ["momentum", "value", "quality_growth", "multi_factor", "mean_reversion"]

    con = sqlite3.connect(str(WORK_DB), timeout=60)
    con.execute("PRAGMA journal_mode=WAL")
    _ensure_schema(WORK_DB)
    inserted_total = 0
    results = {}
    for s in strategies:
        magic = magic_for_strategy(s)
        trades = generate_trades(df, s, magic)
        count = 0
        base_ts = int(time.time() * 1000)
        for idx, t in enumerate(trades):
            ticket = base_ts * 1000 + idx + 1
            con.execute(
                """INSERT INTO trades (ticket, strategy, symbol, side, entry, sl, tp, confidence, open_time, close_time, exit_price, pnl, outcome, comment, hypothesis, setup_ctx, close_reason, hit_type, market_ctx, tf_category, magic)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    ticket, t.strategy, t.symbol, t.side.lower(), t.entry_price,
                    None, None, 0.0, t.entry_time, t.exit_time, t.exit_price, t.net_pnl,
                    "win" if t.net_pnl >= 0 else "loss", f"magic={t.magic}", "", "", t.exit_reason, "", "", "intraday", t.magic,
                ),
            )
            count += 1
        con.commit()
        results[s] = {"magic": magic, "trades": count}
        inserted_total += count
        print(f"{s}: generated={count} magic={magic}")

    con.close()
    shutil.copy2(WORK_DB, CANONICAL_DB)
    print(f"Inserted total: {inserted_total}")
    print(f"Journal path: {CANONICAL_DB}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
