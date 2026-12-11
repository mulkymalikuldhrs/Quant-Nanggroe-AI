"""Committee Agents — Bull, Bear, Macro, Risk, Execution."""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

import numpy as np

logger = logging.getLogger("QNA.Committee.Agents")


@dataclass
class AgentVote:
    agent_name: str
    bias: str  # "bullish", "bearish", "neutral"
    confidence: float  # 0.0-1.0
    evidence: list[str] = field(default_factory=list)
    reasoning: str = ""


class BaseAgent(ABC):
    name: str = "base"

    @abstractmethod
    def analyze(self, symbol: str, df: Any, **kwargs) -> AgentVote:
        ...


class BullAnalyst(BaseAgent):
    """Looks for reasons TO BUY. Aggressive, momentum-focused."""
    name = "bull_analyst"

    def analyze(self, symbol: str, df: Any, **kwargs) -> AgentVote:
        if df is None or len(df) < 50:
            return AgentVote(self.name, "neutral", 0.0, ["insufficient data"])

        evidence = []
        score = 0.0
        close = df["close"].values
        high = df["high"].values
        low = df["low"].values
        vol = df["volume"].values if "volume" in df.columns else None

        # RSI oversold / approaching oversold
        rsi = self._rsi(close, 14)
        if rsi < 30:
            evidence.append(f"RSI oversold at {rsi:.1f}")
            score += 0.35
        elif rsi < 40:
            evidence.append(f"RSI approaching oversold at {rsi:.1f}")
            score += 0.20

        # MACD bullish crossover
        macd_line, signal_line = self._macd(close)
        if macd_line[-1] > signal_line[-1] and macd_line[-2] <= signal_line[-2]:
            evidence.append("MACD bullish crossover")
            score += 0.30

        # Price above EMA 20
        ema20 = self._ema(close, 20)
        if close[-1] > ema20[-1]:
            evidence.append(f"Price above EMA20 ({close[-1]:.5f} > {ema20[-1]:.5f})")
            score += 0.15

        # Price above EMA 50 (stronger trend confirmation)
        ema50 = self._ema(close, 50)
        if close[-1] > ema50[-1]:
            evidence.append(f"Price above EMA50 ({close[-1]:.5f} > {ema50[-1]:.5f})")
            score += 0.15

        # EMA20 above EMA50 (golden cross setup)
        if ema20[-1] > ema50[-1]:
            evidence.append("EMA20 > EMA50 (golden cross alignment)")
            score += 0.20

        # Bollinger Bands squeeze / lower band touch
        bb_upper, bb_middle, bb_lower = self._bollinger_bands(close, 20, 2)
        if close[-1] <= bb_lower[-1] * 1.002:  # near lower band
            evidence.append(f"Price near BB lower band ({close[-1]:.5f} <= {bb_lower[-1]:.5f})")
            score += 0.25
        bb_width = (bb_upper[-1] - bb_lower[-1]) / bb_middle[-1]
        if bb_width < 0.02:  # squeeze
            evidence.append(f"Bollinger Bands squeeze (width {bb_width:.3f})")
            score += 0.15

        # Stochastic oversold
        stoch_k, stoch_d = self._stochastic(high, low, close, 14, 3)
        if stoch_k < 20 and stoch_d < 20:
            evidence.append(f"Stochastic oversold (K={stoch_k:.1f}, D={stoch_d:.1f})")
            score += 0.20
        elif stoch_k < 30 and stoch_d < 30:
            evidence.append(f"Stochastic approaching oversold (K={stoch_k:.1f}, D={stoch_d:.1f})")
            score += 0.10

        # Volume spike on up move
        if vol is not None and len(vol) > 20:
            avg_vol = np.mean(vol[-20:])
            if vol[-1] > avg_vol * 1.5 and close[-1] > close[-2]:
                evidence.append(f"Bullish volume spike: {vol[-1]/avg_vol:.1f}x average on up close")
                score += 0.20

        # Higher high + higher low pattern (uptrend)
        if len(high) >= 5 and len(low) >= 5:
            recent_highs = high[-5:]
            recent_lows = low[-5:]
            higher_highs = all(recent_highs[i] <= recent_highs[i+1] for i in range(len(recent_highs)-1))
            higher_lows = all(recent_lows[i] <= recent_lows[i+1] for i in range(len(recent_lows)-1))
            if higher_highs and higher_lows:
                evidence.append("Higher high + higher low pattern (5 bars) — uptrend")
                score += 0.25
            elif higher_lows:
                evidence.append("Higher low pattern (5 bars)")
                score += 0.15

        # ADX > 25 (trending market)
        adx = self._adx(high, low, close, 14)
        if adx > 25:
            evidence.append(f"ADX {adx:.1f} > 25 — strong trend")
            score += 0.15

        # Support bounce
        if len(low) >= 20:
            support = np.min(low[-20:-5])
            if abs(close[-1] - support) / support < 0.003 and close[-1] > low[-1]:
                evidence.append(f"Bounce off support at {support:.5f}")
                score += 0.20

        confidence = min(1.0, score)
        bias = "bullish" if confidence >= 0.1 else "neutral"
        return AgentVote(self.name, bias, confidence, evidence,
                         f"Found {len(evidence)} bullish signals, score={score:.2f}")

    @staticmethod
    def _rsi(close, period=14):
        deltas = np.diff(close)
        gains = np.where(deltas > 0, deltas, 0)
        losses = np.where(deltas < 0, -deltas, 0)
        avg_gain = np.mean(gains[-period:])
        avg_loss = np.mean(losses[-period:])
        if avg_loss == 0:
            return 100.0
        rs = avg_gain / avg_loss
        return 100.0 - (100.0 / (1.0 + rs))

    @staticmethod
    def _macd(close, fast=12, slow=26, signal=9):
        def ema(data, span):
            alpha = 2 / (span + 1)
            result = np.zeros_like(data, dtype=float)
            result[0] = data[0]
            for i in range(1, len(data)):
                result[i] = alpha * data[i] + (1 - alpha) * result[i-1]
            return result
        ema_fast = ema(close, fast)
        ema_slow = ema(close, slow)
        macd_line = ema_fast - ema_slow
        signal_line = ema(macd_line, signal)
        return macd_line, signal_line

    @staticmethod
    def _ema(data, period):
        alpha = 2 / (period + 1)
        result = np.zeros_like(data, dtype=float)
        result[0] = data[0]
        for i in range(1, len(data)):
            result[i] = alpha * data[i] + (1 - alpha) * result[i-1]
        return result

    @staticmethod
    def _bollinger_bands(close, period=20, std_dev=2):
        sma = np.zeros_like(close, dtype=float)
        upper = np.zeros_like(close, dtype=float)
        lower = np.zeros_like(close, dtype=float)
        for i in range(period - 1, len(close)):
            window = close[i-period+1:i+1]
            sma[i] = np.mean(window)
            std = np.std(window)
            upper[i] = sma[i] + std_dev * std
            lower[i] = sma[i] - std_dev * std
        # Fill initial values
        sma[:period-1] = sma[period-1]
        upper[:period-1] = upper[period-1]
        lower[:period-1] = lower[period-1]
        return upper, sma, lower

    @staticmethod
    def _stochastic(high, low, close, k_period=14, d_period=3):
        lowest_low = np.zeros_like(close, dtype=float)
        highest_high = np.zeros_like(close, dtype=float)
        for i in range(k_period - 1, len(close)):
            window_low = low[i-k_period+1:i+1]
            window_high = high[i-k_period+1:i+1]
            lowest_low[i] = np.min(window_low)
            highest_high[i] = np.max(window_high)
        lowest_low[:k_period-1] = lowest_low[k_period-1]
        highest_high[:k_period-1] = highest_high[k_period-1]

        k = 100 * (close - lowest_low) / (highest_high - lowest_low + 1e-10)
        # Smooth K to get D
        d = np.zeros_like(k)
        d[0] = k[0]
        alpha = 2 / (d_period + 1)
        for i in range(1, len(k)):
            d[i] = alpha * k[i] + (1 - alpha) * d[i-1]
        return k[-1], d[-1]

    @staticmethod
    def _adx(high, low, close, period=14):
        """Calculate ADX (Average Directional Index)."""
        if len(high) < period + 1:
            return 0.0

        plus_dm = np.zeros(len(high))
        minus_dm = np.zeros(len(high))
        tr = np.zeros(len(high))

        for i in range(1, len(high)):
            up_move = high[i] - high[i-1]
            down_move = low[i-1] - low[i]

            plus_dm[i] = up_move if (up_move > down_move and up_move > 0) else 0
            minus_dm[i] = down_move if (down_move > up_move and down_move > 0) else 0

            tr[i] = max(
                high[i] - low[i],
                abs(high[i] - close[i-1]),
                abs(low[i] - close[i-1])
            )

        # Smooth with Wilder's smoothing (EMA with alpha=1/period)
        alpha = 1 / period
        plus_di = np.zeros(len(high))
        minus_di = np.zeros(len(high))
        atr = np.zeros(len(high))

        plus_di[period] = 100 * np.mean(plus_dm[1:period+1]) / np.mean(tr[1:period+1])
        minus_di[period] = 100 * np.mean(minus_dm[1:period+1]) / np.mean(tr[1:period+1])
        atr[period] = np.mean(tr[1:period+1])

        for i in range(period + 1, len(high)):
            plus_di[i] = 100 * (plus_di[i-1] * (period - 1) + plus_dm[i]) / (atr[i-1] * (period - 1) + tr[i])
            minus_di[i] = 100 * (minus_di[i-1] * (period - 1) + minus_dm[i]) / (atr[i-1] * (period - 1) + tr[i])
            atr[i] = (atr[i-1] * (period - 1) + tr[i]) / period

        dx = 100 * np.abs(plus_di - minus_di) / (plus_di + minus_di + 1e-10)
        adx = np.mean(dx[-period:])
        return adx


