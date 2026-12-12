"""Local desktop auth mode: loopback without a key, everything else denied.

``QNA_AUTH_MODE=local`` exists for the single-user desktop deployment, where
the API is reached only through the same-machine dashboard. It must remain an
explicit opt-in and must never authenticate a non-loopback client.
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from quant_nanggroe.api.middleware import AuthMiddleware
from quant_nanggroe.security.auth import APIKeyAuth, JWTAuth, UserRole

SECRET = "test-secret-that-is-long-enough-for-hs256-signing"


def _app(local_mode: bool) -> FastAPI:
    app = FastAPI()

    @app.get("/api/whoami")
    async def whoami(request: Request):
        return {
            "user_id": request.state.user_id,
            "role": request.state.user_role.value,
        }

    app.add_middleware(
        AuthMiddleware,
        auth=JWTAuth(secret_key=SECRET),
        api_key_auth=APIKeyAuth(),
        exclude_paths=set(),
        local_mode=local_mode,
    )
    return app


def test_default_mode_rejects_loopback_without_credentials():
    client = TestClient(_app(local_mode=False), client=("127.0.0.1", 43123), base_url="http://127.0.0.1:8000")
    assert client.get("/api/whoami").status_code == 401


def test_local_mode_accepts_loopback_without_credentials():
    client = TestClient(_app(local_mode=True), client=("127.0.0.1", 43123), base_url="http://127.0.0.1:8000")
    resp = client.get("/api/whoami")
    assert resp.status_code == 200
    assert resp.json() == {"user_id": "local", "role": UserRole.ADMIN.value}


def test_local_mode_accepts_ipv6_loopback_without_credentials():
    client = TestClient(_app(local_mode=True), client=("::1", 43123), base_url="http://127.0.0.1:8000")
    assert client.get("/api/whoami").status_code == 200


def test_local_mode_rejects_non_loopback_without_credentials():
    client = TestClient(_app(local_mode=True), client=("203.0.113.9", 43123), base_url="http://127.0.0.1:8000")
    assert client.get("/api/whoami").status_code == 401


def test_local_mode_still_validates_a_supplied_bad_key():
    client = TestClient(_app(local_mode=True), client=("127.0.0.1", 43123), base_url="http://127.0.0.1:8000")
    resp = client.get(
        "/api/whoami", headers={"Authorization": "ApiKey not-a-real-key"}
    )
    assert resp.status_code == 401


def test_local_mode_rejects_foreign_host_header():
    """DNS rebinding: loopback peer + attacker Host must not be ADMIN."""
    client = TestClient(
        _app(local_mode=True), client=("127.0.0.1", 43123),
        base_url="http://127.0.0.1:8000",
    )
    resp = client.get("/api/whoami", headers={"Host": "attacker.example"})
    assert resp.status_code == 403


def test_local_mode_rejects_cross_site_origin():
    """A browser page on another origin must not inherit local ADMIN."""
    client = TestClient(
        _app(local_mode=True), client=("127.0.0.1", 43123),
        base_url="http://127.0.0.1:8000",
    )
    resp = client.post(
        "/api/whoami",
        headers={"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"},
    )
    assert resp.status_code in (403, 405)


def test_local_mode_accepts_same_origin_browser_request():
    client = TestClient(
        _app(local_mode=True), client=("127.0.0.1", 43123),
        base_url="http://127.0.0.1:8000",
    )
    resp = client.get(
        "/api/whoami",
        headers={"Origin": "http://127.0.0.1:3000", "Sec-Fetch-Site": "same-origin"},
    )
    assert resp.status_code == 200, resp.text


def test_create_app_passes_local_mode_from_env(monkeypatch):
    monkeypatch.setenv("QNA_AUTH_MODE", "local")
    monkeypatch.setenv("QNAI_JWT_SECRET", SECRET)

    from quant_nanggroe.api.app import create_app

    app = create_app()
    kwargs = [
        m.kwargs
        for m in app.user_middleware
        if m.cls is AuthMiddleware
    ]
    assert kwargs and kwargs[-1].get("local_mode") is True
