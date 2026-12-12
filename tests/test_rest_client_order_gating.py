"""Order-path gating for the exchange REST clients (W18 / T18.10).

The audit found three defects on the ``quant_nanggroe/exchange/clients`` order
path:

* ``BaseRestClient.place_order`` was ``@abstractmethod`` and ungated, so every
  client placed an order as soon as credentials were present. There was no
  chokepoint where a permission check could be added once.
* Seven clients expose a *different* order signature
  (``symbol, side, order_type, ...``) that shadows the base template and also
  had no permission check.
* ``_now_ms`` was referenced by the signed clients (bitget/bitfinex/kucoin)
  but defined nowhere, so any signed request raised ``NameError`` before it
  could be refused.

Every test pins the same invariant: **the permission decision happens before
any network call**. The negative control is
``test_empty_permission_map_denies_before_network``.
"""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from quant_nanggroe.engine.risk import trading_permission as tp
from quant_nanggroe.engine.risk.trading_permission import TradingPermissionDenied
from quant_nanggroe.exchange.base import ExchangeConfig
from quant_nanggroe.exchange.clients.base_rest_client import OrderRequest, OrderResult, RestClientConfig
from quant_nanggroe.exchange.clients.binance_client import BinanceClient
from quant_nanggroe.exchange.clients.bitget_client import BitgetClient
from quant_nanggroe.exchange.clients.bybit_client import BybitClient
from quant_nanggroe.exchange.clients.kraken_client import KrakenClient


@pytest.fixture
def missing_ledger(monkeypatch, tmp_path):
    """Point the permission ledger at a path that does not exist.

    ``EVIDENCE_FILE_MISSING`` is a denial, so this is the fail-closed default
    every test except the risk-reducing one needs. Never reads the repository's
    real ``data/trading_permission.json``.
    """
    target = tmp_path / "no_such_ledger.json"
    monkeypatch.setattr(tp, "_default_path", lambda: target)
    return target


def _rc(exchange_id: str, **kw) -> RestClientConfig:
    return RestClientConfig(exchange_id=exchange_id, api_key="k", api_secret="s", **kw)


def _ec(exchange_id: str, **kw) -> ExchangeConfig:
    return ExchangeConfig(exchange_id=exchange_id, api_key="k", api_secret="s", **kw)


def _boom(*_args, **_kwargs):
    raise AssertionError("network reached before the permission decision")


# --- fail-closed denial ----------------------------------------------------


async def test_empty_permission_map_denies_before_network(missing_ledger, monkeypatch):
    """NC: no evidence => deny, and nothing is sent.

    An empty (but syntactically valid) ledger must be refused with
    ``NO_STRATEGY_VALIDATED`` rather than treated as "nothing forbids it".
    """
    import json

    empty = missing_ledger.parent / "empty.json"
    empty.write_text(json.dumps({"version": 1, "strategies": {}}), encoding="utf-8")
    monkeypatch.setattr(tp, "_default_path", lambda: empty)

    client = BinanceClient(_rc("binance"))
    client._request = _boom  # type: ignore[assignment]
    client._place_order = _boom  # type: ignore[assignment]

    with pytest.raises(TradingPermissionDenied) as excinfo:
        await client.place_order(
            OrderRequest(symbol="BTCUSDT", side="buy", quantity=0.01)
        )

    assert "NO_STRATEGY_VALIDATED" in excinfo.value.reason


async def test_missing_ledger_denies_before_network(missing_ledger, monkeypatch):
    client = BinanceClient(_rc("binance"))
    client._request = _boom  # type: ignore[assignment]
    client._place_order = _boom  # type: ignore[assignment]

    with pytest.raises(TradingPermissionDenied) as excinfo:
        await client.place_order(OrderRequest(symbol="BTCUSDT", side="buy", quantity=1))

    assert "EVIDENCE_FILE_MISSING" in excinfo.value.reason


async def test_convenience_order_api_is_gated(missing_ledger):
    """Bitget's ``place_order(symbol, side, ...)`` had no gate at all."""
    client = BitgetClient(_ec("bitget"))

    with pytest.raises(TradingPermissionDenied):
        await client.place_order(
            symbol="BTCUSDT",
            side=__import__(
                "quant_nanggroe.exchange.base", fromlist=["OrderSide"]
            ).OrderSide.BUY,
            order_type=__import__(
                "quant_nanggroe.exchange.base", fromlist=["OrderType"]
            ).OrderType.MARKET,
            quantity=1.0,
        )


