"""Data Pipeline — Multi-source: MT5 + News + COT + Sentiment."""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

logger = logging.getLogger("QNA.DataPipeline")

_DATA_DIR = Path(__file__).resolve().parents[3] / "data"
_PIPELINE_DB = _DATA_DIR / "data_pipeline.db"

# Sentiment cache TTL — COT is weekly, news hourly; 24h is a sane middle.
SENTIMENT_CACHE_HOURS = 24.0
# News refresh throttle (module-level, shared across symbols).
NEWS_REFRESH_SECONDS = 3600.0
_last_news_fetch: float = 0.0

# Singleton lock
_singleton_lock = threading.Lock()
_singleton_instance: DataPipeline | None = None


@dataclass
class NewsItem:
    title: str
    source: str
    sentiment: float  # -1.0 to 1.0
    relevance: float  # 0.0 to 1.0
    timestamp: str
    url: str = ""
    symbols: list[str] = field(default_factory=list)


@dataclass
class COTReport:
    asset: str
    date: str
    long_institutional: int
    short_institutional: int
    long_speculative: int
    short_speculative: int
    net_long: int
    net_change: int
    classification: str  # "extreme_long", "extreme_short", "neutral"


@dataclass
class MarketSentiment:
    symbol: str
    timestamp: str
    news_sentiment: float = 0.0
    cot_bias: float = 0.0  # -1 to 1
    dxy_correlation: float = 0.0
    vix_level: float = 0.0
    overall_score: float = 0.0  # -1 to 1
    confidence: float = 0.0


