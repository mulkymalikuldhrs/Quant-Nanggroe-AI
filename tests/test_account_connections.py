"""Account/broker connection registry — connectivity is not permission.

Each test names the invariant it protects. Secrets stay in the credential store,
new connections are data_only, and MT5 is never credential-logged-in in-process.
"""

from __future__ import annotations

import json

import pytest


@pytest.fixture
def store(tmp_path, monkeypatch):
    """Isolate credentials.json and disable the Windows ACL call."""
    from quant_nanggroe.api.routes import credentials

    monkeypatch.setenv("QNAI_STATE_DIR", str(tmp_path))
    monkeypatch.setattr(credentials, "_restrict_windows_acl", lambda _path: None)
    monkeypatch.delenv("QNA_LIVE_TRADING", raising=False)
    return tmp_path / "config" / "credentials.json"


@pytest.fixture
def auth_client(store):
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


def _direct(**overrides):
    payload = {
        "name": "binance-readonly",
        "type": "direct_api",
        "exchange": "binance",
        "api_key": "key-1234",
        "api_secret": "secret-5678",
    }
    payload.update(overrides)
    return payload


def test_add_persists_masked_and_defaults_data_only(store):
    """Invariant 1/4: add stores secrets, returns masks, role is data_only."""
    from quant_nanggroe.accounts import connections

    public = connections.add_connection(_direct())

    raw = json.loads(store.read_text(encoding="utf-8"))["brokers"][0]
    assert raw["api_key"] == "key-1234"
    assert raw["api_secret"] == "secret-5678"
    assert raw["role"] == "data_only"

    assert public["role"] == "data_only"
    assert public["has_api_key"] is True
    assert public["api_key_last4"] == "1234"
    assert "api_key" not in public
    assert "api_secret" not in public


def test_edit_omitted_secret_is_preserved_and_null_clears(store):
    """Invariant 2: blank/omitted edit keeps the secret; explicit None clears."""
    from quant_nanggroe.accounts import connections

    public = connections.add_connection(_direct())
    connections.update_connection(public["id"], {"name": "renamed"})
    raw = connections.get_connection(public["id"])
    assert raw["api_secret"] == "secret-5678"

    cleared = connections.update_connection(public["id"], {"api_secret": None})
    assert cleared["has_api_secret"] is False
    assert "api_secret" not in connections.get_connection(public["id"])


def test_direct_api_rejects_mt5_aliases(store):
    """Invariant 3: MT5 must use type=mt5/mt5x, never in-process direct_api."""
    from quant_nanggroe.accounts import connections

    for alias in ("mt5", "metatrader5", "metaquotes"):
        with pytest.raises(connections.ConnectionError_):
            connections.add_connection(_direct(exchange=alias))
    assert not store.exists()


def test_data_only_direct_api_is_not_registered(store):
    """Invariant 4: data_only never becomes an ExchangeManager order venue."""
    from quant_nanggroe.accounts import connections

    class FakeManager:
        def __init__(self):
            self.registered = []

        def get(self, name):
            return None

        def register(self, name, broker, role="primary"):
            self.registered.append((name, role))

    manager = FakeManager()
    public = connections.add_connection(_direct())
    result = connections.register_connection(manager, connections.get_connection(public["id"]))
    assert result["registered"] is False
    assert manager.registered == []

    connections.set_role(public["id"], "failover")
    result = connections.register_connection(manager, connections.get_connection(public["id"]))
    assert result["registered"] is True
    assert manager.registered and manager.registered[0][1] == "failover"


def test_policy_denied_mt5_cannot_be_activated(store):
    """Invariant 5: account policy gates every MT5/MT5X role above data_only."""
    from quant_nanggroe.accounts import connections

    public = connections.add_connection(
        {"name": "denied", "type": "mt5", "login": 214157, "server": "fundedelite"}
    )
    assert public["role"] == "data_only"
    assert public["policy"]["may_trade"] is False
    with pytest.raises(connections.ConnectionError_):
        connections.set_role(public["id"], "failover")


