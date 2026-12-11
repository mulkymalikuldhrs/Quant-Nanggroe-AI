"""
QNA Backtester
==============
Pure Python backtesting engine for 1000+ strategy variants.
Calculates: Sharpe, Sortino, Calmar, Max DD, Win Rate, Profit Factor, etc.

Enhanced reporting now includes:
- periodic/strategy comparison summaries
- trade-level drawdown duration and underwater metrics
- consecutive win/loss streaks

Usage:
  from quant_nanggroe.backtest.backtester import Backtester, BacktestResult, DataFetcher, BacktestReport
  bt = Backtester()
  results = bt.run_batch(variants, candles)
  results.sort(key=lambda r: r.sharpe, reverse=True)
  report = BacktestReport(results).summary()
"""

import json
import logging
import math
import os
import ssl
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    import pandas as pd
except Exception:  # pragma: no cover - optional dependency
    pd = None  # type: ignore

log = logging.getLogger(__name__)


def _ssl_ctx():
    verify = os.environ.get("QNAI_SSL_VERIFY", "1") == "1"
    ctx = ssl.create_default_context()
    ctx.check_hostname = verify
    ctx.verify_mode = ssl.CERT_REQUIRED if verify else ssl.CERT_NONE
    if not verify:
        log.warning("SSL verification DISABLED — set QNAI_SSL_VERIFY=1 in production")
    return ctx


class DataFetcher:
    """Fetch historical market data from CoinGecko."""

    CACHE_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "hist_cache"

    def __init__(self):
        self.CACHE_DIR.mkdir(parents=True, exist_ok=True)

    def _request(self, url, timeout=30):
        ctx = _ssl_ctx()
        req = urllib.request.Request(url)
        req.add_header("User-Agent", "QNA/2.0")
        return urllib.request.urlopen(req, timeout=timeout, context=ctx)

    def fetch_historical(self, coin_id="bitcoin", days=365) -> List[Dict]:
        """Fetch daily OHLC from CoinGecko, cached locally."""
        cache_file = self.CACHE_DIR / f"{coin_id}_{days}d.json"
        if cache_file.exists():
            age = time.time() - cache_file.stat().st_mtime
            if age < 3600:
                return json.loads(cache_file.read_text())

        # Try OHLC endpoint with max days
        for try_days in ["max", days, 365]:
            url = f"https://api.coingecko.com/api/v3/coins/{coin_id}/ohlc?vs_currency=usd&days={try_days}"
            try:
                with self._request(url) as resp:
                    raw = json.loads(resp.read())
                    if isinstance(raw, list) and len(raw) >= 30:
                        candles = []
                        for entry in raw:
                            candles.append({
                                "timestamp": entry[0] // 1000,
                                "open": float(entry[1]),
                                "high": float(entry[2]),
                                "low": float(entry[3]),
                                "close": float(entry[4]),
                                "volume": 0,
                            })
                        cache_file.write_text(json.dumps(candles))
                        return candles
            except Exception:
                continue

        # Fallback: use market_chart for price-only data, generate synthetic OHLC
        try:
            url = f"https://api.coingecko.com/api/v3/coins/{coin_id}/market_chart?vs_currency=usd&days={days}"
            with self._request(url) as resp:
                raw = json.loads(resp.read())
                prices = raw.get("prices", [])
                if len(prices) >= 30:
                    candles = []
                    for i in range(len(prices)):
                        ts, price = prices[i]
                        open_p = float(price)
                        prev = candles[-1]["close"] if candles else open_p
                        high = max(open_p, prev) * (1 + 0.005)
                        low = min(open_p, prev) * (1 - 0.005)
                        candles.append({
                            "timestamp": int(ts) // 1000,
                            "open": prev,
                            "high": high,
                            "low": low,
                            "close": open_p,
                            "volume": 0,
                        })
                    cache_file.write_text(json.dumps(candles))
                    return candles
        except Exception:
            pass

        raise RuntimeError(
            f"No real market data available for {coin_id} from any source. "
            "Cannot generate synthetic candles. Failing closed."
        )


