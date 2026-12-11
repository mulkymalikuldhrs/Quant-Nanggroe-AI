"""T16.5 — Exness RSA signing and host discovery (mocked, no network).

The fake transport verifies the signature with the matching public key, so a
broken signing helper cannot pass by echoing a canned response.
"""
from __future__ import annotations

import base64
from urllib.parse import urlsplit

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from quant_nanggroe.exchange import exness_broker as ex
from quant_nanggroe.exchange.base import (
    AuthenticationError,
    ExchangeConfig,
    ExchangeState,
)
from quant_nanggroe.exchange.exness_broker import (
    ExnessBroker,
    canonical_payload,
    load_private_key,
    sign_request,
)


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
    """Verifies the request signature; serves canned JSON per (method, path)."""

    def __init__(self, rsa_key, routes=None):
        self.key = rsa_key
        self.routes = routes or {}
        self.calls = []
        self.signature_failures = 0

    def __call__(self, method, url, headers, body):
        parts = urlsplit(url)
        path = parts.path + (f"?{parts.query}" if parts.query else "")
        self.calls.append((method, url, headers.get("X-Exness-Signature")))
        ts = headers.get("X-Exness-Timestamp")
        sig = headers.get("X-Exness-Signature")
        try:
            self.key.public_key().verify(
                base64.b64decode(sig or ""),
                canonical_payload(method, path, int(ts or 0), body),
                padding.PKCS1v15(),
                hashes.SHA256(),
            )
        except Exception:
            self.signature_failures += 1
            return 401, {}, b'{"error":"invalid signature"}'
        route = self.routes.get((method, path.split("?")[0]))
        if route is None:
            return 404, {}, b"{}"
        status, payload = route
        return status, {}, payload if isinstance(payload, bytes) else __import__("json").dumps(payload).encode()


def test_signature_is_deterministic_and_covers_body(rsa_key, pem):
    ts1, sig1 = sign_request("GET", "/api/v1/ping", b"", secret=pem, timestamp_ms=1700000000000)
    ts2, sig2 = sign_request("GET", "/api/v1/ping", b"", secret=pem, timestamp_ms=1700000000000)
    assert ts1 == ts2 == "1700000000000"
    assert sig1 == sig2
    rsa_key.public_key().verify(
        base64.b64decode(sig1),
        canonical_payload("GET", "/api/v1/ping", 1700000000000, b""),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )
    _, sig3 = sign_request("GET", "/api/v1/ping", b"{}", secret=pem, timestamp_ms=1700000000000)
    assert sig3 != sig1, "signature must cover the body"


def test_base64_der_secret_is_accepted(rsa_key):
    der = rsa_key.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    loaded = load_private_key(base64.b64encode(der).decode("ascii"))
    assert loaded.key_size == 2048


def test_invalid_signature_raises_authentication_error(rsa_key, pem, monkeypatch):
    """Negative control: the broker's signature is rejected with 401."""
    monkeypatch.setenv("EXNESS_API_KEY", "key-1")
    monkeypatch.setenv("EXNESS_API_SECRET", pem)
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    # Transport verifies against a DIFFERENT key -> every request is a 401.
    transport = FakeTransport(other, routes={})
    broker = ExnessBroker(transport=transport, hosts=["https://h1"], host="https://h1")

    with pytest.raises(AuthenticationError):
        import asyncio
        asyncio.run(broker.discover_accounts())
    assert transport.signature_failures == 1


def test_valid_signature_is_accepted(rsa_key, pem, monkeypatch):
    """Positive control for the test above: the same fake accepts the real key."""
    monkeypatch.setenv("EXNESS_API_KEY", "key-1")
    monkeypatch.setenv("EXNESS_API_SECRET", pem)
    transport = FakeTransport(
        rsa_key,
        routes={("GET", "/api/v1/accounts"): (200, {"accounts": [{"login": 777}]})},
    )
    broker = ExnessBroker(transport=transport, hosts=["https://h1"], host="https://h1")
    import asyncio
    rows = asyncio.run(broker.discover_accounts())
    assert [r["login"] for r in rows] == [777]
    assert transport.signature_failures == 0


def test_missing_secret_raises_authentication_error_not_type_error(monkeypatch):
    monkeypatch.delenv("EXNESS_API_SECRET", raising=False)
    monkeypatch.setenv("EXNESS_API_KEY", "key-only")
    broker = ExnessBroker(config=ExchangeConfig(exchange_id="exness", api_key="key-only"))
    import asyncio
    with pytest.raises(AuthenticationError):
        asyncio.run(broker.discover_accounts())


def test_discover_host_caches_first_responding_candidate(rsa_key, pem, monkeypatch):
    monkeypatch.setenv("EXNESS_API_KEY", "key-1")
    monkeypatch.setenv("EXNESS_API_SECRET", pem)
    # An explicit EXNESS_API_HOST is an operator pin and wins over discovery;
    # .env sets one, so remove it to exercise the candidate-probe path.
    monkeypatch.delenv("EXNESS_API_HOST", raising=False)
    transport = FakeTransport(
        rsa_key,
        routes={
            ("GET", "/api/v1/ping"): (503, {}),  # every host answers 503 ...
        },
    )
    # ... except h2, which the fake special-cases below.
    original = transport.__call__

    def routed(method, url, headers, body):
        if url.startswith("https://h2") and url.endswith("/api/v1/ping"):
            transport.calls.append((method, url, None))
            return 200, {}, b"{}"
        return original(method, url, headers, body)

    broker = ExnessBroker(transport=routed, hosts=["https://h1", "https://h2"])
    import asyncio
    assert asyncio.run(broker.discover_host()) == "https://h2"
    probes_after_first = len(transport.calls)
    assert asyncio.run(broker.discover_host()) == "https://h2"
    assert len(transport.calls) == probes_after_first, "cache hit must not re-probe"


def test_no_credentials_never_touches_the_network(monkeypatch):
    monkeypatch.delenv("EXNESS_API_KEY", raising=False)
    monkeypatch.delenv("EXNESS_API_SECRET", raising=False)
    calls = []
    broker = ExnessBroker(transport=lambda *a: calls.append(a) or (200, {}, b"{}"))

    import asyncio
    assert asyncio.run(broker.connect()) is False
    assert broker.state is ExchangeState.ERROR
    assert asyncio.run(broker.discover_accounts()) == []
    assert calls == []


def test_connect_uses_signed_accounts_request(rsa_key, pem, monkeypatch):
    monkeypatch.setenv("EXNESS_API_KEY", "key-1")
    monkeypatch.setenv("EXNESS_API_SECRET", pem)
    transport = FakeTransport(
        rsa_key,
        routes={("GET", "/api/v1/accounts"): (200, {"accounts": [{"login": 42}]})},
    )
    broker = ExnessBroker(transport=transport, hosts=["https://h1"], host="https://h1")
    import asyncio
    assert asyncio.run(broker.connect()) is True
    assert broker.state is ExchangeState.CONNECTED
    assert transport.signature_failures == 0
    assert transport.calls and all(sig for _, _, sig in transport.calls)