def test_api_auth_masking_and_404(auth_client, store):
    """Invariant 6: mutations are ADMIN-only, GET is masked, unknown id is 404."""
    from quant_nanggroe.security.auth import UserRole

    viewer = auth_client(UserRole.VIEWER)
    admin = auth_client(UserRole.ADMIN)

    added = admin.post("/api/accounts/connections", json=_direct())
    assert added.status_code == 200, added.text
    conn = added.json()["connection"]
    assert "api_secret" not in conn

    listed = viewer.get("/api/accounts/connections")
    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert body["count"] == 1
    assert "api_secret" not in body["connections"][0]
    assert body["connections"][0]["has_api_secret"] is True

    for method, path, kwargs in (
        ("post", "/api/accounts/connections", {"json": _direct(name="x")}),
        ("patch", f"/api/accounts/connections/{conn['id']}", {"json": {"name": "x"}}),
        ("delete", f"/api/accounts/connections/{conn['id']}", {}),
        ("post", f"/api/accounts/connections/{conn['id']}/test", {"json": {}}),
        ("post", f"/api/accounts/connections/{conn['id']}/activate", {"json": {"role": "failover", "confirm": True}}),
    ):
        resp = getattr(viewer, method)(path, **kwargs)
        assert resp.status_code == 403, (method, path, resp.text)

    assert admin.get("/api/accounts/connections/missing/monitor").status_code == 404
    assert admin.get("/api/accounts/connections").status_code == 200


def test_monitor_never_invents_balance_and_is_read_only(store):
    """Invariant 7: unregistered direct API is not_registered, no fake numbers."""
    from quant_nanggroe.accounts import connections

    public = connections.add_connection(_direct())
    result = connections.monitor_connection(connections.get_connection(public["id"]))
    assert result["connected"] is False
    assert result["state"] == "not_registered"
    assert result["connect_attempted"] is False
    assert "balance" not in result
    assert "equity" not in result


def test_corrupt_store_refuses_write_and_is_not_overwritten(store):
    """Invariant 8: strict load means a corrupt store is never replaced."""
    from quant_nanggroe.accounts import connections

    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text("{not-json", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        connections.add_connection(_direct())
    assert store.read_text(encoding="utf-8") == "{not-json"


def test_credentials_put_rejects_broker_body(auth_client, store):
    """T25.1: connection records cannot be rewritten through /api/credentials."""
    from quant_nanggroe.security.auth import UserRole

    admin = auth_client(UserRole.ADMIN)
    resp = admin.put(
        "/api/credentials",
        json={"brokers": [{"id": "conn_x", "role": "primary", "enabled": True}]},
    )
    assert resp.status_code == 400, resp.text
    assert not store.exists(), "rejected body must not touch the credential store"

    ok = admin.put("/api/credentials", json={"apiKeys": []})
    assert ok.status_code == 200, ok.text


def test_patch_invalid_payload_keeps_registration(store, monkeypatch):
    """T25.2: a failed edit must not drop the previous conn_<id> registration."""
    from types import SimpleNamespace

    from fastapi import HTTPException

    from quant_nanggroe.accounts import connections
    from quant_nanggroe.api.routes import accounts as accounts_route

    class Manager:
        def __init__(self):
            self.items = {}

        def get(self, name):
            return self.items.get(name)

        def register(self, name, broker, role="primary"):
            self.items[name] = broker

        def unregister(self, name):
            self.items.pop(name, None)

    manager = Manager()
    public = connections.add_connection(_direct())
    connections.set_role(public["id"], "failover")
    record = connections.get_connection(public["id"])
    monkeypatch.setattr(connections, "build_broker", lambda rec: object())
    assert connections.register_connection(manager, record)["registered"] is True
    assert manager.items

    def boom(*args, **kwargs):
        raise connections.ConnectionError_("invalid edit")

    monkeypatch.setattr(connections, "update_connection", boom)
    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(exchange_manager=manager))
    )
    with pytest.raises(HTTPException):
        accounts_route.update_connection(
            public["id"], accounts_route.ConnectionPayload(name="x"), request
        )
    assert manager.items, "failed update removed a working registration"


