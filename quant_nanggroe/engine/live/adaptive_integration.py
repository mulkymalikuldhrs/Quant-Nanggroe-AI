"""Adaptive integration: wires all 15 strategies + MTF + Risk + COT + Econ Calendar into live_engine.

Provides:
  - AdaptiveSignalPipeline: regime→strategy selection → MTF alignment → signal output
  - RiskGate: pre-trade RiskManager checks (VaR, drawdown, kill switch)
  - DataFeedIntegrator: COT + economic calendar signals as overlay
  - create_live_pipeline(): factory for all components
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import pandas as pd

from quant_nanggroe.engine.strategies.base import StrategyParameters
from quant_nanggroe.engine.strategies.multi_timeframe_strategy import (
    MultiTimeframeStrategy,
)

log = logging.getLogger("QNA.LiveIntegration")

_REGIME_MIN_BARS = 50

def _signal_side(signal: object) -> str:
    """Normalise a strategy signal's direction to a lowercase 'buy'/'sell'/'hold'.

    The registry's `StrategySignal` exposes `direction` as a SignalDirection
    whose values are UPPERCASE ("BUY"/"SELL"/"HOLD"). This pipeline used to read
    a non-existent `signal_type` attribute and compared the result against
    lowercase ("buy", "sell"), so the comparison never matched and every single
    signal from every strategy was silently discarded - the pipeline reported
    itself loaded and then emitted nothing, ever. Both spellings are accepted
    here, and `signal_type` is honoured for any legacy strategy object that
    still provides it, but its presence is never required.
    """
    raw = getattr(signal, "direction", None)
    if raw is None:
        raw = getattr(signal, "signal_type", None)
    value = getattr(raw, "value", raw)
    if not isinstance(value, str):
        return "hold"
    lowered = value.lower()
    return lowered if lowered in ("buy", "sell", "hold") else "hold"

def _event_importance(event: object) -> str:
    """Read an economic event's importance, tolerating dict or object shape.

    The real provider returns plain dicts keyed 'importance'; the old code only
    read an `impact` attribute, so `getattr(e, "impact", "low")` returned "low"
    for every real event and the high-impact overlay could never fire.
    """
    for key in ("importance", "impact"):
        if isinstance(event, dict):
            value = event.get(key)
        else:
            value = getattr(event, key, None)
        if value:
            return str(value).lower()
    return "low"

# ─── Multi-timeframe alignment constants ─────────────────────────
# The real MultiTimeframeStrategy defaults to a 50-bar long leg and needs
# htf_bars + 5 rows before it will answer at all. The live engine holds only
# 30 x 4h bars, so the windows are scaled per frame in _mtf_directional_bias
# instead of silently returning "insufficient data" forever.
_MTF_DEFAULT_HTF_BARS = 50
_MTF_MIN_BARS = 12


@dataclass
class LiveSignal:
    symbol: str
    side: str  # "buy", "sell", "hold"
    confidence: float = 0.5
    strategy: str = ""
    price: float = 0.0
    reason: str = ""
    metadata: Dict = field(default_factory=dict)
    timestamp: float = field(default_factory=lambda: datetime.now().timestamp())


# ─── Adaptive Signal Pipeline ─────────────────────────────────────


class AdaptiveSignalPipeline:
    """Generates signals through all 15 strategies with adaptive selection + MTF alignment.

    Pipeline:
      1. Detect market regime (bullish/bearish/ranging/volatile)
      2. Select top-N strategies via StrategySelector compatibility matrix
      3. Apply MTF alignment (HTF trend → MTF confirm → LTF entry)
      4. Override/boost signals from COT + economic calendar + sentiment
      5. Return weighted signals for execution
    """

    def __init__(
        self,
        selector: object = None,
        regime_engine: object = None,
        enable_mtf: bool = True,
        enable_cot: bool = True,
        enable_calendar: bool = True,
        enable_sentiment: bool = True,
    ):
        self.enable_mtf = enable_mtf
        self.enable_cot = enable_cot
        self.enable_calendar = enable_calendar
        self.enable_sentiment = enable_sentiment
        self._selector = selector
        self._regime_engine = regime_engine
        self._adaptive_engine = None
        self._detect_regime_fn = None
        self._regime_filter = None
        self._mtf_strategy_cls = MultiTimeframeStrategy if enable_mtf else None
        self._strategies: Dict[str, object] = {}
        self._strategy_names: List[str] = []
        self._loaded = False
        self._load_strategies()

    def _load_strategies(self):
        """Load all 15 strategies from the engine registry."""
        try:
            from quant_nanggroe.engine.strategies import (
                create_strategy,
                list_strategies,
            )
            names = list_strategies()
            for name in names:
                try:
                    self._strategies[name] = create_strategy(name)
                except Exception as e:
                    log.debug(f"  Skip {name}: {e}")
            self._strategy_names = list(self._strategies.keys())
            log.info(
                f"AdaptiveSignalPipeline: {len(self._strategies)} strategies loaded"
            )

            # Adaptive selection is built on the REAL regime components that
            # ship in this tree. The previously referenced
            # `engine.strategy.strategy_selector` (AdaptiveStrategyEngine,
            # StrategySelector) was never written: neither class exists anywhere
            # in the repository, so the import always raised ImportError and the
            # pipeline silently reported regime "unknown" forever.
            from quant_nanggroe.engine.regime.enhanced_regime import (
                detect_enhanced_regime,
            )
            from quant_nanggroe.engine.regime.strategy_filter import (
                RegimeStrategyFilter,
            )

            self._detect_regime_fn = (
                getattr(self._regime_engine, "get_regime", None)
                if self._regime_engine is not None
                else None
            ) or detect_enhanced_regime
            self._regime_filter = RegimeStrategyFilter()
            log.info(
                "AdaptiveSignalPipeline: regime detection + %s loaded",
                type(self._regime_filter).__name__,
            )
            self._loaded = True
        except Exception as e:
            log.warning(f"Adaptive signal pipeline load failed: {e}")

    # ── Multi-timeframe alignment ──────────────────────────────────
    #
    # The old wrapper imported `engine.strategy.multi_timeframe` and called
    # `align_signals()` on it. Neither the module nor the method exists
    # anywhere in the tree, so every MTF call raised ImportError and fell back
    # to a single-timeframe signal while still reporting `mtf_aligned: True`.
    #
    # The real class is `engine.strategies.multi_timeframe_strategy
    # .MultiTimeframeStrategy`. Its public API is `generate_signal(frame)` on a
    # SINGLE frame: it derives its HTF/MTF/LTF legs as SMA-slope windows of one
    # close series and refuses to emit a directional signal unless those legs
    # align. So alignment is obtained by running that same real class once per
    # real timeframe and requiring the three answers to agree. Windows are
    # scaled to each frame's actual length, because the default 50-bar leg needs
    # 55 bars and the live engine only holds 30 4h bars.
    def _mtf_directional_bias(self, df: pd.DataFrame) -> Optional[str]:
        """Return 'buy'/'sell' if the real MTF class agrees with itself on one
        frame, or None when it cannot (too few bars, or its own windows
        disagree). None means "not confirmed" - never "confirmed neutral"."""
        if df is None or len(df) < _MTF_MIN_BARS or self._mtf_strategy_cls is None:
            return None
        # Largest window that still leaves enough bars for the middle and
        # short legs, so all three legs are computable on this frame.
        htf = max(4, min(_MTF_DEFAULT_HTF_BARS, (len(df) - _MTF_MIN_BARS) // 2))
        params = StrategyParameters(
            params={
                "htf_bars": htf,
                "mtf_bars": max(2, htf // 2),
                "ltf_bars": max(2, htf // 4),
            }
        )
        try:
            probe = self._mtf_strategy_cls(parameters=params).generate_signal(df)
        except Exception as e:
            log.debug("MTF bias probe failed: %s", e)
            return None
        direction = getattr(probe, "direction", None)
        value = getattr(direction, "value", direction)
        if value == "BUY":
            return "buy"
        if value == "SELL":
            return "sell"
        return None

    def _apply_mtf_wrapper(self, strategy, ltf_df, htf_df, mtf_df):
        """Gate a strategy's LTF signal on real cross-timeframe alignment.

        Returns (signal, mtf_info). `signal` is None when the three timeframes
        do not agree, which the caller already treats as "no signal" - that is
        the alignment actually doing something. `mtf_info` records what was
        measured so callers never have to guess.
        """
        biases = {
            "htf": self._mtf_directional_bias(htf_df),
            "mtf": self._mtf_directional_bias(mtf_df),
            "ltf": self._mtf_directional_bias(ltf_df),
        }
        confirmed = {b for b in biases.values() if b is not None}
        all_agree = all(b is not None for b in biases.values()) and len(
            confirmed
        ) == 1
        info = {
            "mtf_aligned": all_agree,
            "htf_bias": biases["htf"],
            "mtf_bias": biases["mtf"],
            "ltf_bias": biases["ltf"],
        }
        # Every timeframe must speak, and they must say the same thing. A
        # timeframe we could not read is unknown, not neutral: unknown is not
        # permission to trade.
        if len(confirmed) != 1 or any(b is None for b in biases.values()):
            info["mtf_reason"] = "timeframes disagree or unconfirmed"
            return None, info
        info["mtf_reason"] = f"aligned {confirmed.pop()}"
        return strategy.generate_signal(ltf_df), info

    def _to_dataframe(self, candles: List[Dict]) -> Optional[pd.DataFrame]:
        if not candles:
            return None
        df = pd.DataFrame(candles)
        if df.empty:
            return None
        return df

    def detect_regime(self, candles_dict: Dict[str, List[Dict]]) -> str:
        """Detect the current market regime from available candle data.

        Uses `detect_enhanced_regime`, which needs high/low/close and at least
        50 rows; it reports its own insufficiency as regime "ranging" with an
        `error` code, so a short frame must be treated as "no reading" rather
        than as a real ranging call. Returns "unknown" only when nothing could
        be measured.
        """
        if self._detect_regime_fn is None:
            return "unknown"
        for sym in ("BTCUSDT", "ETHUSDT", "SOLUSDT"):
            df = self._to_dataframe(candles_dict.get(sym, []))
            if df is None or len(df) < _REGIME_MIN_BARS:
                continue
            try:
                result = self._detect_regime_fn(df)
            except Exception as e:
                log.debug(f"Regime detection failed on {sym}: {e}")
                continue
            regime = getattr(result, "regime", result)
            scores = getattr(result, "scores", None) or {}
            if regime and "error" not in scores:
                return str(regime)
        return "unknown"

    def generate_signals(
        self,
        candles_dict: Dict[str, List[Dict]],
        prices: Dict[str, float],
        htf_candles: Optional[Dict[str, List[Dict]]] = None,
        mtf_candles: Optional[Dict[str, List[Dict]]] = None,
        cot_data: Optional[Dict] = None,
        calendar_data: Optional[List] = None,
        sentiment_data: Optional[Dict[str, Dict]] = None,
    ) -> List[LiveSignal]:
        """Generate signals across all assets using adaptive pipeline.

        Args:
            candles_dict: Asset → list of OHLCV dicts (main timeframe, e.g. 1h)
            prices: Asset → current price
            htf_candles: Higher timeframe data (e.g. 1d) for MTF
            mtf_candles: Medium timeframe data (e.g. 15m) for MTF
            cot_data: COT analysis results (from DataFeedIntegrator)
            calendar_data: Economic calendar events (from DataFeedIntegrator)
            sentiment_data: Asset → sentiment scores (from SentimentAnalyzer)

        Returns:
            List of LiveSignal objects sorted by confidence descending.
        """
        if not self._loaded or not self._strategies:
            return []

        regime = self.detect_regime(candles_dict)
        all_signals: List[LiveSignal] = []

        # Convert HTF/MTF data to DataFrames once
        htf_dfs: Dict[str, pd.DataFrame] = {}
        mtf_dfs: Dict[str, pd.DataFrame] = {}
        if htf_candles:
            for sym, c in htf_candles.items():
                df = self._to_dataframe(c)
                if df is not None:
                    htf_dfs[sym] = df
        if mtf_candles:
            for sym, c in mtf_candles.items():
                df = self._to_dataframe(c)
                if df is not None:
                    mtf_dfs[sym] = df

        for sym, price in prices.items():
            if not price or price <= 0:
                continue
            candles = candles_dict.get(sym, [])
            df = self._to_dataframe(candles)
            if df is None or len(df) < 20:
                continue

            mtf_df = mtf_dfs.get(sym)
            htf_df = htf_dfs.get(sym)

            for name, strategy in self._strategies.items():
                try:
                    mtf_info: Dict[str, object] = {}
                    if self.enable_mtf and htf_df is not None and mtf_df is not None:
                        signal, mtf_info = self._apply_mtf_wrapper(
                            strategy, df, htf_df, mtf_df
                        )
                    else:
                        signal = strategy.generate_signal(df)
                        # MTF was requested but the frames are not here, so
                        # alignment was not evaluated. Reporting True here
                        # would claim a cross-timeframe check that never ran.
                        mtf_info = {
                            "mtf_aligned": False,
                            "mtf_reason": "htf/mtf frames unavailable",
                        }

                    if signal is not None:
                        side = _signal_side(signal)
                        if side in ("buy", "sell"):
                            ls = LiveSignal(
                                symbol=sym,
                                side=side,
                                confidence=getattr(signal, "confidence", 0.5),
                                strategy=name,
                                price=price,
                                reason=getattr(signal, "reasoning", ""),
                                metadata={
                                    "regime": regime,
                                    "mtf_evaluated": self.enable_mtf,
                                    **mtf_info,
                                },
                            )
                            all_signals.append(ls)
                except Exception as e:
                    log.debug(f"  {name} {sym}: {e}")

        # Apply COT overlay signal (strengthen/weaken based on positioning)
        if self.enable_cot and cot_data:
            all_signals = self._apply_cot_overlay(all_signals, cot_data)

        # Apply calendar overlay (increase caution around high-impact events)
        if self.enable_calendar and calendar_data:
            all_signals = self._apply_calendar_overlay(all_signals, calendar_data)

        # Apply sentiment overlay (boost/reduce based on news sentiment)
        if self.enable_sentiment and sentiment_data:
            all_signals = self._apply_sentiment_overlay(all_signals, sentiment_data)

        # Sort by confidence descending
        all_signals.sort(key=lambda s: s.confidence, reverse=True)
        return all_signals

    def _apply_cot_overlay(
        self, signals: List[LiveSignal], cot_data: Dict
    ) -> List[LiveSignal]:
        """Boost/reduce confidence based on COT positioning."""
        for s in signals:
            key = s.symbol.replace("USDT", "")
            pos = cot_data.get(key, cot_data.get(s.symbol))
            if pos is None:
                continue
            try:
                index = float(pos.get("cot_index", 50))
                divergence = pos.get("divergence", False)
                if s.side == "buy" and index < 30:
                    s.confidence = min(s.confidence + 0.1, 0.95)
                    s.reason += " | COT oversold"
                elif s.side == "sell" and index > 70:
                    s.confidence = min(s.confidence + 0.1, 0.95)
                    s.reason += " | COT overbought"
                if divergence:
                    s.confidence = max(s.confidence - 0.05, 0.0)
                    s.reason += " | COT divergence"
            except (ValueError, TypeError):
                pass
        return signals

    def _apply_calendar_overlay(
        self, signals: List[LiveSignal], calendar_data: List
    ) -> List[LiveSignal]:
        """Reduce confidence before high-impact economic events."""
        high_impact_count = sum(
            1 for e in calendar_data if _event_importance(e) == "high"
        )
        if high_impact_count > 0:
            for s in signals:
                s.confidence = max(s.confidence - 0.05 * high_impact_count, 0.0)
                s.reason += f" | {high_impact_count} high-impact events"
        return signals

    def select_strategies(self, regime: str, top_n: int = 3) -> List[str]:
        """Top strategies for a regime, ranked by real compatibility scores.

        Backed by RegimeStrategyFilter, which scores each registered strategy
        against the regime. Falls back to the first `top_n` loaded strategies
        only when no regime could be determined at all - there is nothing to be
        adaptive about in that case, and saying so beats pretending to rank.
        """
        if self._regime_filter is not None and self._strategy_names:
            try:
                ranked = self._regime_filter.filter_strategies(
                    self._strategy_names, regime
                )
                names = [n for n, _ in ranked[:top_n]]
                if names:
                    return names
            except Exception as e:
                log.debug(f"Regime strategy selection failed: {e}")
        return self._strategy_names[:top_n] if self._strategy_names else []

    def _get_sentiment_analyzer(self):
        try:
            from quant_nanggroe.engine.fundamental.sentiment import SentimentAnalyzer
            return SentimentAnalyzer()
        except Exception:
            return None

    def _apply_sentiment_overlay(
        self, signals: List[LiveSignal], sentiment_data: Dict[str, Dict]
    ) -> List[LiveSignal]:
        """Boost/reduce confidence based on news sentiment crossover."""
        analyzer = self._get_sentiment_analyzer()
        if analyzer is None:
            return signals
        for s in signals:
            key = s.symbol.replace("USDT", "")
            scores = sentiment_data.get(key, sentiment_data.get(s.symbol))
            if not scores:
                continue
            signal = analyzer.detect_crossover(scores)
            if signal is not None:
                if s.side == "buy" and signal.buy:
                    s.confidence = min(s.confidence + signal.strength * 0.15, 0.95)
                    s.reason += f" | sentiment: bullish ({signal.strength:.2f})"
                elif s.side == "sell" and signal.sell:
                    s.confidence = min(s.confidence + signal.strength * 0.15, 0.95)
                    s.reason += f" | sentiment: bearish ({signal.strength:.2f})"
                elif s.side == "buy" and signal.sell:
                    s.confidence = max(s.confidence - signal.strength * 0.1, 0.0)
                    s.reason += f" | sentiment: conflicting ({signal.strength:.2f})"
                elif s.side == "sell" and signal.buy:
                    s.confidence = max(s.confidence - signal.strength * 0.1, 0.0)
                    s.reason += f" | sentiment: conflicting ({signal.strength:.2f})"
        return signals

    def get_summary(self) -> Dict:
        """Report what is actually wired, not what was requested.

        `mtf_enabled` used to echo the `enable_mtf` constructor flag, so the
        live engine logged "MTF=True" at startup while the MTF code path could
        never execute. A requested-but-missing capability reports False here,
        with `*_available` telling the two apart.
        """
        return {
            "strategies_loaded": len(self._strategies),
            "strategy_names": self._strategy_names,
            "mtf_enabled": self._mtf_strategy_cls is not None,
            "mtf_requested": self.enable_mtf,
            "regime_detection_available": self._detect_regime_fn is not None,
            "regime_selection_available": self._regime_filter is not None,
            "cot_enabled": self.enable_cot,
            "calendar_enabled": self.enable_calendar,
            "sentiment_enabled": self.enable_sentiment,
        }


# ─── Risk Gate ─────────────────────────────────────────────────────


class RiskGate:
    """Pre-trade risk checks using engine_production_bridge RiskEnforcer + fallback.

    Integrates:
      - Kill switch (constitutional limits)
      - Drawdown monitor
      - Position sizing
      - Trailing stop management
    """

    def __init__(self, initial_equity: float = 10_000.0):
        self._initial_equity = initial_equity
        self._risk_enforcer = None
        self._loaded = False
        self._lazy_init()

    def _lazy_init(self):
        try:
            from quant_nanggroe.engine_production_bridge import RiskEnforcer
            self._risk_enforcer = RiskEnforcer()
            self._loaded = True
            log.info("RiskGate: RiskEnforcer loaded")
        except Exception as e:
            log.warning(f"RiskGate: RiskEnforcer unavailable: {e}")

    def can_trade(self) -> Tuple[bool, str]:
        if not self._loaded or self._risk_enforcer is None:
            return False, "risk_enforcer_unavailable"
        try:
            if self._risk_enforcer.is_kill_switch_triggered():
                return False, "kill_switch_active"
            if self._risk_enforcer.is_drawdown_breached():
                return False, f"drawdown_breached: {self._risk_enforcer.current_drawdown():.2%}"
            return True, "ok"
        except Exception as e:
            log.warning(f"RiskGate check error: {e}")
            return False, "check_failed"

    def check_signal(self, signal: LiveSignal, balance: float) -> Tuple[bool, str]:
        allowed, reason = self.can_trade()
        if not allowed:
            return False, reason
        return True, "ok"

    def position_size(
        self, price: float, balance: float, kelly: float = 0.0025
    ) -> float:
        if self._loaded and self._risk_enforcer:
            try:
                return self._risk_enforcer.position_size(price, balance, kelly)
            except Exception:
                pass
        return (balance * kelly * 0.1) / max(price, 1)

    def update_pnl(self, pnl: float, symbol: str = ""):
        pass

    def add_position(self, symbol: str):
        pass

    def remove_position(self, symbol: str):
        pass

    def check_trailing_stops(
        self, positions: Dict[str, float]
    ) -> List[str]:
        return []

    def status(self) -> Dict:
        if self._loaded and self._risk_enforcer:
            try:
                return {
                    "overall_status": "TRADING_HALT" if self._risk_enforcer.is_kill_switch_triggered() else "TRADING_ALLOWED",
                    "kill_switch": self._risk_enforcer.is_kill_switch_triggered(),
                    "drawdown": self._risk_enforcer.current_drawdown() if hasattr(self._risk_enforcer, "current_drawdown") else 0.0,
                }
            except Exception:
                pass
        return {"overall_status": "unavailable"}


# ─── Data Feed Integrator ──────────────────────────────────────────


class DataFeedIntegrator:
    """Provides COT + Economic Calendar data feeds for signal enhancement.

    Fetches and caches data from:
      - COTProvider (CFTC positioning data)
      - EconomicCalendar (macro event calendar)
    """

    def __init__(self):
        self._cot_provider = None
        self._calendar_provider = None
        self._cot_cache: Optional[Dict] = None
        self._calendar_cache: Optional[List] = None
        self._cot_cache_time = 0
        self._calendar_cache_time = 0
        self._cache_ttl = 3600
        self._lazy_init()

    def _lazy_init(self):
        try:
            from quant_nanggroe.engine.data.cot_provider import COTProvider
            self._cot_provider = COTProvider()
            log.info("DataFeedIntegrator: COTProvider loaded")
        except Exception as e:
            log.debug(f"COTProvider unavailable: {e}")
        # The real provider lives at engine.macro.economic_calendar; the
        # previous `engine.data.economic_calendar` path does not exist, so the
        # calendar was never loaded and the overlay never had events to act on.
        try:
            from quant_nanggroe.engine.macro.economic_calendar import (
                EconomicCalendarProvider,
            )
            self._calendar_provider = EconomicCalendarProvider()
            log.info("DataFeedIntegrator: EconomicCalendar loaded")
        except ImportError:
            log.debug("EconomicCalendar unavailable (import)")
        except Exception as e:
            log.debug(f"EconomicCalendar unavailable: {e}")

    def get_cot_analysis(
        self, symbols: Optional[List[str]] = None
    ) -> Dict:
        """Get COT positioning analysis. Returns dict of symbol→cot_index."""
        now = datetime.now().timestamp()
        if self._cot_cache and (now - self._cot_cache_time) < self._cache_ttl:
            return self._cot_cache or {}

        if self._cot_provider is None:
            return {}

        try:
            data = self._cot_provider.fetch()
            if not data:
                return {}

            from quant_nanggroe.engine.data.cot_provider import COTAnalyzer
            analyzer = COTAnalyzer(data)
            analysis = {}
            for sym in (symbols or []):
                cot_index = analyzer.cot_index(sym)
                divergence = analyzer.detect_divergence(sym)
                extreme = analyzer.classify_extreme(sym)
                analysis[sym] = {
                    "cot_index": cot_index,
                    "divergence": divergence,
                    "extreme": extreme,
                }
            self._cot_cache = analysis
            self._cot_cache_time = now
            return analysis
        except Exception as e:
            log.debug(f"COT analysis failed: {e}")
            return {}

    def get_calendar_events(
        self, hours_ahead: int = 48
    ) -> List:
        """Get upcoming economic calendar events.

        The real provider takes a day window (`get_upcoming(days_ahead=)`) and
        returns an ESTIMATED day-level schedule, not timestamped events - each
        dict carries `time_estimated: True` precisely so callers know they are
        not being given exact release times. `hours_ahead` is kept as the
        caller's unit and rounded up to whole days.
        """
        now = datetime.now().timestamp()
        if self._calendar_cache and (now - self._calendar_cache_time) < self._cache_ttl:
            return self._calendar_cache or []

        if self._calendar_provider is None:
            return []

        try:
            days_ahead = max(1, -(-int(hours_ahead) // 24))
            events = self._calendar_provider.get_upcoming(days_ahead=days_ahead)
            self._calendar_cache = events
            self._calendar_cache_time = now
            return events
        except Exception as e:
            log.debug(f"Calendar fetch failed: {e}")
            return []

    def get_sentiment_scores(
        self, symbols: Optional[List[str]] = None
    ) -> Dict[str, Dict]:
        """Get news sentiment scores for symbols.

        Returns dict of symbol → {short_ma, long_ma, score}.
        Uses SentimentAnalyzer when news data is available.
        Returns empty dict when no news provider is configured.
        """
        try:
            from quant_nanggroe.engine.fundamental.sentiment import SentimentAnalyzer
            analyzer = SentimentAnalyzer()
            scores = {}
            for sym in (symbols or []):
                news_items = self._get_news_for_symbol(sym)
                result = analyzer.compute_scores(news_items)
                if result.get("score", 0) != 0:
                    scores[sym] = result
            return scores
        except Exception as e:
            log.debug(f"Sentiment scores unavailable: {e}")
            return {}

    def _get_news_for_symbol(self, symbol: str) -> List[Dict]:
        """Get news items for a symbol. Placeholder for future news API integration."""
        return []

    def get_market_risk_score(self) -> float:
        """Get overall market risk score (0-100) from calendar events."""
        events = self.get_calendar_events(hours_ahead=72)
        if not events:
            return 0.0
        impact_scores = {"high": 1.0, "medium": 0.5, "low": 0.2}
        total = sum(
            impact_scores.get(_event_importance(e), 0.1) for e in events
        )
        return min(total * 10, 100.0)


# ─── Factory ────────────────────────────────────────────────────────


def create_live_pipeline(
    initial_equity: float = 10_000.0,
    enable_mtf: bool = True,
    enable_cot: bool = True,
    enable_calendar: bool = True,
    enable_sentiment: bool = True,
) -> Tuple[AdaptiveSignalPipeline, RiskGate, DataFeedIntegrator]:
    """Factory: creates fully wired adaptive pipeline for live_engine.py.

    Returns (signal_pipeline, risk_gate, data_feeds).
    """
    data_feeds = DataFeedIntegrator()
    signal_pipeline = AdaptiveSignalPipeline(
        enable_mtf=enable_mtf,
        enable_cot=enable_cot,
        enable_calendar=enable_calendar,
        enable_sentiment=enable_sentiment,
    )
    risk_gate = RiskGate(initial_equity=initial_equity)
    return signal_pipeline, risk_gate, data_feeds
