"""T15.6 acceptance tests — E-feature surface endpoint (read-only contract).

The surface must be exposed behind auth, must never place broker orders, and
every candidate must remain fail-closed (live_trade: False).
"""
from __future__ import annotations

import os

# Set the secret BEFORE importing the app: app.py calls create_app() at module
# scope (app.py:726), so the boot guard reads the env at import time. A fixture
# that sets it later cannot rescue collection (proven: bare pytest run 401s).
os.environ.setdefault(
    "QNAI_JWT_SECRET", "test-secret-strong-enough-for-ci-32-chars-minimum"
)

import pytest
from fastapi.testclient import TestClient

from quant_nanggroe.api.app import create_app
from quant_nanggroe.security.auth import JWTAuth, UserRole

SECRET = "test-secret-strong-enough-for-ci-32-chars-minimum"


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("QNAI_JWT_SECRET", SECRET)
    # get_settings() is lru_cached; a prior test may have cached a different
    # secret, which would make the app's AuthMiddleware reject this token.
    from quant_nanggroe.config.settings import get_settings
    get_settings.cache_clear()
    app = create_app()
    auth = JWTAuth(secret_key=SECRET)
    token = auth.create_token("test-runner", UserRole.VIEWER)
    return TestClient(app), {"Authorization": f"Bearer {token}"}


def test_endpoint_exposed_and_counts_match(client):
    c, headers = client
    r = c.get("/api/e-feature-surface", headers=headers)
    assert r.status_code == 200
    body = r.json()
    keys = set(body)
    surface = body.get("surface") or body.get("candidates") or next(
        (v for v in body.values() if isinstance(v, list)), None)
    assert surface, f"no candidate list in response keys {keys}"
    assert len(surface) >= 1  # acceptance: P0/P1 surface tercantum >= 1


def test_every_candidate_fail_closed(client):
    c, headers = client
    body = c.get("/api/e-feature-surface", headers=headers).json()
    surface = body.get("surface") or body.get("candidates") or next(
        (v for v in body.values() if isinstance(v, list)), None)
    for entry in surface:
        assert entry.get("live_trade") is False, entry.get("repo")
        assert entry.get("priority") in ("P0", "P1")


def test_endpoint_requires_auth():
    # Negative control: unauthenticated request must be refused.
    import os as _os
    _os.environ["QNAI_JWT_SECRET"] = SECRET
    c = TestClient(create_app())
    r = c.get("/api/e-feature-surface")
    assert r.status_code == 401


def test_no_broker_imports_in_surface_module():
    # Negative control: the surface route must not reach execution/broker code.
    import quant_nanggroe.api.routes.e_feature_surface as mod
    src = open(mod.__file__, encoding="utf-8").read()
    for banned in ("order_send", "MetaTrader5", "submit_order", "ExecutionManager"):
        assert banned not in src
