"""CoinGecko public market data connector — free, no API key.

Uses the public CoinGecko API (api.coingecko.com). No authentication required.
Rate-limited: 10-50 calls/minute on the free public tier.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any

from .data_base import Candle, DataConnector, FetchResult

COINGECKO_MARKET_CHART = "https://api.coingecko.com/api/v3/coins/{coin_id}/market_chart"
COINGECKO_OHLC = "https://api.coingecko.com/api/v3/coins/{coin_id}/ohlc"


class CoinGeckoConnector(DataConnector):
    name = "coingecko"
    rate_limit_rps = 1.0

    # CoinGecko vs_currency is always usd for these endpoints
    _VS_CURRENCY = "usd"

    # CoinGecko interval strings for OHLC: 1 (1 minute data, 1 day only),
    # but market_chart supports vs_currency + days only.
    # We use market_chart for daily candles.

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
                reason=f"CoinGecko connector only supports 1d interval, got {interval}",
            )

        coin_id = self._symbol_to_coin_id(symbol)
        days = min(limit, 365)  # CoinGecko public limit

        url = COINGECKO_MARKET_CHART.format(coin_id=coin_id)
        params = {
            "vs_currency": self._VS_CURRENCY,
            "days": str(days),
            "interval": "daily",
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

        prices = data.get("prices", [])
        market_caps = data.get("market_caps", [])
        total_volumes = data.get("total_volumes", [])

        if not prices:
            return FetchResult(
                symbol=symbol,
                source=self.name,
                candles=[],
                ok=False,
                reason="empty prices from CoinGecko",
            )

        candles: list[Candle] = []
        # prices: [[timestamp_ms, price], ...]
        # market_caps: [[timestamp_ms, cap], ...]
        # total_volumes: [[timestamp_ms, volume], ...]
        # CoinGecko market_chart only gives close price + volume.
        # We synthesize OHLC from close (open=prev close, high=low=close) —
        # explicitly marked as synthesized so consumers can decide.
        prev_close = None
        for i, (ts_ms, close) in enumerate(prices):
            if close is None:
                continue
            ts = datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc)
            close_f = float(close)
            if prev_close is None:
                open_f = close_f
            else:
                open_f = prev_close
            high_f = max(open_f, close_f)
            low_f = min(open_f, close_f)
            vol = 0.0
            if i < len(total_volumes) and total_volumes[i] is not None:
                vol_entry = total_volumes[i]
                if isinstance(vol_entry, (list, tuple)) and len(vol_entry) >= 2:
                    vol = float(vol_entry[1])
                else:
                    vol = float(vol_entry)
            candles.append(
                Candle(
                    symbol=symbol,
                    ts=ts,
                    open=open_f,
                    high=high_f,
                    low=low_f,
                    close=close_f,
                    volume=vol,
                    source=self.name,
                )
            )
            prev_close = close_f

        # Trim to requested limit (most recent)
        if len(candles) > limit:
            candles = candles[-limit:]

        return FetchResult(
            symbol=symbol,
            source=self.name,
            candles=candles,
            ok=True,
            reason=f"{len(candles)} candles from CoinGecko (close-synthesized OHLC)",
            http_status=status,
        )

    # ------------------------------------------------------------------
    # internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _symbol_to_coin_id(symbol: str) -> str:
        """Map common symbols to CoinGecko coin ids.

        Falls back to the symbol lowercased if unknown — CoinGecko will 404
        and we report the reason honestly.
        """
        mapping = {
            "BTC": "bitcoin",
            "ETH": "ethereum",
            "BNB": "binancecoin",
            "SOL": "solana",
            "XRP": "ripple",
            "ADA": "cardano",
            "DOGE": "dogecoin",
            "DOT": "polkadot",
            "MATIC": "polygon",
            "AVAX": "avalanche-2",
            "LINK": "chainlink",
            "TRX": "tron",
            "ICP": "internet-computer",
            "ETC": "ethereum-classic",
            "XLM": "stellar",
        }
        return mapping.get(symbol.upper(), symbol.lower())

    def health(self) -> dict[str, Any]:
        return {"connector": self.name, "ok": True, "reason": "public endpoint, no key"}


import urllib.parse  # noqa: E402
