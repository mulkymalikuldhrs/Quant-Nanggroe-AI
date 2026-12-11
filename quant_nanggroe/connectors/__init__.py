"""
Agentic AI System - Connectors Module
External service integrations and API gateways

Made with love by Mulky Malikul Dhaher in Indonesia
"""

from .binance_public import BinancePublicConnector
from .broker_base import BrokerConnector, BrokerType
from .coingecko import CoinGeckoConnector

# MT5xBroker imported lazily below (may fail at runtime)
from .data_base import Candle, DataConnector, FetchResult
from .mt5_broker import MT5Broker
from .stooq import StooqConnector
from .yahoo_finance import YahooFinanceConnector

__all__ = [
    "BrokerConnector",
    "BrokerType",
    "MT5Broker",
    "MT5xBroker",
    # Free data connectors (no API key required)
    "DataConnector",
    "Candle",
    "FetchResult",
    "YahooFinanceConnector",
    "CoinGeckoConnector",
    "BinancePublicConnector",
    "StooqConnector",
]

# Lazy import MT5xBroker to avoid hard dependency on mt5x binary
try:  # pragma: no cover - depends on rust binary presence
    from .mt5x_broker import MT5xBroker  # noqa: F811
except Exception:  # noqa: BLE001
    MT5xBroker = None  # type: ignore[assignment]