def test_mt5_discovery_never_grants_execution_and_public_gates_type(monkeypatch):
    """type=mt5 discovery is monitor-only; _public() owns the type gate."""
    from quant_nanggroe.accounts import connections
    from quant_nanggroe.engine.execution import account_discovery
    from quant_nanggroe.engine.execution.account_type import AccountType

    account = account_discovery.DiscoveredAccount(
        login=123, server="Broker-Demo", account_type=AccountType.DEMO
    )
    monkeypatch.setattr(account_discovery, "discover_accounts", lambda *a, **k: [account])
    monkeypatch.setattr(connections, "_verdict", lambda *a, **k: {"may_trade": True})

    base = {"id": "m", "type": "mt5x", "login": 123, "server": "broker-demo", "enabled": True}
    # _discover_mt5() is only reached for type=mt5; it never grants execution.
    assert connections._discover_mt5({**base, "role": "data_only"})["execution_eligible"] is False
    assert connections._discover_mt5({**base, "role": "failover"})["execution_eligible"] is False
    # The type gate lives in _public().
    assert connections._public({**base, "role": "failover"})["execution_eligible"] is True
    assert connections._public({**base, "type": "mt5", "role": "failover"})[
        "execution_eligible"
    ] is False


def test_mt5x_connect_refuses_identity_mismatch(monkeypatch):
    """T25.4: a gateway account differing from the stored identity is refused."""
    from quant_nanggroe.connectors.mt5x_broker import MT5XBroker, MT5XRefused

    broker = MT5XBroker(login=111, server="Stored-Server")
    monkeypatch.setattr(broker, "_call", lambda *a, **k: {"healthy": True})
    monkeypatch.setattr(
        broker,
        "account_snapshot",
        lambda: {"login": 222, "server": "Stored-Server", "trade_mode": "demo"},
    )
    with pytest.raises(MT5XRefused) as excinfo:
        broker.connect()
    assert excinfo.value.code == "identity_mismatch"
    assert broker.connected is False
    assert broker.login == 111


def test_mt5x_connect_refuses_non_numeric_snapshot_login(monkeypatch):
    """T25.4: a malformed gateway login is a controlled refusal, not ValueError."""
    from quant_nanggroe.connectors.mt5x_broker import MT5XBroker, MT5XRefused

    broker = MT5XBroker(login=111, server="Stored-Server")
    monkeypatch.setattr(broker, "_call", lambda *a, **k: {"healthy": True})
    monkeypatch.setattr(
        broker,
        "account_snapshot",
        lambda: {"login": "not-a-number", "server": "Stored-Server", "trade_mode": "demo"},
    )
    with pytest.raises(MT5XRefused) as excinfo:
        broker.connect()
    assert excinfo.value.code == "identity_mismatch"
    assert broker.connected is False
    assert broker.login == 111


def test_mt5_monitor_never_touches_exchange_manager(monkeypatch):
    """T25.5: MT5 monitor is read-only and never routes through the EM."""
    from quant_nanggroe.accounts import connections
    from quant_nanggroe.engine.execution import account_discovery

    monkeypatch.setattr(account_discovery, "discover_accounts", lambda *a, **k: [])

    class Boom:
        def get(self, name):  # pragma: no cover - must never run
            raise AssertionError("monitor must not use the exchange manager")

    record = {
        "id": "m",
        "type": "mt5",
        "login": 1,
        "server": "s",
        "enabled": True,
        "role": "data_only",
    }
    result = connections.monitor_connection(record, Boom())
    assert result["state"] == "offline"
    assert result["connect_attempted"] is False