class DataPipeline:
    """Multi-source data aggregation for committee agents. Thread-safe singleton."""

    def __new__(cls, db_path: Path | None = None):
        global _singleton_instance
        if _singleton_instance is None:
            with _singleton_lock:
                if _singleton_instance is None:
                    inst = super().__new__(cls)
                    inst._db = db_path or _PIPELINE_DB
                    inst._init_db()
                    _singleton_instance = inst
        return _singleton_instance

    @contextmanager
    def _conn(self):
        con = sqlite3.connect(str(self._db), timeout=5)
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def _init_db(self) -> None:
        with self._conn() as con:
            con.execute("""
                CREATE TABLE IF NOT EXISTS news (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT, source TEXT, sentiment REAL, relevance REAL,
                    timestamp TEXT, url TEXT, symbols TEXT
                )
            """)
            con.execute("""
                CREATE TABLE IF NOT EXISTS cot_reports (
                    asset TEXT, date TEXT, long_institutional INTEGER,
                    short_institutional INTEGER, long_speculative INTEGER,
                    short_speculative INTEGER, net_long INTEGER, net_change INTEGER,
                    classification TEXT, PRIMARY KEY (asset, date)
                )
            """)
            con.execute("""
                CREATE TABLE IF NOT EXISTS sentiment_cache (
                    symbol TEXT PRIMARY KEY, news_sentiment REAL, cot_bias REAL,
                    dxy_correlation REAL, vix_level REAL, overall_score REAL,
                    confidence REAL, timestamp TEXT
                )
            """)

    def fetch_news(self, symbols: list[str] | None = None,
                   max_items: int = 50) -> list[NewsItem] | None:
        """Fetch news from free sources (Finnhub, fallback to cached).

        Returns None when no API key is configured (fail-closed: news is
        unavailable, not neutral-empty). Returns cached items on network
        failure.
        """
        token = os.getenv("QNAI_FINNHUB_API_KEY", "").strip()
        if not token:
            logger.warning("News fetch skipped: QNAI_FINNHUB_API_KEY not set")
            return None
        items = []
        try:
            import urllib.request
            url = f"https://finnhub.io/api/v1/news?category=general&token={token}"
            req = urllib.request.Request(url, headers={"User-Agent": "QNA/8.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode())
                for item in data[:max_items]:
                    title = item.get("headline", "")
                    source = item.get("source", "")
                    summary = item.get("summary", "")
                    pos_words = ["surge", "rally", "gain", "bull", "rise", "up", "high", "growth"]
                    neg_words = ["crash", "drop", "fall", "bear", "down", "low", "loss", "recession"]
                    text = (title + " " + summary).lower()
                    pos = sum(1 for w in pos_words if w in text)
                    neg = sum(1 for w in neg_words if w in text)
                    total = pos + neg
                    sentiment = (pos - neg) / total if total > 0 else 0.0

                    items.append(NewsItem(
                        title=title, source=source, sentiment=sentiment,
                        relevance=0.5,
                        timestamp=item.get("datetime", datetime.now(timezone.utc).isoformat()),
                        url=item.get("url", ""),
                        symbols=self._extract_symbols(title + " " + summary)))

                with self._conn() as con:
                    for item in items:
                        con.execute(
                            "INSERT INTO news (title, source, sentiment, relevance, timestamp, url, symbols) VALUES (?,?,?,?,?,?,?)",
                            (item.title, item.source, item.sentiment, item.relevance,
                             item.timestamp, item.url, json.dumps(item.symbols)))
                logger.info("Fetched %d news items from Finnhub", len(items))
        except Exception as exc:
            logger.warning("News fetch failed: %s — using cache", exc)
            items = self._get_cached_news(max_items)

        return items

    def fetch_cot(self, asset: str = "EUR") -> COTReport | None:
        """Fetch COT data via COTAnalyzer (engine/cot) with redirect through cot_provider."""
        try:
            # ponytail: delegate to real COTAnalyzer(years_history=3); fallback to cot_provider redirect; HTML scrape removed (comma-split fails on HTML)
            from quant_nanggroe.engine.cot import COTAnalyzer as _RealAnalyzer

            _ASSET_TO_CME: dict[str, str] = {
                "EUR": "6E1!", "GBP": "6B1!", "JPY": "6J1!", "AUD": "6A1!",
                "CAD": "6C1!", "CHF": "6S1!", "NZD": "6N1!", "USD": "DX1!",
                "XAU": "GC1!", "GOLD": "GC1!", "SILVER": "SI1!",
                "OIL": "CL1!", "CL": "CL1!",
            }
            cme_symbol = _ASSET_TO_CME.get(asset.upper(), asset.upper())
            analyzer = _RealAnalyzer(years_history=3)
            try:
                analyzer.fetch_history()
            except Exception:
                pass
            if analyzer.is_loaded:
                res = analyzer.evaluate(cme_symbol)
                if res.get("signal") != "NOT_FOUND" and res.get("signal") != "N/A":
                    net = res.get("net_noncomm")
                    net_comm = res.get("net_comm")
                    # Derive COTReport from analyzer net positions
                    net_long = int(net) if isinstance(net, (int, float)) and net is not None else 0
                    sig = res.get("signal", "BALANCED")
                    if sig in ("EXTREME_LONG_OVERBOUGHT", "RETAIL_EXTREME_LONG"):
                        classification = "extreme_long"
                    elif sig in ("EXTREME_SHORT_OVERSOLD", "RETAIL_EXTREME_SHORT"):
                        classification = "extreme_short"
                    elif sig == "COMMERCIAL_ACCUMULATION":
                        classification = "extreme_long"
                    elif sig == "COMMERCIAL_DISTRIBUTION":
                        classification = "extreme_short"
                    else:
                        classification = "neutral"
                    report = COTReport(
                        asset=asset,
                        date=str(res.get("latest_date") or datetime.now(timezone.utc).strftime("%Y-%m-%d")),
                        long_institutional=max(0, net_long),
                        short_institutional=max(0, -net_long),
                        long_speculative=max(0, int(net_comm) if isinstance(net_comm, (int, float)) and net_comm is not None else 0),
                        short_speculative=max(0, -int(net_comm) if isinstance(net_comm, (int, float)) and net_comm is not None else 0),
                        net_long=net_long,
                        net_change=0,
                        classification=classification,
                    )
                    self._cache_cot(report)
                    return report
            # redirect fallback via cot_provider (legacy shim -> same real analyzer)
            try:
                from quant_nanggroe.engine.data.cot_provider import COTProvider
                provider = COTProvider()
                data = provider.get_positioning(cme_symbol)
                if data and data.get("signal") not in (None, "NOT_FOUND", "N/A"):
                    net = data.get("net_noncomm") or 0
                    net_long = int(net) if isinstance(net, (int, float)) else 0
                    sig = data.get("signal", "BALANCED")
                    classification = "extreme_long" if "LONG" in sig or "ACCUMULATION" in sig else "extreme_short" if "SHORT" in sig or "DISTRIBUTION" in sig else "neutral"
                    report = COTReport(
                        asset=asset,
                        date=str(data.get("latest_date") or datetime.now(timezone.utc).strftime("%Y-%m-%d")),
                        long_institutional=max(0, net_long),
                        short_institutional=max(0, -net_long),
                        long_speculative=0, short_speculative=0,
                        net_long=net_long, net_change=0, classification=classification,
                    )
                    self._cache_cot(report)
                    return report
            except Exception:
                pass
        except Exception as exc:
            logger.debug("COT fetch failed for %s: %s", asset, exc)

        return self._get_cached_cot(asset)

    def get_sentiment(self, symbol: str) -> MarketSentiment:
        """Get aggregated sentiment for a symbol from all sources."""
        try:
            with self._conn() as con:
                con.row_factory = sqlite3.Row
                row = con.execute(
                    "SELECT * FROM sentiment_cache WHERE symbol=?", (symbol,)).fetchone()
                if row:
                    try:
                        ts = datetime.fromisoformat(str(row["timestamp"]).replace("Z", "+00:00"))
                        age_h = (datetime.now(timezone.utc) - ts).total_seconds() / 3600.0
                    except Exception:
                        age_h = 0.0
                    if age_h < SENTIMENT_CACHE_HOURS:
                        return MarketSentiment(
                            symbol=symbol,
                            news_sentiment=row["news_sentiment"],
                            cot_bias=row["cot_bias"],
                            dxy_correlation=row["dxy_correlation"],
                            overall_score=row["overall_score"],
                            confidence=row["confidence"],
                            timestamp=row["timestamp"])
        except Exception:
            pass

        sentiment = MarketSentiment(
            symbol=symbol,
            timestamp=datetime.now(timezone.utc).isoformat())

        # ponytail: fetch real VIX via yfinance — was always 0.0
        try:
            import yfinance as _yf
            _vix = _yf.Ticker("^VIX").history(period="1d")
            if len(_vix) > 0:
                sentiment.vix_level = float(_vix.iloc[-1]["Close"])
        except Exception:
            pass

        # ponytail: fetch real DXY via yfinance — dxy_correlation was 0.0 forever
        _dxy_trend = 0.0
        try:
            import yfinance as _yf
            _dxy = _yf.Ticker("DX-Y.NYB").history(period="5d", interval="1h")
            if len(_dxy) > 20:
                _price = _dxy["Close"].iloc[-1]
                _ma20 = _dxy["Close"].rolling(20).mean().iloc[-1]
                _dxy_trend = 1.0 if _price > _ma20 else -1.0  # +1 = dollar strong, -1 = weak
        except Exception:
            pass

        # Refresh news at most once per NEWS_REFRESH_SECONDS so the news
        # table is actually populated (previously never fetched on live path).
        global _last_news_fetch
        if time.monotonic() - _last_news_fetch > NEWS_REFRESH_SECONDS:
            self.fetch_news()
            _last_news_fetch = time.monotonic()

        has_news = False
        try:
            with self._conn() as con:
                rows = con.execute(
                    """SELECT sentiment FROM news
                       WHERE symbols LIKE ? ORDER BY timestamp DESC LIMIT 10""",
                    (f'%"{symbol}"%',)).fetchall()
                if rows:
                    sentiment.news_sentiment = float(np.mean([r[0] for r in rows]))
                    has_news = True
        except Exception:
            pass

        base = symbol.replace("USD", "").replace("XAU", "")[:3]
        has_cot = False
        if base:
            cot = self.fetch_cot(base)
            if cot:
                has_cot = True
                if cot.classification == "extreme_long":
                    sentiment.cot_bias = 0.5
                elif cot.classification == "extreme_short":
                    sentiment.cot_bias = -0.5
                else:
                    sentiment.cot_bias = cot.net_long / 100000

        # ponytail: scoring uses news + COT + DXY trend. VIX used as
        # risk-off dampener (not score component — regime detector handles it).
        sentiment.overall_score = (
            0.40 * sentiment.news_sentiment +
            0.35 * sentiment.cot_bias +
            0.25 * _dxy_trend * -0.3  # strong dollar → slight bear bias for FX
        )
        # VIX risk-off dampener: high VIX → dampen score toward 0 (risk-off)
        if sentiment.vix_level > 30:
            sentiment.overall_score *= 0.5
        elif sentiment.vix_level > 25:
            sentiment.overall_score *= 0.75
        sentiment.dxy_correlation = _dxy_trend
        # No inputs = unavailable, not neutral: confidence 0 so committee gate drops it.
        sentiment.confidence = 0.0 if not (has_news or has_cot) else min(1.0, abs(sentiment.overall_score) + 0.2)

        self._cache_sentiment(sentiment)
        return sentiment

    def _extract_symbols(self, text: str) -> list[str]:
        import re
        t = text.upper()
        pairs = re.findall(r'\b(EUR|GBP|USD|JPY|AUD|CAD|CHF|NZD|XAU)\s*/\s*(EUR|GBP|USD|JPY|AUD|CAD|CHF|NZD)\b',
                          t)
        concat = re.findall(
            r'\b((?:EUR|GBP|USD|JPY|AUD|CAD|CHF|NZD|XAU)(?:EUR|GBP|USD|JPY|AUD|CAD|CHF|NZD))\b', t)
        out = [f"{a}{b}" for a, b in pairs]
        out += [c for c in concat if c not in out]
        return out

    def _get_cached_news(self, limit: int) -> list[NewsItem]:
        try:
            with self._conn() as con:
                rows = con.execute(
                    "SELECT title, source, sentiment, relevance, timestamp, url, symbols FROM news ORDER BY timestamp DESC LIMIT ?",
                    (limit,)).fetchall()
                return [NewsItem(title=r[0], source=r[1], sentiment=r[2], relevance=r[3],
                                 timestamp=r[4], url=r[5], symbols=json.loads(r[6]) if r[6] else [])
                        for r in rows]
        except Exception:
            return []

    def _cache_cot(self, report: COTReport) -> None:
        try:
            with self._conn() as con:
                con.execute(
                    "INSERT OR REPLACE INTO cot_reports VALUES (?,?,?,?,?,?,?,?,?)",
                    (report.asset, report.date, report.long_institutional,
                     report.short_institutional, report.long_speculative,
                     report.short_speculative, report.net_long, report.net_change,
                     report.classification))
        except Exception:
            pass

    def _get_cached_cot(self, asset: str) -> COTReport | None:
        try:
            with self._conn() as con:
                row = con.execute(
                    "SELECT * FROM cot_reports WHERE asset=? ORDER BY date DESC LIMIT 1",
                    (asset,)).fetchone()
                if row:
                    return COTReport(
                        asset=row[0], date=row[1], long_institutional=row[2],
                        short_institutional=row[3], long_speculative=row[4],
                        short_speculative=row[5], net_long=row[6], net_change=row[7],
                        classification=row[8])
        except Exception:
            pass
        return None

    def _cache_sentiment(self, sentiment: MarketSentiment) -> None:
        try:
            with self._conn() as con:
                con.execute(
                    "INSERT OR REPLACE INTO sentiment_cache VALUES (?,?,?,?,?,?,?,?)",
                    (sentiment.symbol, sentiment.news_sentiment, sentiment.cot_bias,
                     sentiment.dxy_correlation, sentiment.vix_level,
                     sentiment.overall_score, sentiment.confidence, sentiment.timestamp))
        except Exception:
            pass