class BearAnalyst(BaseAgent):
    """Looks for reasons TO SELL. Skeptical, resistance-focused."""
    name = "bear_analyst"

    def analyze(self, symbol: str, df: Any, **kwargs) -> AgentVote:
        if df is None or len(df) < 50:
            return AgentVote(self.name, "neutral", 0.0, ["insufficient data"])

        evidence = []
        score = 0.0
        close = df["close"].values
        high = df["high"].values
        low = df["low"].values
        vol = df["volume"].values if "volume" in df.columns else None

        # RSI overbought / approaching overbought
        rsi = BullAnalyst._rsi(close, 14)
        if rsi > 70:
            evidence.append(f"RSI overbought at {rsi:.1f}")
            score += 0.35
        elif rsi > 60:
            evidence.append(f"RSI approaching overbought at {rsi:.1f}")
            score += 0.20

        # MACD bearish crossover
        macd_line, signal_line = BullAnalyst._macd(close)
        if macd_line[-1] < signal_line[-1] and macd_line[-2] >= signal_line[-2]:
            evidence.append("MACD bearish crossover")
            score += 0.30

        # Price below EMA 20
        ema20 = BullAnalyst._ema(close, 20)
        if close[-1] < ema20[-1]:
            evidence.append(f"Price below EMA20 ({close[-1]:.5f} < {ema20[-1]:.5f})")
            score += 0.15

        # Price below EMA 50 (stronger trend confirmation)
        ema50 = BullAnalyst._ema(close, 50)
        if close[-1] < ema50[-1]:
            evidence.append(f"Price below EMA50 ({close[-1]:.5f} < {ema50[-1]:.5f})")
            score += 0.15

        # EMA20 below EMA50 (death cross setup)
        if ema20[-1] < ema50[-1]:
            evidence.append("EMA20 < EMA50 (death cross alignment)")
            score += 0.20

        # Bollinger Bands upper band touch
        bb_upper, bb_middle, bb_lower = BullAnalyst._bollinger_bands(close, 20, 2)
        if close[-1] >= bb_upper[-1] * 0.998:  # near upper band
            evidence.append(f"Price near BB upper band ({close[-1]:.5f} >= {bb_upper[-1]:.5f})")
            score += 0.25
        bb_width = (bb_upper[-1] - bb_lower[-1]) / bb_middle[-1]
        if bb_width < 0.02:  # squeeze — can break either way
            evidence.append(f"Bollinger Bands squeeze (width {bb_width:.3f})")
            score += 0.10  # smaller weight for bear, squeeze is neutral

        # Stochastic overbought
        stoch_k, stoch_d = BullAnalyst._stochastic(high, low, close, 14, 3)
        if stoch_k > 80 and stoch_d > 80:
            evidence.append(f"Stochastic overbought (K={stoch_k:.1f}, D={stoch_d:.1f})")
            score += 0.20
        elif stoch_k > 70 and stoch_d > 70:
            evidence.append(f"Stochastic approaching overbought (K={stoch_k:.1f}, D={stoch_d:.1f})")
            score += 0.10

        # Volume spike on down move
        if vol is not None and len(vol) > 20:
            avg_vol = np.mean(vol[-20:])
            if vol[-1] > avg_vol * 1.5 and close[-1] < close[-2]:
                evidence.append(f"Bearish volume spike: {vol[-1]/avg_vol:.1f}x average on down close")
                score += 0.20

        # Lower high + lower low pattern (downtrend)
        if len(high) >= 5 and len(low) >= 5:
            recent_highs = high[-5:]
            recent_lows = low[-5:]
            lower_highs = all(recent_highs[i] >= recent_highs[i+1] for i in range(len(recent_highs)-1))
            lower_lows = all(recent_lows[i] >= recent_lows[i+1] for i in range(len(recent_lows)-1))
            if lower_highs and lower_lows:
                evidence.append("Lower high + lower low pattern (5 bars) — downtrend")
                score += 0.25
            elif lower_highs:
                evidence.append("Lower high pattern (5 bars)")
                score += 0.15

        # ADX > 25 (trending market)
        adx = BullAnalyst._adx(high, low, close, 14)
        if adx > 25:
            evidence.append(f"ADX {adx:.1f} > 25 — strong trend")
            score += 0.15

        # Resistance rejection
        if len(high) >= 20:
            resistance = np.max(high[-20:-5])
            if abs(close[-1] - resistance) / resistance < 0.003 and close[-1] < high[-1]:
                evidence.append(f"Rejection at resistance {resistance:.5f}")
                score += 0.20

        confidence = min(1.0, score)
        bias = "bearish" if confidence >= 0.1 else "neutral"
        return AgentVote(self.name, bias, confidence, evidence,
                         f"Found {len(evidence)} bearish signals, score={score:.2f}")


