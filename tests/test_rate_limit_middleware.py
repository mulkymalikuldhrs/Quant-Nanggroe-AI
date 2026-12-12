"""Rate limit middleware: loopback cap is separate from the remote cap.

Context: the dashboard proxies every browser call through one loopback socket,
so a single operator browsing all pages shares one bucket. A 43-page crawl
measured ~195 calls inside one 60 s window and tripped the 180/min cap,
returning 429 for real page loads. Loopback now gets its own cap; non-loopback
clients keep the strict one, which is the negative control below.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from quant_nanggroe.api.middleware import RateLimitMiddleware, rate_limit_env_int


def _client(rpm: int, loopback_rpm: int, host: str) -> TestClient:
    app = FastAPI()

    @app.get("/ping")
    def ping() -> dict[str, bool]:  # pragma: no cover - trivial route
        return {"ok": True}

    app.add_middleware(
        RateLimitMiddleware,
        requests_per_minute=rpm,
        loopback_requests_per_minute=loopback_rpm,
    )
    return TestClient(app, client=(host, 51820))


def test_loopback_uses_its_own_cap():
    client = _client(rpm=2, loopback_rpm=4, host="127.0.0.1")
    assert [client.get("/ping").status_code for _ in range(4)] == [200] * 4
    assert client.get("/ping").status_code == 429


def test_remote_client_keeps_the_strict_cap():
    """Negative control: the loopback allowance must not leak to remote clients."""
    client = _client(rpm=2, loopback_rpm=4, host="10.1.2.3")
    assert [client.get("/ping").status_code for _ in range(2)] == [200, 200]
    assert client.get("/ping").status_code == 429


def test_ipv6_loopback_counts_as_loopback():
    client = _client(rpm=1, loopback_rpm=3, host="::1")
    assert [client.get("/ping").status_code for _ in range(3)] == [200] * 3
    assert client.get("/ping").status_code == 429


def test_loopback_cap_never_below_general_cap():
    client = _client(rpm=3, loopback_rpm=1, host="127.0.0.1")
    assert [client.get("/ping").status_code for _ in range(3)] == [200] * 3
    assert client.get("/ping").status_code == 429


@pytest.mark.parametrize("raw", ["fast", "0", "-5"])
def test_malformed_rate_limit_env_refuses(monkeypatch, raw):
    monkeypatch.setenv("QNA_RATE_LIMIT_LOOPBACK_RPM", raw)
    with pytest.raises(ValueError):
        rate_limit_env_int("QNA_RATE_LIMIT_LOOPBACK_RPM", 600)


def test_absent_rate_limit_env_uses_default(monkeypatch):
    monkeypatch.delenv("QNA_RATE_LIMIT_RPM", raising=False)
    assert rate_limit_env_int("QNA_RATE_LIMIT_RPM", 180) == 180
