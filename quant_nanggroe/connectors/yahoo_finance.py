"""Yahoo Finance market data connector — free, no API key.

Uses the public Yahoo Finance chart endpoint (query1.finance.yahoo.com).
No authentication, no rate-limit key. Respects Yahoo's public terms.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any

from .data_base import Candle, DataConnector, FetchResult

YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"


class YahooFinanceConnector(DataConnector):
    name = "yahoo_finance"
    rate_limit_rps = 2.0

    # Yahoo interval strings
    _INTERVAL_MAP = {
        "1m": "1m",
        "5m": "5m",
        "15m": "15m",
        "30m": "30m",
        "1h": "1h",
        "1d": "1d",
        "1wk": "1wk",
        "1mo": "1mo",
    }

    def fetch_candles(
        self,
        symbol: str,
        interval: str = "1d",
        limit: int = 300,
    ) -> FetchResult:
        if interval not in self._INTERVAL_MAP:
            return FetchResult(
                symbol=symbol,
                source=self.name,
                candles=[],
                ok=False,
                reason=f"unsupported interval: {interval}",
            )

        # Yahoo needs range param; compute from interval + limit
        range_param = self._yahoo_range(interval, limit)

        url = YAHOO_CHART.format(symbol=symbol.upper())
        params = {
            "interval": self._INTERVAL_MAP[interval],
            "range": range_param,
        }
        query = urllib.parse.urlencode(params)
        full_url = f"{url}?{query}"

        req = urllib.request.Request(
            full_url,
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
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            return FetchResult(
                symbol=symbol,
                source=self.name,
                candles=[],
                ok=False,
                reason=f"JSON decode error: {exc}",
                http_status=status,
            )

        result = self._parse(data, symbol)
        result.http_status = status
        return result

    # ------------------------------------------------------------------
    # internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _yahoo_range(interval: str, limit: int) -> str:
        """Map (interval, limit) to a Yahoo range string."""
        # Yahoo supported ranges: 1d, 5d, 1mo, 3mo, 6mo, 1y, 2y, 5y, 10y, ytd, max
        if interval in ("1m",):
            # 1m candles max 7 days
            return "7d"
        if interval in ("5m", "15m", "30m", "90m"):
            return "60d"
        if interval == "1h":
            return "730d"
        if interval == "1d":
            return "2y"
        if interval in ("1wk", "1mo"):
            return "5y"
        return "2y"

    def _parse(self, data: dict[str, Any], symbol: str) -> FetchResult:
        chart = data.get("chart", {})
        result_list = chart.get("result", [])
        if not result_list:
            return FetchResult(
                symbol=symbol,
                source=self.name,
                candles=[],
                ok=False,
                reason="empty result from Yahoo",
            )

        res = result_list[0]
        if res is None:
            return FetchResult(
                symbol=symbol,
                source=self.name,
                candles=[],
                ok=False,
                reason="null result from Yahoo",
            )

        meta = res.get("meta", {})
        timestamp_list = res.get("timestamp", [])
        indicators = res.get("indicators", {})
        quote = indicators.get("quote", [{}])[0]

        if not timestamp_list:
            return FetchResult(
                symbol=symbol,
                source=self.name,
                candles=[],
                ok=False,
                reason="no timestamps from Yahoo",
            )

        opens = quote.get("open", [])
        highs = quote.get("high", [])
        lows = quote.get("low", [])
        closes = quote.get("close", [])
        volumes = quote.get("volume", [])

        n = min(
            len(timestamp_list),
            len(opens),
            len(highs),
            len(lows),
            len(closes),
            len(volumes),
        )
        if n == 0:
            return FetchResult(
                symbol=symbol,
                source=self.name,
                candles=[],
                ok=False,
                reason="empty candle arrays from Yahoo",
            )

        candles: list[Candle] = []
        for i in range(n):
            ts_val = timestamp_list[i]
            if ts_val is None:
                continue
            ts = datetime.fromtimestamp(ts_val, tz=timezone.utc)
            o = opens[i]
            h = highs[i]
            l = lows[i]
            c = closes[i]
            v = volumes[i]
            if any(v is None for v in (o, h, l, c, v)):
                continue
            candles.append(
                Candle(
                    symbol=symbol,
                    ts=ts,
                    open=float(o),
                    high=float(h),
                    low=float(l),
                    close=float(c),
                    volume=float(v),
                    source=self.name,
                )
            )

        return FetchResult(
            symbol=symbol,
            source=self.name,
            candles=candles,
            ok=True,
            reason=f"{len(candles)} candles from Yahoo Finance",
        )

    def health(self) -> dict[str, Any]:
        return {"connector": self.name, "ok": True, "reason": "public endpoint, no key"}


# urllib.parse import used above
import urllib.parse  # noqa: E402