class BacktestResult:
    """Backtest result for one strategy variant."""

    def __init__(self, strategy_name: str, params: Dict, template_name: str):
        self.strategy_name = strategy_name
        self.params = params
        self.template_name = template_name
        self.total_return = 0.0
        self.annual_return = 0.0
        self.sharpe = 0.0
        self.sortino = 0.0
        self.calmar = 0.0
        self.max_drawdown = 0.0
        self.win_rate = 0.0
        self.profit_factor = 0.0
        self.num_trades = 0
        self.avg_win = 0.0
        self.avg_loss = 0.0
        self.total_pnl = 0.0
        self.start_balance = 10000.0
        self.end_balance = 10000.0
        self.volatility = 0.0
        self.equity_curve: List[float] = []
        self.trades: List[Dict[str, Any]] = []
        self.daily_returns: List[float] = []
        self.max_drawdown_duration: Optional[float] = None
        self.underwater: Optional[float] = None
        self.consecutive_wins = 0
        self.consecutive_losses = 0

    def to_dict(self) -> Dict:
        return {
            "name": self.strategy_name,
            "template": self.template_name,
            "params": self.params,
            "total_return": round(self.total_return, 4),
            "annual_return": round(self.annual_return, 4),
            "sharpe": round(self.sharpe, 4),
            "sortino": round(self.sortino, 4),
            "calmar": round(self.calmar, 4),
            "max_drawdown": round(self.max_drawdown, 4),
            "win_rate": round(self.win_rate, 4),
            "profit_factor": round(self.profit_factor, 4),
            "num_trades": self.num_trades,
            "avg_win": round(self.avg_win, 2),
            "avg_loss": round(self.avg_loss, 2),
            "total_pnl": round(self.total_pnl, 2),
            "start_balance": self.start_balance,
            "end_balance": round(self.end_balance, 2),
            "volatility": round(self.volatility, 4),
            "max_drawdown_duration": (
                round(self.max_drawdown_duration, 4)
                if self.max_drawdown_duration is not None
                else None
            ),
            "underwater": round(self.underwater, 4) if self.underwater is not None else None,
            "consecutive_wins": self.consecutive_wins,
            "consecutive_losses": self.consecutive_losses,
        }

    def __repr__(self):
        return (f"<{self.strategy_name} Sharpe={self.sharpe:.2f} "
                f"Ret={self.total_return:.1%} DD={self.max_drawdown:.1%}>")


class BacktestReport:
    """Enhanced reporting aligned with freqtrade/qlib reporting workflows."""

    def __init__(self, results: List[BacktestResult]):
        self.results = sorted(results, key=lambda r: r.sharpe, reverse=True)

    def strategy_comparison(self) -> List[Dict[str, Any]]:
        rows = []
        for r in self.results:
            rows.append({
                "name": r.strategy_name,
                "template": r.template_name,
                "sharpe": round(r.sharpe, 4),
                "sortino": round(r.sortino, 4),
                "calmar": round(r.calmar, 4),
                "return": round(r.total_return, 4),
                "max_drawdown": round(r.max_drawdown, 4),
                "win_rate": round(r.win_rate, 4),
                "profit_factor": round(r.profit_factor, 4),
                "trades": r.num_trades,
            })
        return rows

    def periodic_breakdown(self, period: str = "day") -> List[Dict[str, Any]]:
        if pd is None:
            raise RuntimeError("pandas is required for periodic breakdown reports")

        stats = []
        for r in self.results:
            if not r.daily_returns:
                continue
            series = pd.Series(r.daily_returns)
            record = {
                "name": r.strategy_name,
                "period": period,
                "count": int(len(series)),
                "mean": round(float(series.mean()), 6),
                "std": round(float(series.std()), 6),
                "min": round(float(series.min()), 6),
                "max": round(float(series.max()), 6),
            }
            stats.append(record)
        return stats

    def summary(self) -> Dict[str, Any]:
        ranked = self.results
        return {
            "generated_at": datetime.now().isoformat(),
            "count": len(ranked),
            "top": [r.to_dict() for r in ranked[:20]],
            "comparison": self.strategy_comparison()[:50],
            "periodic_breakdown": self.periodic_breakdown("day")[:20],
        }


