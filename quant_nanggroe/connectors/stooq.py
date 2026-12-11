"""Stooq market data connector — free, no API key.

Stooq (stooq.com) provides free daily OHLCV for many global tickers via a
simple CSV endpoint. No authentication, no rate-limit key.
"""

from __future__ import annotations

import csv
import io
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any

from .data_base import Candle, DataConnector, FetchResult

STOOQ_QUOTE = "https://stooq.com/q/d/l/?s={symbol}&i=d"


class StooqConnector(DataConnector):
    name = "stooq"
    rate_limit_rps = 1.0

    def fetch_candles(
        self,
        symbol: str,
        interval: str = "1d",
        limit: int = 300,
    ) -> FetchResult:
        if interval not in ("1d",):
            return FetchResult(
                symbol=symbol,
                source=self.name,
                candles=[],
                ok=False,
                reason=f"Stooq connector only supports 1d interval, got {interval}",
            )

        # Stooq symbol format: e.g. "btc.usd", "aapl.us", "eur.usd"
        stooq_symbol = self._normalise_symbol(symbol)
        url = STOOQ_QUOTE.format(symbol=stooq_symbol)

        req = urllib.request.Request(
            url,
            headers={"User-Agent": "QNA-FreeDataConnector/1.0"},
        )

        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read()
                status = resp.status
        except urllib.error.HTTPError as exc:
            return FetchResult(
                symbol=symbol,
                source=self.name,
                candles=[],
                ok=False,
                reason=f"HTTP {exc.code}: {exc.reason}",
                http_status=exc.code,
            )
        except Exception as exc:  # noqa: BLE001
            return FetchResult(
                symbol=symbol,
                source=self.name,
                candles=[],
                ok=False,
                reason=f"{type(exc).__name__}: {exc}",
            )

        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            return FetchResult(
                symbol=symbol,
                source=self.name,
                candles=[],
                ok=False,
                reason=f"decode error: {exc}",
                http_status=status,
            )

        candles: list[Candle] = []
        reader = csv.DictReader(io.StringIO(text))
        for row in reader:
            try:
                date_str = row.get("Date", "").strip()
                if not date_str:
                    continue
                ts = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
                o = float(row["Open"])
                h = float(row["High"])
                l = float(row["Low"])
                c = float(row["Close"])
                v = float(row.get("Volume", 0) or 0)
            except (ValueError, KeyError, TypeError):
                continue

            candles.append(
                Candle(
                    symbol=symbol,
                    ts=ts,
                    open=o,
                    high=h,
                    low=l,
                    close=c,
                    volume=v,
                    source=self.name,
                )
            )

        if not candles:
            return FetchResult(
                symbol=symbol,
                source=self.name,
                candles=[],
                ok=False,
                reason="no parseable rows from Stooq",
                http_status=status,
            )

        # Stooq returns newest first; trim to limit (most recent)
        if len(candles) > limit:
            candles = candles[:limit]

        return FetchResult(
            symbol=symbol,
            source=self.name,
            candles=candles,
            ok=True,
            reason=f"{len(candles)} candles from Stooq",
            http_status=status,
        )

    # ------------------------------------------------------------------
    # internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _normalise_symbol(symbol: str) -> str:
        """Convert to Stooq lowercase format: symbol.exchange.

        Examples: BTC -> btc.usd, AAPL -> aapl.us, EUR/USD -> eur.usd
        Falls back to symbol.lower() if no known mapping.
        """
        s = symbol.lower().strip()
        # Already has exchange suffix?
        if "." in s:
            return s
        # Common crypto: BTC -> btc.usd
        crypto = {"btc", "eth", "bnb", "sol", "xrp", "ada", "doge"}
        if s in crypto:
            return f"{s}.usd"
        return f"{s}.us"  # default to US equity

    def health(self) -> dict[str, Any]:
        return {"connector": self.name, "ok": True, "reason": "public endpoint, no key"}