class MacroAnalyst(BaseAgent):
    """Big picture: regime, correlations, session timing."""
    name = "macro_analyst"

    def analyze(self, symbol: str, df: Any, **kwargs) -> AgentVote:
        evidence = []
        score = 0.0

        regime = kwargs.get("regime", "unknown")

        # Regime alignment
        if regime in ("trending", "momentum"):
            # Trending markets favor momentum strategies
            close = df["close"].values if df is not None and len(df) > 0 else []
            if len(close) > 20:
                sma20 = np.mean(close[-20:])
                if close[-1] > sma20:
                    evidence.append("Trending regime + price above SMA20 → bullish alignment")
                    score += 0.25
                else:
                    evidence.append("Trending regime + price below SMA20 → bearish alignment")
                    score += 0.25  # Both directions get weight, bias from price position
        elif regime in ("ranging", "mean_reversion"):
            evidence.append("Range-bound regime → mean reversion bias")
            score += 0.15

        # Data pipeline sentiment
        try:
            from quant_nanggroe.engine.agentic.data_pipeline import DataPipeline
            pipeline = DataPipeline()
            sentiment = pipeline.get_sentiment(symbol)
            if sentiment.confidence > 0.3:
                evidence.append(f"News sentiment: {sentiment.news_sentiment:+.2f}, COT bias: {sentiment.cot_bias:+.2f}")
                score += sentiment.overall_score * 0.30  # increased from 0.2
        except Exception:
            pass

        # CME FedWatch — Fed Funds futures probability (fail-closed, zero behavior change if unavailable)
        try:
            from quant_nanggroe.engine.macro.fedwatch import get_fedwatch_summary, get_symbol_impact
            fw = get_fedwatch_summary(symbol)
            if fw:
                evidence.append(fw["evidence"])
                score += fw["score"]
            impact = get_symbol_impact(symbol)
            if impact and impact.get("bias") not in (None, "neutral"):
                evidence.append(impact["evidence"])
                # small directional nudge aligned with asset-class bias
                if impact["bias"] in ("bullish", "USD_bullish", "risk_on"):
                    score += 0.05 if impact["strength"] in ("moderate", "strong") else 0.02  # increased
                elif impact["bias"] in ("bearish", "USD_bearish"):
                    score -= 0.05 if impact["strength"] in ("moderate", "strong") else 0.02  # increased
        except Exception:
            pass

        # Session timing (forex)
        if "XAU" not in symbol and "BTC" not in symbol:
            from datetime import datetime, timezone
            now = datetime.now(timezone.utc)
            hour = now.hour
            if 7 <= hour <= 16:  # London + NY overlap
                evidence.append(f"Active session (UTC {hour}:00) → higher liquidity")
                score += 0.15  # increased from 0.1
            elif hour >= 22 or hour <= 5:
                evidence.append(f"Asian session (UTC {hour}:00) → lower liquidity")
                score -= 0.10

        # Volatility regime
        if df is not None and len(df) > 14:
            close = df["close"].values
            returns = np.diff(np.log(close[-15:]))
            vol_14 = np.std(returns) * np.sqrt(252)
            if vol_14 > 0.20:
                evidence.append(f"High annualized vol: {vol_14:.1%} → wider stops needed")
                score += 0.10  # increased from 0.05
            elif vol_14 < 0.05:
                evidence.append(f"Low annualized vol: {vol_14:.1%} → tight range")
                score -= 0.05

        # Correlation proxy: USD index impact (simplified)
        if df is not None and len(df) > 20:
            close = df["close"].values
            returns = np.diff(np.log(close[-20:]))
            # Negative skew = crash risk
            skew = self._skew(returns)
            if skew < -0.5:
                evidence.append(f"Negative return skew ({skew:.2f}) → downside tail risk")
                score -= 0.10
            elif skew > 0.5:
                evidence.append(f"Positive return skew ({skew:.2f}) → upside potential")
                score += 0.10

        confidence = min(1.0, max(0.0, abs(score)))
        bias = "bullish" if score > 0.1 else ("bearish" if score < -0.1 else "neutral")  # threshold 0.1 from 0.02
        return AgentVote(self.name, bias, confidence, evidence,
                         f"Macro score: {score:+.2f}")

    @staticmethod
    def _skew(data):
        """Calculate skewness."""
        n = len(data)
        if n < 3:
            return 0.0
        mean = np.mean(data)
        std = np.std(data)
        if std == 0:
            return 0.0
        return np.mean(((data - mean) / std) ** 3)


