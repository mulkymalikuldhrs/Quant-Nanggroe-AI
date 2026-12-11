"""
QNA Phase 2 — Real backtest validation of ALL registered strategies.
Real yfinance EURUSD=M15 data. 5-fold walk-forward. Gate: Sharpe>0.5, Return>0%, DD>-25%.

Usage:
  python scripts/backtest_gate_all.py [--budget 1500] [--interval 15m] [--period 60d]

Resumable: strategies already in results/gate_status.json are skipped.
Writes results/gate_status.json cumulatively.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
RESULTS = REPO / "results"
RESULTS.mkdir(parents=True, exist_ok=True)
GATE = RESULTS / "gate_status.json"
CACHE = RESULTS / "eurusd_m15_cache.csv"

SYM = "EURUSD=X"
ANN = 35040  # overwritten from --interval; M15 fallback (365*24*4)

#: Bars per year per interval. Annualizing an hourly series with the M15
#: constant multiplied every Sharpe by sqrt(4) = 2, so the v1-v3 gate
#: overstated hourly risk-adjusted returns two-fold.
BARS_PER_YEAR = {
    "1m": 525600,
    "5m": 105120,
    "15m": 35040,
    "30m": 17520,
    "1h": 8760,
    "4h": 2190,
    "1d": 365,
}

#: A strategy needs a sample before its metrics mean anything. The gate had no
#: floor, so four strategies with 1-19 entries were reported as PASS.
MIN_TRADES = 30
#: Bumped when the measurement itself changes (window semantics, statuses,
#: registry identity). v5: fills are next-bar open, not same-bar close (v4
#: measured zero-latency entries at the price the signal was computed from).
#: v4: canonical registry + interval annualization. A resume must not keep a
#: verdict produced by a different evaluator or a different registry.
EVALUATOR_VERSION = 5
#: Round-turn trading cost in basis points applied per side (commission +
#: spread + slippage). The gate used to measure gross P&L only, which cannot
#: support an admission decision.
DEFAULT_COST_BPS = 2.0

import quant_nanggroe.engine.strategies  # noqa: F401 — registers strategy classes
from quant_nanggroe.engine.strategies.registry import StrategyRegistry


def _require_usable_volume(df: pd.DataFrame) -> None:
    """Refuse a cache whose volume is unusable for volume-dependent logic.

    ``results/eurusd_m15_cache.csv`` carried ``volume = 0`` on every row, so
    seven strategies divided by a zero average and silently produced no
    signals. Reporting that as ``no_trades`` is a data defect presented as a
    strategy verdict.
    """
    if "volume" not in df.columns:
        raise RuntimeError("GATE_DATA_UNUSABLE: cache has no volume column")
    volume = pd.to_numeric(df["volume"], errors="coerce")
    if volume.isna().all() or not (volume.fillna(0) > 0).any():
        raise RuntimeError(
            "GATE_DATA_UNUSABLE: volume is zero or missing on every bar of "
            f"{CACHE.name}; rebuild the cache with real volume before "
            "evaluating volume-dependent strategies."
        )


def load_data(interval: str, period: str) -> pd.DataFrame:
    if CACHE.exists():
        try:
            df = pd.read_csv(CACHE, index_col=0, parse_dates=True)
            if len(df) > 1000:
                _require_usable_volume(df)
                print(f"  data cache hit: {len(df)} bars")
                return df
        except RuntimeError:
            raise
        except Exception:
            pass
    import yfinance as yf
    raw = yf.download(SYM, period=period, interval=interval, auto_adjust=False, progress=False)
    if isinstance(raw, tuple):  # yfinance >=1.x may return (data, errors)
        raw = raw[0]
    df = raw
    # Flatten MultiIndex columns (e.g. ('Close','EURUSD=X')) to plain names like 'close'
    if hasattr(df.columns, 'levels') and len(df.columns.levels) > 1:
        df.columns = [c[0].lower() if isinstance(c, tuple) else str(c).lower() for c in df.columns]
    if not isinstance(df, pd.DataFrame) or df.empty:
        raise RuntimeError(f"yfinance returned no data: {type(raw)}")
    df = df.rename(columns={c: c.lower() for c in df.columns})
    df = df.loc[:, ["open", "high", "low", "close", "volume"]]
    df.index = pd.to_datetime(df.index).tz_localize(None)
    df = df.dropna(subset=["open", "high", "low", "close"])
    _require_usable_volume(df)
    df.to_csv(CACHE)
    print(f"  data downloaded: {len(df)} bars")
    return df


def backtest(close: np.ndarray, entries: np.ndarray, sl, tp, *, open_: np.ndarray,
             init: float = 1000.0, cost_bps: float = DEFAULT_COST_BPS):
    """SL/TP-aware single-position backtest. entries in {-1,0,1}.

    Execution convention (v5): ``entries[i]`` is a decision taken with bar
    ``i``'s close in hand, so it is filled at bar ``i + 1``'s ``open``. Every
    strategy here marks its signal on the bar whose close it just read
    (``animus`` anchors ``entry`` at ``close[i]``; ``StrategySignal`` is built
    from a window ending at ``i``), and v1-v4 filled at ``close[i]`` of the
    same bar. That is a zero-latency fill at a price the strategy could not
    have traded, so every Sharpe was optimistic; the last bar's decision is
    unfillable and is dropped.

    SL/TP are absolute price levels taken from the signal bar and travel with
    the decision. Stops are still checked on the bar's close only, which
    assumes no intrabar gap through the level and therefore remains slightly
    optimistic; it is not a substitute for tick-level execution modelling.

    Returns ``(equity, closed_trades)``. ``cost_bps`` is charged per side, so a
    round trip pays twice; a gross equity curve is not admissible evidence.
    """
    fill = np.asarray(open_, dtype=float)
    if fill.shape != np.asarray(close).shape:
        raise ValueError("open_ and close must have the same length")
    n = len(close)
    # Decisions observed at bar i-1 execute at bar i.
    decision = np.concatenate(([0.0], np.asarray(entries, dtype=float)[:-1]))
    sl_lag = (np.concatenate(([np.nan], np.asarray(sl, dtype=float)[:-1]))
              if sl is not None else None)
    tp_lag = (np.concatenate(([np.nan], np.asarray(tp, dtype=float)[:-1]))
              if tp is not None else None)
    eq = np.empty(n, dtype=float)
    cap = float(init)
    pos = 0
    ep = 0.0
    esl = np.nan
    etp = np.nan
    trades = 0
    cost = float(cost_bps) / 10_000.0

    def _apply(price: float) -> None:
        nonlocal cap, pos
        if pos == 1:
            cap *= 1.0 + (price - ep) / ep
        else:
            cap *= 1.0 + (ep - price) / ep
        cap *= (1.0 - cost)
        pos = 0

    def _open(price: float, direction: int, i: int) -> None:
        nonlocal pos, ep, esl, etp, cap
        cap *= (1.0 - cost)
        pos = direction
        ep = price
        esl = sl_lag[i] if sl_lag is not None else np.nan
        etp = tp_lag[i] if tp_lag is not None else np.nan

    for i in range(n):
        p = close[i]
        px = fill[i]
        if pos != 0:
            if pos == 1:
                if (not np.isnan(esl)) and p <= esl:
                    _apply(float(esl)); trades += 1
                elif (not np.isnan(etp)) and p >= etp:
                    _apply(float(etp)); trades += 1
            else:
                if (not np.isnan(esl)) and p >= esl:
                    _apply(float(esl)); trades += 1
                elif (not np.isnan(etp)) and p <= etp:
                    _apply(float(etp)); trades += 1
        # opposite signal closes at this bar's open
        if pos != 0 and decision[i] == -pos:
            _apply(px); trades += 1
        # open at this bar's open
        if pos == 0 and decision[i] != 0:
            _open(px, 1 if decision[i] > 0 else -1, i)
        eq[i] = cap + ((p - ep) / ep * cap if pos == 1 else (ep - p) / ep * cap if pos == -1 else 0.0)
    if pos != 0:
        _apply(float(close[-1])); trades += 1
    return eq, trades


def fold_metrics(eq: np.ndarray, n_folds: int = 5):
    """Split equity into n_folds contiguous segments; aggregate OOS metrics."""
    segs = np.array_split(eq, n_folds)
    rets, shps, dds = [], [], []
    for s in segs:
        if len(s) < 5:
            continue
        r = (s[-1] / s[0] - 1.0) * 100.0
        rets.append(r)
        d = np.diff(s) / s[:-1]  # numpy equivalent of pct_change
        d = d[~np.isnan(d)]
        shp = np.sqrt(ANN) * d.mean() / d.std() if d.std() > 0 else 0.0
        shps.append(shp)
        peak = np.maximum.accumulate(s)
        dd = ((s - peak) / peak).min() * 100.0
        dds.append(dd)
    if not rets:
        return 0.0, 0.0, 0.0
    total_ret = (float(np.prod([1 + r / 100 for r in rets])) - 1.0) * 100.0
    agg_shp = float(np.mean(shps))
    agg_dd = float(np.min(dds))
    return round(total_ret, 2), round(agg_shp, 3), round(agg_dd, 2)


def build_entries_df(strat, df: pd.DataFrame):
    out = strat.generate_signals(df)
    if not isinstance(out, pd.DataFrame) or "entry" not in out.columns:
        return None
    entries = out["entry"].astype(float).fillna(0.0).to_numpy()
    sl = out["sl"].to_numpy() if "sl" in out.columns else None
    tp = out["tp"].to_numpy() if "tp" in out.columns else None
    return entries, sl, tp


def build_entries_signal(strat, df: pd.DataFrame, deadline: float):
    """Evaluate a signal-style strategy over the series with a bounded window.

    Passing ``df.iloc[:i + 1]`` copied a growing prefix on every bar, which is
    O(N^2): on a 17k-bar cache a 40 s budget expired after a fraction of the
    series and the untouched zeros were then reported as ``no_trades``. A
    rolling window long enough for every declared indicator keeps the cost
    linear and does not change the signal a strategy computes from its own
    lookback (the longest is 200 bars).
    """
    n = len(df)
    entries = np.zeros(n)
    sl = np.full(n, np.nan)
    tp = np.full(n, np.nan)
    window_bars = 512
    complete = True
    for i in range(n):
        if time.time() > deadline:
            complete = False
            break
        start = max(0, i + 1 - window_bars)
        window = df.iloc[start : i + 1]
        try:
            sig = strat.generate_signal(window)
        except Exception:
            # Legacy BaseStrategy subclasses document a dict payload. Feeding
            # them a DataFrame raised on every bar, which the old bare
            # `continue` reported as no_trades.
            try:
                sig = strat.generate_signal(
                    {col: window[col] for col in window.columns}
                )
            except Exception:
                continue
        if sig is None:
            continue
        # Some legacy strategies (mean_reversion, momentum_breakout,
        # scalping, stat_arb, volatility_breakout) return a dict vocabulary
        # ``{"signal": "LONG_*"/"SHORT_*"}`` instead of a StrategySignal. The
        # gate used to drop every one of them as no_trades.
        if isinstance(sig, dict):
            raw = str(sig.get("signal", "")).strip().upper()
            if raw.startswith(("LONG", "BUY")):
                entries[i] = 1.0
            elif raw.startswith(("SHORT", "SELL")):
                entries[i] = -1.0
            else:
                continue
            if sig.get("stop_loss") is not None:
                sl[i] = float(sig["stop_loss"])
            if sig.get("take_profit") is not None:
                tp[i] = float(sig["take_profit"])
            continue
        # direction
        d = getattr(sig, "direction", None)
        if d is None:
            st = getattr(sig, "signal_type", None)
            if st is not None:
                d = st.value if hasattr(st, "value") else str(st)
        if d is None:
            continue
        dv = d.value if hasattr(d, "value") else str(d)
        if dv in ("BUY", "buy", 1):
            entries[i] = 1.0
        elif dv in ("SELL", "sell", -1):
            entries[i] = -1.0
        else:
            continue
        if getattr(sig, "stop_loss", None) is not None:
            sl[i] = float(sig.stop_loss)
        if getattr(sig, "take_profit", None) is not None:
            tp[i] = float(sig.take_profit)
    return entries, sl, tp, complete


def evaluate(name: str, strat, df: pd.DataFrame, budget_per: float,
             cost_bps: float = DEFAULT_COST_BPS, min_trades: int = MIN_TRADES):
    close = df["close"].to_numpy()
    deadline = time.time() + budget_per
    try:
        built = build_entries_df(strat, df)
        iface = "df"
    except Exception:
        built = None
    if built is None:
        try:
            built = build_entries_signal(strat, df, deadline)
            iface = "signal"
        except Exception as e:
            return {"strategy": name, "status": "error", "error": f"signal: {e}",
                    "pass": False, "evaluator_version": EVALUATOR_VERSION}
    if iface == "signal":
        entries, sl, tp, complete = built
    else:
        entries, sl, tp = built
        complete = True
    if not complete:
        return {"strategy": name, "status": "budget_limited", "interface": iface,
                "sharpe": 0.0, "return_pct": 0.0, "max_drawdown": 0.0,
                "pass": False, "detail": "per-strategy budget expired before the series was evaluated",
                "evaluator_version": EVALUATOR_VERSION}
    if sl is not None:
        sl = np.asarray(sl, dtype=float)
    if tp is not None:
        tp = np.asarray(tp, dtype=float)
    if np.count_nonzero(entries) == 0:
        return {"strategy": name, "status": "no_trades", "interface": iface,
                "sharpe": 0.0, "return_pct": 0.0, "max_drawdown": 0.0, "pass": False,
                "evaluator_version": EVALUATOR_VERSION}
    eq, closed_trades = backtest(close, entries, sl, tp, open_=df["open"].to_numpy(),
                                 cost_bps=cost_bps)
    total_ret, agg_shp, agg_dd = fold_metrics(eq, 5)
    passed = (
        (agg_shp > 0.5)
        and (total_ret > 0)
        and (agg_dd > -25)
        and (closed_trades >= min_trades)
    )
    status = "ok" if closed_trades >= min_trades else "insufficient_trades"
    return {"strategy": name, "status": status, "interface": iface,
            "sharpe": agg_shp, "return_pct": total_ret, "max_drawdown": agg_dd,
            "trades": closed_trades, "entry_signals": int(np.count_nonzero(entries)),
            "cost_bps_per_side": float(cost_bps), "pass": bool(passed),
            "evaluator_version": EVALUATOR_VERSION}


def market_config(interval: str, cache: str | Path, symbol: str | None = None) -> tuple[int, str]:
    """Resolve annualization and instrument label from the actual inputs."""
    ann = BARS_PER_YEAR.get(interval.lower())
    if ann is None:
        raise ValueError(
            f"GATE_INTERVAL_UNSUPPORTED: {interval!r}; "
            f"known: {', '.join(sorted(BARS_PER_YEAR))}"
        )
    # The report used to hardcode EURUSD=X while the evaluator read whatever
    # --cache named, so a BTC-USD run was published as a EURUSD measurement.
    return ann, symbol or Path(cache).name.split("_")[0].upper()


def main():
    global CACHE, SYM, ANN
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget", type=float, default=1500.0)
    ap.add_argument("--interval", default="15m")
    ap.add_argument("--period", default="60d")
    ap.add_argument("--per", type=float, default=40.0)
    ap.add_argument("--cost-bps", type=float, default=DEFAULT_COST_BPS)
    ap.add_argument("--min-trades", type=int, default=MIN_TRADES)
    ap.add_argument("--cache", default=str(CACHE),
                    help="OHLCV CSV; defaults to the EURUSD M15 cache")
    ap.add_argument("--symbol", default=None,
                    help="instrument label for the report; inferred from --cache when omitted")
    args = ap.parse_args()

    CACHE = Path(args.cache)
    if not CACHE.exists():
        raise SystemExit(f"GATE_DATA_UNUSABLE: cache missing: {CACHE}")

    try:
        ANN, SYM = market_config(args.interval, CACHE, args.symbol)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc

    start = time.time()
    df = load_data(args.interval, args.period)

    existing = {}
    if GATE.exists():
        try:
            existing = json.loads(GATE.read_text())
        except Exception:
            existing = {}
    # Handle both old list format and new dict format
    done_list = existing.get("results", [])
    if isinstance(done_list, list):
        done = {item.get("strategy", ""): item for item in done_list if isinstance(item, dict) and "strategy" in item}
    else:
        done = done_list
    # A record measured on a different instrument is not evidence for this
    # one. Reusing it would silently transplant EURUSD verdicts onto BTC.
    if existing.get("data_cache") not in (None, CACHE.name):
        print(f"Cache changed to {CACHE.name}: discarding records from "
              f"{existing.get('data_cache')}")
        done = {}
    elif existing.get("data_cache") is None and done:
        print("Legacy records have no data_cache stamp; re-evaluating")
        done = {}
    print(f"Already evaluated: {len(done)}")

    # A record from the pre-cost gate measured gross P&L and had no trade
    # floor. Resuming from it would carry stale PASS verdicts into a stricter
    # run, so records that do not name their cost model are re-evaluated.
    stale = [n for n, r in done.items() if "cost_bps_per_side" not in r]
    for name in stale:
        done.pop(name, None)
    if stale:
        print(f"Invalidated {len(stale)} pre-cost records for re-evaluation")

    # The evaluator itself changed (bounded window, budget_limited status).
    # Keeping an older record would mix two measurement definitions in one
    # report, so every record not produced by this version is discarded.
    old_eval = [n for n, r in done.items()
                if r.get("evaluator_version") != EVALUATOR_VERSION]
    for name in old_eval:
        done.pop(name, None)
    if old_eval:
        print(f"Invalidated {len(old_eval)} records from an older evaluator")

    names = StrategyRegistry.list_strategies()
    strats = {name: name for name in names}
    order = sorted(strats)
    results = dict(done)
    for name in order:
        if name in results:
            continue
        if time.time() - start > args.budget:
            print(f"  budget reached, stopping. {len(results)} evaluated.")
            break
        try:
            inst = StrategyRegistry.create(name)
            if inst is None:
                raise LookupError("registry returned no instance")
        except Exception as e:
            results[name] = {"strategy": name, "status": "instantiate_error", "error": str(e), "pass": False, "evaluator_version": EVALUATOR_VERSION}
            GATE.write_text(json.dumps({"symbol": SYM, "interval": args.interval,
                                        "period": args.period, "n_registered": len(strats),
                                        "data_cache": CACHE.name,
                                        "results": results}, indent=2, default=str))
            continue
        rec = evaluate(name, inst, df, args.per,
                       cost_bps=args.cost_bps, min_trades=args.min_trades)
        results[name] = rec
        tag = "PASS" if rec.get("pass") else "fail"
        print(f"  {name:40s} {tag} sr={rec.get('sharpe')} ret={rec.get('return_pct')} dd={rec.get('max_drawdown')} [{rec.get('status')}]")
        # incremental save
        GATE.write_text(json.dumps({"symbol": SYM, "interval": args.interval,
                                    "period": args.period, "n_registered": len(strats),
                                    "data_cache": CACHE.name,
                                    "results": results}, indent=2, default=str))

    passed = sum(1 for r in results.values() if r.get("pass"))
    # "pass" is the consumer contract (hedge_fund/portfolio/main.py reads
    # .get("pass")); n_pass alone left that reader permanently False.
    meta = {"symbol": SYM, "interval": args.interval, "period": args.period,
            "n_registered": len(strats), "n_evaluated": len(results),
            "data_cache": CACHE.name,
            "n_pass": passed, "pass": bool(passed > 0),
            "cost_bps_per_side": float(args.cost_bps),
            "min_trades": int(args.min_trades),
            "evaluator_version": EVALUATOR_VERSION,
            "results": results}
    GATE.write_text(json.dumps(meta, indent=2, default=str))
    print(f"Backtest: {passed}/{len(strats)} pass gate (evaluated {len(results)})")


if __name__ == "__main__":
    main()