class Backtester:
    """Runs backtests for thousands of strategy variants."""

    START_BALANCE = 10000.0

    def run_batch(self, variants: List, candles: List[Dict],
                  progress_cb=None, max_strategies=0) -> List[BacktestResult]:
        """Backtest all strategy variants on the same candle data."""
        results = []
        total = len(variants)
        for idx, variant in enumerate(variants):
            if max_strategies > 0 and idx >= max_strategies:
                break
            result = self._backtest_one(variant, candles)
            results.append(result)
            if progress_cb:
                progress_cb(idx + 1, total, variant.name)
        results.sort(key=lambda r: r.sharpe, reverse=True)
        return results

    def _backtest_one(self, variant, candles) -> BacktestResult:
        """Run single strategy backtest with equity curve tracking."""
        result = BacktestResult(variant.name, variant.params, variant.template_name)
        signals = variant.generate_signals(candles)
        if not signals or len(signals) != len(candles):
            return result

        balance = self.START_BALANCE
        position = 0.0
        entry_price = 0.0
        peak = balance
        trades = []
        equity_curve = [balance]
        trade_pnls: List[float] = []

        # Signals are derived from bar i's own close, so bar i cannot also be the
        # fill bar.  Execute signals[i] at candles[i + 1]["open"] and mark equity
        # on that bar's close.  Filling signals[i] at candles[i]["close"] books a
        # one-bar lookahead (see tests/test_dhaher_lookahead.py).
        for i in range(1, len(candles)):
            price = candles[i]["open"]
            mark = candles[i]["close"]
            signal = signals[i - 1]

            # Skip if we can't trade (not enough data for indicator)
            if price <= 0:
                equity_curve.append(balance)
                continue

            # Execute signals
            if signal == 1 and position <= 0:
                # Close short if any
                if position < 0:
                    pnl = (entry_price - price) * abs(position)
                    balance += pnl
                    trade = {
                        "entry": entry_price,
                        "exit": price,
                        "side": "short",
                        "pnl": pnl,
                    }
                    trades.append(trade)
                    trade_pnls.append(pnl)
                    position = 0
                # Open long
                position = balance * 0.0025 / price
                entry_price = price

            elif signal == -1 and position >= 0:
                # Close long if any
                if position > 0:
                    pnl = (price - entry_price) * position
                    balance += pnl
                    trade = {
                        "entry": entry_price,
                        "exit": price,
                        "side": "long",
                        "pnl": pnl,
                    }
                    trades.append(trade)
                    trade_pnls.append(pnl)
                    position = 0
                # Open short
                position = -balance * 0.25 / price
                entry_price = price

            # Calculate equity (mark on this bar's close, not the fill price)
            equity = balance + (position * mark if position >= 0
                                else position * (2 * entry_price - mark))
            equity_curve.append(equity)
            if equity > peak:
                peak = equity

        # Close any remaining position
        if position != 0:
            price = candles[-1]["close"]
            pnl = (price - entry_price) * position if position > 0 else (entry_price - price) * abs(position)
            balance += pnl
            trade = {
                "entry": entry_price,
                "exit": price,
                "side": "long" if position > 0 else "short",
                "pnl": pnl,
            }
            trades.append(trade)
            trade_pnls.append(pnl)
            position = 0
        equity_curve[-1] = balance

        # Calculate metrics
        result.start_balance = self.START_BALANCE
        result.end_balance = balance
        result.total_pnl = balance - self.START_BALANCE
        result.total_return = (balance - self.START_BALANCE) / self.START_BALANCE
        result.annual_return = result.total_return / (len(candles) / 365) if candles else 0
        result.num_trades = len([p for p in trade_pnls if abs(p) > 0])
        result.trades = trades
        result.equity_curve = equity_curve

        # Max drawdown + duration + underwater
        running_peak = self.START_BALANCE
        max_dd = 0.0
        max_dd_high = self.START_BALANCE
        max_dd_low = self.START_BALANCE
        dd_high_idx = 0
        dd_low_idx = 0
        peak_idx = 0
        underwater = 0.0
        for idx, eq in enumerate(equity_curve):
            if eq >= running_peak:
                running_peak = eq
                peak_idx = idx
            dd = (running_peak - eq) / running_peak if running_peak > 0 else 0.0
            if dd > max_dd:
                max_dd = dd
                max_dd_high = running_peak
                max_dd_low = eq
                dd_high_idx = peak_idx
                dd_low_idx = idx
            current_underwater = dd
            if current_underwater > underwater:
                underwater = current_underwater

        result.max_drawdown = max_dd
        result.max_drawdown_duration = max(dd_low_idx - dd_high_idx, 0)
        result.underwater = underwater

        # Win rate & profit factor
        wins = [p for p in trade_pnls if p > 0]
        losses = [p for p in trade_pnls if p < 0]
        result.win_rate = len(wins) / len(trade_pnls) if trade_pnls else 0.0
        result.avg_win = sum(wins) / len(wins) if wins else 0.0
        result.avg_loss = abs(sum(losses) / len(losses)) if losses else 0.0
        result.profit_factor = abs(sum(wins) / sum(losses)) if losses and sum(losses) != 0 else 0.0

        # Consecutive streaks
        consecutive_wins = 0
        consecutive_losses = 0
        current_win_streak = 0
        current_loss_streak = 0
        for p in trade_pnls:
            if p > 0:
                current_win_streak += 1
                current_loss_streak = 0
                if current_win_streak > consecutive_wins:
                    consecutive_wins = current_win_streak
            elif p < 0:
                current_loss_streak += 1
                current_win_streak = 0
                if current_loss_streak > consecutive_losses:
                    consecutive_losses = current_loss_streak
        result.consecutive_wins = consecutive_wins
        result.consecutive_losses = consecutive_losses

        # Calmar ratio
        result.calmar = abs(result.annual_return / max_dd) if max_dd > 0 else 0.0

        # Daily returns for Sharpe & Sortino
        daily_returns = []
        for j in range(1, len(equity_curve)):
            prev = equity_curve[j - 1]
            if prev > 0:
                daily_returns.append((equity_curve[j] - prev) / prev)
        result.daily_returns = daily_returns

        if daily_returns:
            mean_ret = sum(daily_returns) / len(daily_returns)
            variance = sum((r - mean_ret) ** 2 for r in daily_returns) / len(daily_returns)
            result.volatility = math.sqrt(variance) if variance > 0 else 0.0

            # Sharpe (annualized, risk-free = 0.05)
            rf_daily = 0.05 / 365
            excess = [r - rf_daily for r in daily_returns]
            mean_excess = sum(excess) / len(excess)
            std_excess = math.sqrt(sum((e - mean_excess) ** 2 for e in excess) / len(excess)) if len(excess) > 1 else 0.0
            result.sharpe = (mean_excess / std_excess * math.sqrt(365)) if std_excess > 0 else 0.0

            # Sortino (downside deviation only)
            neg_returns = [r for r in daily_returns if r < 0]
            if neg_returns:
                downside_var = sum(r ** 2 for r in neg_returns) / len(neg_returns)
                downside_std = math.sqrt(downside_var)
                result.sortino = (mean_ret - rf_daily) / downside_std * math.sqrt(365) if downside_std > 0 else 0.0
            else:
                result.sortino = result.sharpe

        return result

    def rank(self, results: List[BacktestResult],
             min_sharpe=0.5, max_dd=0.30, min_trades=5, top_n=20) -> List[BacktestResult]:
        """Filter and rank backtest results by composite score."""
        filtered = [r for r in results
                    if r.sharpe >= min_sharpe
                    and r.max_drawdown <= max_dd
                    and r.num_trades >= min_trades
                    and r.total_return > 0]

        # Composite score: 50% Sharpe, 30% Calmar, 20% Win Rate
        max_sharpe = max(r.sharpe for r in filtered) if filtered else 1
        max_calmar = max(r.calmar for r in filtered) if filtered else 1

        for r in filtered:
            s_score = r.sharpe / max_sharpe if max_sharpe > 0 else 0
            c_score = r.calmar / max_calmar if max_calmar > 0 else 0
            r._score = 0.5 * s_score + 0.3 * c_score + 0.2 * r.win_rate

        filtered.sort(key=lambda r: r._score, reverse=True)
        return filtered[:top_n]

    def export_deploy(self, results: List[BacktestResult], filepath: str):
        """Export top strategies for deployment to live engine."""
        report = BacktestReport(results)
        data = {
            "generated": datetime.now().isoformat(),
            "count": len(results),
            "strategies": [r.to_dict() for r in results],
            "summary": report.summary(),
        }
        Path(filepath).write_text(json.dumps(data, indent=2))
        return data