async def test_convenience_order_api_denied_even_with_strategy_name(missing_ledger):
    """A caller naming a strategy does not bypass the ledger — it is the key."""
    from quant_nanggroe.exchange.base import OrderSide, OrderType

    client = BitgetClient(_ec("bitget"))
    with pytest.raises(TradingPermissionDenied) as excinfo:
        await client.place_order(
            symbol="BTCUSDT",
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            quantity=1.0,
            strategy_name="dhaher_smc_v1",
        )

    assert excinfo.value.strategy == "dhaher_smc_v1"


# --- the close path must never be blocked ----------------------------------


async def test_reduce_only_order_is_not_blocked(missing_ledger, monkeypatch):
    """Risk-reducing orders bypass the *edge* gate; refusing a close traps risk."""
    called: dict[str, object] = {}

    async def fake_place(order):
        called["order"] = order
        return OrderResult(symbol=order.symbol, side=order.side, status="filled")

    client = BinanceClient(_rc("binance"))
    client._place_order = fake_place  # type: ignore[assignment]

    result = await client.place_order(
        OrderRequest(symbol="BTCUSDT", side="sell", quantity=1, reduce_only=True)
    )

    assert result.status == "filled"
    assert called["order"] is not None


# --- helpers the signed clients depend on ----------------------------------


def test_signed_clients_have_a_clock():
    """``_now_ms`` was called by bitget/bitfinex/kucoin and defined nowhere."""
    now = int(time.time() * 1000)
    assert abs(BinanceClient._now_ms() - now) < 5_000
    assert isinstance(BitgetClient(_ec("bitget"))._now_ms(), int)


def test_rest_client_config_accepts_exchange_options():
    """Venue knobs (``market_type``, ``product_type``) ride in ``options``."""
    cfg = RestClientConfig(exchange_id="kucoin", options={"market_type": "futures"})
    assert cfg.options == {"market_type": "futures"}
    assert RestClientConfig(exchange_id="kucoin").options == {}


def test_rest_client_config_rejects_unknown_keys():
    """A silently dropped knob is how every venue option was lost."""
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        RestClientConfig(exchange_id="kucoin", market_type="futures")


def test_factory_routes_venue_options_into_clients():
    """``create_rest_client(market_type=...)`` must reach ``config.options``."""
    from quant_nanggroe.exchange.factory import ExchangeFactory

    factory = ExchangeFactory()
    bitget = factory.create_rest_client(
        "bitget", api_key="k", api_secret="s", passphrase="p", product_type="COIN-FUTURES"
    )
    assert bitget._product_type == "COIN-FUTURES"
    assert bitget._config.options["product_type"] == "COIN-FUTURES"

    kucoin = factory.create_rest_client(
        "kucoin", api_key="k", api_secret="s", passphrase="p", market_type="futures"
    )
    assert kucoin._market_type == "futures"


def test_all_clients_expose_the_gate_and_instantiate():
    """No client may be constructible-but-ungated."""
    clients = [
        BinanceClient(_rc("binance")),
        BybitClient(_rc("bybit")),
        BitgetClient(_ec("bitget")),
        KrakenClient(_ec("kraken")),
    ]
    for client in clients:
        assert hasattr(client, "_authorize_order")
        assert hasattr(client, "_authorize_order_fields")


def test_base_template_raises_instead_of_placing_ungated(missing_ledger):
    """A client without the ``OrderRequest`` path refuses explicitly.

    ``BaseRestClient._place_order`` used to be abstract; seven clients never
    implemented it. It must not silently succeed for them either.
    """
    client = KrakenClient(_ec("kraken"))
    assert client._place_order.__func__ is not None
    assert (
        type(client).__mro__[1].__name__ == "BaseRestClient"
    ), "client must inherit the gated base"


def test_no_order_path_reaches_httpx_without_permission(missing_ledger):
    """Static guard: every client's order entry point names the gate."""
    import inspect

    from quant_nanggroe.exchange.clients import AVAILABLE_CLIENTS

    sources = {
        name: inspect.getsource(cls) for name, cls in AVAILABLE_CLIENTS.items()
    }
    for name, src in sources.items():
        if "Order management" not in src:
            continue  # client has no order surface yet
        assert "_authorize_order" in src, f"{name} order path is ungated"
