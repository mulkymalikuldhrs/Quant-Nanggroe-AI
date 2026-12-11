"""T16.7 — Exness orders are gated by trading permission before any egress.

Capital is NO-GO: an unadmitted strategy must be refused locally. The fake
transport counts calls, so a rejection that still contacted the broker fails
the test.
"""
from __future__ import annotations

import base64
import json
from urllib.parse import urlsplit

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from quant_nanggroe.engine.risk import trading_permission as tp
from quant_nanggroe.engine.risk.trading_permission import TradingPermissionDenied
from quant_nanggroe.exchange import exness_broker as ex
from quant_nanggroe.exchange.base import ExchangeConfig, ExchangeState
from quant_nanggroe.exchange.exness_broker import ExnessBroker, canonical_payload
from quant_nanggroe.types.orders import OrderSide, OrderType


@pytest.fixture()
def rsa_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture()
def pem(rsa_key):
    return rsa_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")


class FakeTransport:
    def __init__(self, key):
        self.key = key
        self.calls = []
        self.order_response = {"order": {"id": 4242, "status": "submitted"}}

    def __call__(self, method, url, headers, body):
        parts = urlsplit(url)
        path = parts.path + (f"?{parts.query}" if parts.query else "")
        self.calls.append((method, path))
        self.key.public_key().verify(
            base64.b64decode(headers["X-Exness-Signature"]),
            canonical_payload(method, path, int(headers["X-Exness-Timestamp"]), body),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        if method == "POST" and path == "/api/v1/orders":
            return 200, {}, json.dumps(self.order_response).encode()
        if path == "/api/v1/accounts":
            return 200, {}, b'{"accounts":[{"login": 1}]}'
        return 404, {}, b"{}"


def _connected_broker(key, pem):
    broker = ExnessBroker(
        config=ExchangeConfig(exchange_id="exness", api_key="key-1", api_secret=pem),
        transport=FakeTransport(key),
        hosts=["https://h1"], host="https://h1",
    )
    import asyncio
    assert asyncio.run(broker.connect()) is True
    assert broker.state is ExchangeState.CONNECTED
    return broker


def test_reject_when_not_authorized(rsa_key, pem, tmp_path, monkeypatch):
    """Negative control: no evidence file => local denial, zero broker calls."""
    monkeypatch.setattr(tp, "_default_path", lambda: tmp_path / "missing.json")
    broker = _connected_broker(rsa_key, pem)
    transport = broker._transport
    before = list(transport.calls)

    import asyncio
    with pytest.raises(TradingPermissionDenied) as err:
        asyncio.run(broker.place_order(
            symbol="EURUSD", side=OrderSide.BUY, order_type=OrderType.MARKET,
            quantity=0.01, strategy_name="not_admitted",
        ))
    assert err.value.reason == "EVIDENCE_FILE_MISSING"
    assert transport.calls == before, "a denied order must not reach the broker"


def test_reject_before_connection_state_is_checked(rsa_key, pem, tmp_path, monkeypatch):
    """Even a disconnected broker refuses on permission, not on transport."""
    monkeypatch.setattr(tp, "_default_path", lambda: tmp_path / "missing.json")
    broker = ExnessBroker(
        config=ExchangeConfig(exchange_id="exness", api_key="k", api_secret=pem),
        transport=FakeTransport(rsa_key),
        hosts=["https://h1"], host="https://h1",
    )
    assert broker.is_connected() is False
    import asyncio
    with pytest.raises(TradingPermissionDenied):
        asyncio.run(broker.place_order(
            symbol="EURUSD", side=OrderSide.SELL, order_type=OrderType.MARKET,
            quantity=0.01, strategy_name="not_admitted",
        ))


def test_admitted_path_maps_submission_to_an_order(rsa_key, pem, monkeypatch):
    """Positive control: with the gate satisfied, the signed POST maps cleanly."""
    monkeypatch.setattr(ex, "enforce_trading_permission", lambda *a, **k: None)
    broker = _connected_broker(rsa_key, pem)
    import asyncio
    order = asyncio.run(broker.place_order(
        symbol="EURUSD", side=OrderSide.BUY, order_type=OrderType.MARKET,
        quantity=0.5, strategy_name="admitted_for_test", client_order_id="c-1",
    ))
    assert order.id == "4242"
    assert order.broker_order_id == "4242"
    assert order.symbol == "EURUSD"
    posts = [c for c in broker._transport.calls if c == ("POST", "/api/v1/orders")]
    assert len(posts) == 1


def test_unacknowledged_order_is_an_error_not_a_fill(rsa_key, pem, monkeypatch):
    monkeypatch.setattr(ex, "enforce_trading_permission", lambda *a, **k: None)
    broker = _connected_broker(rsa_key, pem)
    broker._transport.order_response = {"order": {"status": "submitted"}}
    import asyncio
    with pytest.raises(Exception) as err:
        asyncio.run(broker.place_order(
            symbol="EURUSD", side=OrderSide.BUY, order_type=OrderType.MARKET,
            quantity=0.1, strategy_name="admitted_for_test",
        ))
    assert "broker id" in str(err.value)
