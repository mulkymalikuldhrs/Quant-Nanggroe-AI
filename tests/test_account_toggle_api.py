"""Operator toggle API — fail-closed and policy-bounded.

The toggle is a second, independent authority. It may only *narrow* what the
account policy permits: enabling a policy-denied account must fail, disabling
must always work, and discovery must never enable anything.
"""

from __future__ import annotations

import json

import pytest


@pytest.fixture
def auth_client():
    """Authenticated TestClient over the real app, using the real middleware."""
    from fastapi.testclient import TestClient

    from quant_nanggroe.api.app import create_app

    app = create_app()
    jwt_auth = getattr(app.state, "auth", None)
    if jwt_auth is None:
        pytest.skip("app does not expose its JWTAuth; cannot mint a valid token")

    def _client(role):
        token = jwt_auth.create_token(user_id="probe", role=role)
        return TestClient(app, headers={"Authorization": f"Bearer {token}"})

    return _client


@pytest.fixture
def ledger(tmp_path, monkeypatch):
    """Isolate the ledger file from the workstation's real ledger."""
    import quant_nanggroe.engine.execution.account_ledger as al

    path = tmp_path / "account_ledger.json"
    monkeypatch.setattr(al, "LEDGER_PATH", str(path))
    monkeypatch.delenv("QNA_TRADABLE_ACCOUNTS", raising=False)
    monkeypatch.delenv("QNA_ANALYSIS_ONLY_ACCOUNTS", raising=False)
    monkeypatch.delenv("QNA_ANALYSIS_ONLY_SERVERS", raising=False)
    return path


def _seed(path, login: int, *, server: str = "Demo-Server", tradable: bool = False):
    path.write_text(
        json.dumps(
            {
                f"mt5:{login}": {
                    "login": login,
                    "broker": "mt5",
                    "server": server,
                    "name": "probe",
                    "first_seen": "2026-11-26T00:00:00+00:00",
                    "last_seen": "2026-11-26T00:00:00+00:00",
                    "trades": 0,
                    "tradable": tradable,
                }
            }
        ),
        encoding="utf-8",
    )


def _stored(path, login: int) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))[f"mt5:{login}"]


def test_toggle_requires_admin(auth_client, ledger):
    """Negative control: a viewer cannot change the operator flag."""
    from quant_nanggroe.security.auth import UserRole

    _seed(ledger, 111)
    resp = auth_client(UserRole.VIEWER).post(
        "/api/accounts/111/toggle", json={"enabled": True}
    )
    assert resp.status_code == 403, resp.text
    assert _stored(ledger, 111)["tradable"] is False


def test_unknown_account_is_404(auth_client, ledger):
    from quant_nanggroe.security.auth import UserRole

    resp = auth_client(UserRole.ADMIN).post(
        "/api/accounts/999999/toggle", json={"enabled": False}
    )
    assert resp.status_code == 404, resp.text


def test_admin_can_disable_an_enabled_account(auth_client, ledger):
    from quant_nanggroe.security.auth import UserRole

    _seed(ledger, 111, tradable=True)
    resp = auth_client(UserRole.ADMIN).post(
        "/api/accounts/111/toggle", json={"enabled": False}
    )
    assert resp.status_code == 200, resp.text
    assert _stored(ledger, 111)["tradable"] is False


def test_enabling_a_policy_denied_account_is_409(auth_client, ledger):
    """The operator flag can never lift an account-policy refusal."""
    from quant_nanggroe.security.auth import UserRole

    _seed(ledger, 111)
    resp = auth_client(UserRole.ADMIN).post(
        "/api/accounts/111/toggle", json={"enabled": True}
    )
    assert resp.status_code == 409, resp.text
    assert "policy" in resp.json()["detail"].lower()
    assert _stored(ledger, 111)["tradable"] is False


def test_operator_flag_composes_with_policy(auth_client, ledger, monkeypatch):
    """Policy tradable + operator enabled => effective tradable."""
    from quant_nanggroe.security.auth import UserRole

    monkeypatch.setenv("QNA_TRADABLE_ACCOUNTS", "111")
    _seed(ledger, 111)

    resp = auth_client(UserRole.ADMIN).post(
        "/api/accounts/111/toggle", json={"enabled": True}
    )
    assert resp.status_code == 200, resp.text

    rows = auth_client(UserRole.VIEWER).get("/api/accounts/ledger").json()
    row = next(r for r in rows["accounts"] if r["login"] == 111)
    assert row["policy_may_trade"] is True
    assert row["operator_enabled"] is True
    assert row["tradable"] is True
    assert rows["tradable_count"] == 1


def test_ledger_does_not_render_a_policy_denied_account_as_tradable(
    auth_client, ledger
):
    """A stale operator flag cannot override a deny — the classic money bug."""
    from quant_nanggroe.security.auth import UserRole

    _seed(ledger, 111, tradable=True)  # legacy row, policy now denies
    payload = auth_client(UserRole.ADMIN).get("/api/accounts/ledger").json()
    row = next(r for r in payload["accounts"] if r["login"] == 111)
    assert row["operator_enabled"] is True
    assert row["policy_may_trade"] is False
    assert row["tradable"] is False
    assert row["refusal_reason"]


def test_discovery_never_enables_an_account(auth_client, ledger, monkeypatch):
    from quant_nanggroe.api.routes import accounts as accounts_routes
    from quant_nanggroe.security.auth import UserRole

    monkeypatch.setenv("QNA_TRADABLE_ACCOUNTS", "222")
    monkeypatch.setattr(
        accounts_routes,
        "_discover_mt5",
        lambda: [{"login": 222, "server": "Demo-Server", "name": "probe"}],
    )

    resp = auth_client(UserRole.ADMIN).post("/api/accounts/discover")
    assert resp.status_code == 200, resp.text
    assert resp.json()["new_accounts"] == 1
    assert _stored(ledger, 222)["tradable"] is False

    row = next(
        r for r in auth_client(UserRole.VIEWER).get("/api/accounts/ledger").json()["accounts"]
        if r["login"] == 222
    )
    assert row["policy_may_trade"] is True
    assert row["operator_enabled"] is False
    assert row["tradable"] is False


def test_discovery_requires_admin(auth_client, ledger):
    from quant_nanggroe.security.auth import UserRole

    resp = auth_client(UserRole.VIEWER).post("/api/accounts/discover")
    assert resp.status_code == 403, resp.text
