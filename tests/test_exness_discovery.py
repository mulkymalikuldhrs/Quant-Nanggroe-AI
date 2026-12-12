"""T16.6 — Exness account discovery feeds the ledger, never enables trading."""
from __future__ import annotations

import base64
import json
from urllib.parse import urlsplit

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from quant_nanggroe.engine.execution import account_ledger
from quant_nanggroe.exchange.base import ExchangeConfig
from quant_nanggroe.exchange.exness_broker import ExnessBroker, canonical_payload
from quant_nanggroe.exchange.factory import ExchangeFactory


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
    def __init__(self, key, accounts):
        self.key = key
        self.accounts = accounts
        self.calls = []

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
        if path == "/api/v1/accounts":
            return 200, {}, json.dumps({"accounts": self.accounts}).encode()
        return 404, {}, b"{}"


def _broker(rsa_key, pem, accounts):
    return ExnessBroker(
        config=ExchangeConfig(exchange_id="exness", api_key="key-1", api_secret=pem),
        transport=FakeTransport(rsa_key, accounts),
        hosts=["https://h1"], host="https://h1",
    )


def test_discovery_maps_exness_accounts_and_never_marks_tradable(rsa_key, pem):
    broker = _broker(rsa_key, pem, [{
        "login": 31234567, "server": "Exness-Real", "name": "Main",
        "currency": "USD", "balance": 1234.5, "equity": 1200.0,
    }])
    import asyncio
    rows = asyncio.run(broker.discover_accounts())
    assert rows == [{
        "login": 31234567, "server": "Exness-Real", "name": "Main",
        "currency": "USD", "balance": 1234.5, "equity": 1200.0,
        "tradable": False,
    }]
    assert broker.account_login == 31234567


def test_discovery_without_credentials_returns_empty(monkeypatch):
    monkeypatch.delenv("EXNESS_API_KEY", raising=False)
    monkeypatch.delenv("EXNESS_API_SECRET", raising=False)
    broker = ExnessBroker(
        config=ExchangeConfig(exchange_id="exness"),
        transport=lambda *a: pytest.fail("discovery must not touch the network"),
    )
    import asyncio
    assert asyncio.run(broker.discover_accounts()) == []


def test_factory_records_exness_accounts_without_enabling_them(
    rsa_key, pem, tmp_path, monkeypatch,
):
    ledger_file = tmp_path / "ledger.json"
    monkeypatch.setattr(account_ledger, "LEDGER_PATH", str(ledger_file))
    broker = _broker(rsa_key, pem, [{
        "login": 31234567, "server": "Exness-Real", "currency": "USD", "balance": 10.0,
    }])

    import asyncio
    factory = ExchangeFactory()
    result = asyncio.run(factory.discover_all_accounts({"exness": broker}))
    assert [r["login"] for r in result["exness"]] == [31234567]

    raw = json.loads(ledger_file.read_text(encoding="utf-8"))
    row = raw["exness:31234567"]
    assert row["login"] == 31234567
    assert row["broker"] == "exness"
    assert row["tradable"] is False, "discovery must never authorise trading"


def test_malformed_account_without_login_is_skipped(rsa_key, pem):
    broker = _broker(rsa_key, pem, [{"server": "x"}, {"login": "not-a-number"}])
    import asyncio
    assert asyncio.run(broker.discover_accounts()) == []


def test_empty_account_collection_is_an_empty_result(rsa_key, pem):
    broker = _broker(rsa_key, pem, [])
    import asyncio
    assert asyncio.run(broker.discover_accounts()) == []