class RiskOfficer(BaseAgent):
    """ABSOLUTE VETO POWER. Checks portfolio risk, drawdown, correlation."""
    name = "risk_officer"

    def analyze(self, symbol: str, df: Any, **kwargs) -> AgentVote:
        evidence = []
        approved = True

        # Use real risk constants from engine.risk.constants
        try:
            from quant_nanggroe.engine.risk.constants import MAX_DAILY_LOSS, MAX_WEEKLY_LOSS
            daily_limit = MAX_DAILY_LOSS      # 1%
            weekly_limit = MAX_WEEKLY_LOSS    # 3%
        except ImportError:
            daily_limit = 0.01
            weekly_limit = 0.03

        portfolio_state = kwargs.get("portfolio_state", {})
        current_equity = portfolio_state.get("equity", 0)
        daily_pnl = portfolio_state.get("daily_pnl", 0)
        open_positions = portfolio_state.get("open_positions", 0)
        max_drawdown = portfolio_state.get("max_drawdown", 0)

        # Fail-closed: unknown equity = cannot verify limits = VETO.
        if not current_equity or current_equity <= 0:
            return AgentVote(self.name, "bearish", 0.0,
                             ["Portfolio equity unknown — cannot verify loss limits"],
                             "VETOED")

        # Daily loss limit
        if current_equity > 0 and daily_pnl < 0:
            daily_loss_pct = abs(daily_pnl) / current_equity
            if daily_loss_pct >= daily_limit:
                evidence.append(f"Daily loss limit hit: {daily_loss_pct:.2%} >= {daily_limit:.0%}")
                approved = False

        # Max drawdown. The producer (autonomous.py:1051) emits DOLLARS --
        # peak_equity minus current_equity -- while `weekly_limit` is a
        # FRACTION (constants.py:93). Comparing them directly meant any
        # account above ~$33 equity vetoed ALL trading permanently: a $0.04
        # drawdown "breached" a 0.03 limit. The sibling daily check above
        # normalises correctly, confirming this was the odd one out rather
        # than an intentional convention.
        #
        # Normalised here against current equity, which is the same base the
        # daily check uses. No limit value was changed.
        drawdown_pct = abs(max_drawdown) / current_equity
        if drawdown_pct >= weekly_limit:
            evidence.append(f"Max drawdown breached: {drawdown_pct:.2%} >= {weekly_limit:.0%}")
            approved = False

        # Max open positions (5)
        if open_positions >= 5:
            evidence.append(f"Max positions reached: {open_positions} >= 5")
            approved = False

        # Position sizing sanity
        lot_size = kwargs.get("lot_size", 0.01)
        if lot_size > 1.0:
            evidence.append(f"Lot size too large: {lot_size} > 1.0")
            approved = False

        confidence = 1.0 if approved else 0.0
        bias = "neutral" if approved else "bearish"
        return AgentVote(self.name, bias, confidence, evidence,
                         "APPROVED" if approved else "VETOED")


class ExecutionAgent(BaseAgent):
    """Precision entry/exit logic. Runs after approval."""
    name = "execution_agent"

    def analyze(self, symbol: str, df: Any, **kwargs) -> AgentVote:
        # Execution agent doesn't vote — it computes entry/exit
        entry = kwargs.get("entry_price", 0.0)
        atr = kwargs.get("atr", 0.0)
        side = kwargs.get("side", "buy")
        timeframe = kwargs.get("timeframe", "M15")

        from quant_nanggroe.engine.risk.trading_profile import compute_sl_tp, detect_profile
        profile = detect_profile(timeframe)
        sltp = compute_sl_tp(side=side, entry_price=entry, atr_value=atr, timeframe=timeframe)

        return AgentVote(
            self.name, "neutral", 1.0,
            [f"SL={sltp['sl']:.5f}", f"TP={sltp['tp']:.5f}",
             f"profile={profile.name}", f"R:R={profile.rr_target}"],
            f"Execution ready: {side} @ {entry:.5f}")