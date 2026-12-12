"""Binance public market data connector — free, no API key.

Uses Binance public REST API (api.binance.com). No authentication required for
market data endpoints (klines, ticker, etc.). IP-based rate limits apply.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any

from .data_base import Candle, DataConnector, FetchResult

BINANCE_KLINES = "https://api.binance.com/api/v3/klines"


class BinancePublicConnector(DataConnector):
    name = "binance_public"
    rate_limit_rps = 10.0

    _INTERVAL_MAP = {
        "1m": "1m",
        "3m": "3m",
        "5m": "5m",
        "15m": "15m",
        "30m": "30m",
        "1h": "1h",
        "2h": "2h",
        "4h": "4h",
        "6h": "6h",
        "8h": "8h",
        "12h": "12h",
        "1d": "1d",
        "3d": "3d",
        "1w": "1w",
        "1M": "1M",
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

        # Binance symbol format: BTCUSDT (no separator). If user passes
        # "BTC/USDT" or "BTC-USD", normalise.
        binance_symbol = self._normalise_symbol(symbol)

        params = {
            "symbol": binance_symbol,
            "interval": self._INTERVAL_MAP[interval],
            "limit": str(min(limit, 1000)),  # Binance max 1000
        }
        query = urllib.parse.urlencode(params)
        full_url = f"{BINANCE_KLINES}?{query}"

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

        if not isinstance(data, list):
            # Binance returns error object as dict
            msg = data.get("msg", "unknown error") if isinstance(data, dict) else "unexpected response"
            return FetchResult(
                symbol=symbol,
                source=self.name,
                candles=[],
                ok=False,
                reason=f"Binance error: {msg}",
                http_status=status,
            )

        candles: list[Candle] = []
        for row in data:
            if len(row) < 6:
                continue
            # Binance kline: [open_time, open, high, low, close, volume, close_time, ...]
            try:
                open_time_ms = int(row[0])
                o = float(row[1])
                h = float(row[2])
                l = float(row[3])
                c = float(row[4])
                v = float(row[5])
            except (ValueError, TypeError, IndexError):
                continue

            ts = datetime.fromtimestamp(open_time_ms / 1000.0, tz=timezone.utc)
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

        return FetchResult(
            symbol=symbol,
            source=self.name,
            candles=candles,
            ok=True,
            reason=f"{len(candles)} candles from Binance public",
            http_status=status,
        )

    # ------------------------------------------------------------------
    # internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _normalise_symbol(symbol: str) -> str:
        """Convert common symbol formats to Binance format (e.g. BTCUSDT)."""
        s = symbol.upper().strip()
        # Already Binance format?
        if s.endswith("USDT") or s.endswith("BTC") or s.endswith("ETH") or s.endswith("BNB"):
            return s
        # BTC/USDT or BTC-USDT
        for sep in ("/", "-", "_"):
            if sep in s:
                parts = s.split(sep)
                if len(parts) == 2:
                    return parts[0] + parts[1]
        # BTCUSD -> BTCUSDT
        if s.endswith("USD") and not s.endswith("USDT"):
            return s + "T"
        return s

    def health(self) -> dict[str, Any]:
        return {"connector": self.name, "ok": True, "reason": "public endpoint, no key"}


import urllib.parse  # noqa: E402
