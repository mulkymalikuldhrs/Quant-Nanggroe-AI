"""API-layer fail-open paths: a guard that cannot fire is worse than none.

Each test here corresponds to a place where the API reported a healthy or
empty-looking answer while the underlying measurement was missing, denied, or
never taken. The invariant under test is the same in all four cases: a value
the API displays must mean "measured, and measured to X" -- never "not
measured" or "the check did not run".

No test here opens an MT5 session or sends an order. The permission-denial
test drives the real TradingPermissionDenied through a stubbed execution
manager, never through a broker.
"""

from __future__ import annotations

import pytest

# ── Finding 1: max_drawdown reported 0.0 during a real drawdown breach ──


def _risk_manager_with_breach():
    """A real RiskManager whose DrawdownMonitor has genuinely breached.

    Built by construction rather than stubbed: the point is that the value the
    API reads comes from a monitor that actually walked equity down.
    """
    from quant_nanggroe.engine.risk.manager import RiskManager

    rm = RiskManager()
    rm.drawdown_monitor.update(10000.0)
    rm.drawdown_monitor.update(6500.0)  # -35% vs a 10% constitutional limit
    assert rm.drawdown_monitor.is_breached, "test setup failed to breach"
    return rm


class _StubApp:
    """Minimal stand-in for the FastAPI app.

    services.get_risk_manager() reads app.state._services["risk_manager"], so
    the stub reproduces exactly that -- anything else silently falls through to
    building a real RiskManager and the test stops testing the transport.
    """

    def __init__(self, risk_manager):
        self.state = type("_S", (), {"_services": {"risk_manager": risk_manager}})


def test_drawdown_breach_reports_non_zero_max_drawdown(monkeypatch):
    """A breached account must not report a historical max drawdown of 0.0.

    DrawdownMonitor.get_status() emits `max_drawdown_observed`; the route read
    `max_drawdown` with a 0.0 default, so the default fired on every call and
    the dashboard's historical drawdown was structurally incapable of being
    non-zero -- a constitutional halt displayed as a pristine account.
    """
    import asyncio

    from quant_nanggroe.api.routes import portfolio as portfolio_routes

    rm = _risk_manager_with_breach()
    truth = rm.status()["drawdown"]["max_drawdown_observed"]
    assert float(truth) > 0.0, "precondition: a breach must record a real drawdown"

    monkeypatch.setattr(
        "quant_nanggroe.services.get_risk_manager", lambda app: rm, raising=False
    )

    class _Req:
        app = _StubApp(rm)

    resp = asyncio.run(portfolio_routes.get_portfolio_risk(_Req()))

    assert float(resp.max_drawdown) > 0.0, (
        f"breach reported max_drawdown={resp.max_drawdown!r}; the API defaulted a "
        "missing key to 0.0 instead of reading max_drawdown_observed"
    )
    assert float(resp.max_drawdown) == pytest.approx(float(truth), abs=1e-6)
    assert float(resp.current_drawdown) == pytest.approx(float(truth), abs=1e-6)


def test_missing_drawdown_key_is_unknown_not_zero(monkeypatch):
    """A drawdown status missing its keys must not read as a healthy account.

    0.0 is reserved for measured-zero. An absent key is unknown, and unknown
    must surface as a failure (503), never as a fabricated zero.
    """
    import asyncio

    from fastapi import HTTPException

    from quant_nanggroe.api.routes import portfolio as portfolio_routes

    class _RM:
        def status(self):
            return {"drawdown": {}, "overall_status": "OK"}

    class _Req:
        app = _StubApp(_RM())

    monkeypatch.setattr(
        "quant_nanggroe.services.get_risk_manager", lambda app: _RM(), raising=False
    )

    with pytest.raises(HTTPException) as exc:
        asyncio.run(portfolio_routes.get_portfolio_risk(_Req()))

    assert exc.value.status_code == 503, (
        f"unknown drawdown returned {exc.value.status_code}, not 503 -- "
        "an unmeasured value must never render as 0.0"
    )


# ── Finding 2: POST /api/credentials/apply had no authorization check ──


@pytest.fixture
def auth_client():
    """Build an authenticated TestClient over the real app for a given role.

    Uses the real AuthMiddleware so the 403 comes from the actual auth stack
    rather than a simulated one. Tokens are signed with the SAME JWTAuth the
    app was built with (app.state.auth) -- create_app() derives the secret from
    cached Settings + .env, so minting with a guessed secret would only ever
    test the signature check.

    MT5 is wired lazily (api/app.py:175), so building the app opens no broker
    session and sends no order.
    """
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


def _apply(client):
    return client.post("/api/credentials/apply")


def test_viewer_cannot_apply_credentials(auth_client):
    """Applying credentials writes into os.environ -- ADMIN only.

    bootstrap_env() mutates process-wide state, so a VIEWER-scoped caller must
    not reach it. This handler previously had no role check at all, unlike its
    siblings, so any authenticated VIEWER could inject stored API keys into the
    running process.
    """
    from quant_nanggroe.security.auth import UserRole

    client = auth_client(UserRole.VIEWER)
    resp = _apply(client)

    assert resp.status_code == 403, (
        f"VIEWER reached POST /api/credentials/apply and got "
        f"{resp.status_code} {resp.text!r}; it writes os.environ"
    )


def test_admin_can_apply_credentials(auth_client, monkeypatch):
    """The gate must not simply close: ADMIN still gets through."""
    from quant_nanggroe.api.routes import credentials as cred_routes
    from quant_nanggroe.security.auth import UserRole

    monkeypatch.setattr(cred_routes, "bootstrap_env", lambda *a, **k: 3)

    resp = _apply(auth_client(UserRole.ADMIN))
    assert resp.status_code == 200, f"ADMIN was refused: {resp.text!r}"
    assert resp.json()["env_vars_set"] == 3


def test_credentials_siblings_still_gate_viewer(auth_client):
    """The fix must not have weakened the routes it was modelled on."""
    from quant_nanggroe.security.auth import UserRole

    client = auth_client(UserRole.VIEWER)
    assert client.get("/api/credentials").status_code == 403
    assert client.put("/api/credentials", json={}).status_code == 403


def test_absent_role_attribute_is_not_a_pass():
    """A missing user_role must deny, not fall through.

    The old idiom `hasattr(state, "user_role") and state.user_role != ADMIN`
    passes when the attribute is absent. AuthMiddleware always sets it today,
    but an absent attribute means an unauthenticated caller, who must be
    refused -- a check that cannot fire reads as a check that passed.
    """
    from fastapi import HTTPException

    from quant_nanggroe.api.routes import credentials as cred_routes

    class _State:
        pass  # no user_role attribute at all

    class _Req:
        state = _State()

    with pytest.raises(HTTPException) as exc:
        cred_routes._require_admin(_Req())
    assert exc.value.status_code == 403


def _seed_credentials(tmp_path, monkeypatch):
    import json

    monkeypatch.setenv("QNAI_STATE_DIR", str(tmp_path))
    path = tmp_path / "config" / "credentials.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "apiKeys": [
                    {"id": "k1", "name": "main", "key": "sk-live-SECRET-abcd",
                     "status": "connected"}
                ],
                "brokers": [
                    {"id": "b1", "name": "MT5", "login": "123", "password": "hunter2-PASS",
                     "server": "demo"}
                ],
                "llmKeys": [
                    {"id": "openai", "provider": "openai", "key": "sk-llm-SECRET-wxyz"}
                ],
                "exchanges": [],
                "riskLimits": {"maxLeverage": 2.0},
            }
        ),
        encoding="utf-8",
    )
    return path


def test_get_credentials_never_returns_raw_secret(auth_client, tmp_path, monkeypatch):
    """GET is for display metadata; raw keys must never reach the browser."""
    from quant_nanggroe.security.auth import UserRole

    _seed_credentials(tmp_path, monkeypatch)
    resp = auth_client(UserRole.ADMIN).get("/api/credentials")

    assert resp.status_code == 200, resp.text
    body = resp.text
    assert "sk-live-SECRET-abcd" not in body
    assert "hunter2-PASS" not in body
    assert "sk-llm-SECRET-wxyz" not in body
    data = resp.json()
    api = data["apiKeys"][0]
    assert api["has_key"] is True
    assert api["key_last4"] == "abcd"
    assert "key" not in api
    broker = data["brokers"][0]
    assert broker["has_password"] is True
    assert "password" not in broker


def test_put_preserves_omitted_secret_from_masked_get(auth_client, tmp_path, monkeypatch):
    """Saving the masked dashboard state must not erase the stored secret."""
    import json

    from quant_nanggroe.security.auth import UserRole

    path = _seed_credentials(tmp_path, monkeypatch)
    client = auth_client(UserRole.ADMIN)
    masked = client.get("/api/credentials").json()
    masked["apiKeys"][0]["name"] = "renamed"

    resp = client.put("/api/credentials", json={"apiKeys": masked["apiKeys"]})
    assert resp.status_code == 200, resp.text

    stored = json.loads(path.read_text(encoding="utf-8"))
    assert stored["apiKeys"][0]["name"] == "renamed"
    assert stored["apiKeys"][0]["key"] == "sk-live-SECRET-abcd"
    assert stored["brokers"][0]["password"] == "hunter2-PASS"


@pytest.mark.skipif(__import__("os").name != "posix", reason="POSIX mode bits only")
def test_credentials_file_is_owner_only(tmp_path, monkeypatch):
    import stat

    from quant_nanggroe.api.routes import credentials as cred_routes

    monkeypatch.setenv("QNAI_STATE_DIR", str(tmp_path))
    cred_routes._save({"apiKeys": []})
    mode = stat.S_IMODE(cred_routes._cred_path().stat().st_mode)
    assert mode == 0o600


# ── Finding 3: /risk-check always returned an empty checkpoint map ──


def _risk_check_request():
    from quant_nanggroe.api.schemas import RiskCheckRequest

    return RiskCheckRequest(
        symbol="EURUSD", direction="BUY", entry=1.1000, lot_size=0.01,
        account_balance=10000.0,
    )


def _risk_check_http(result):
    """An http_request whose RiskManager returns a canned gate result."""

    class _RM:
        def check_trade(self, **kw):
            return result

    class _Req:
        app = _StubApp(_RM())

    return _Req()


def test_risk_check_surfaces_real_failed_checkpoints():
    """A VETO must report which checkpoints failed, not an empty map.

    No producer emits a "checkpoints" key on the RiskManager path; the gate
    emits `failed_checkpoints`. The route read result.get("checkpoints", {}), so
    the endpoint whose docstring promises 9-checkpoint validation returned {}
    on every call -- including on a veto, where {} reads as "nothing wrong".
    """
    import asyncio

    from quant_nanggroe.api.routes import trading as trading_routes

    result = {
        "symbol": "EURUSD",
        "direction": "BUY",
        "verdict": "VETOED",
        "reason": "MAX_DRAWDOWN_BREACHED",
        "message": "Constitutional 10% maximum-drawdown limit breached.",
        "failed_checkpoints": ["max_drawdown"],
        "risk_pct": 0.0,
    }

    resp = asyncio.run(trading_routes.risk_check(_risk_check_request(), _risk_check_http(result)))

    assert resp.checkpoints_reported is True, (
        "the gate reported checkpoints but the response claims otherwise"
    )
    failed = [n for n, c in resp.checkpoints.items() if not c.passed]
    assert failed == ["max_drawdown"], (
        f"failed checkpoint lost in transport: {resp.checkpoints!r}"
    )


def test_risk_check_reports_reason_in_checkpoint_detail():
    """The veto reason must reach the caller, not just the checkpoint name."""
    import asyncio

    from quant_nanggroe.api.routes import trading as trading_routes

    result = {
        "verdict": "VETOED",
        "reason": "KILL_SWITCH_ACTIVE",
        "failed_checkpoints": ["kill_switch"],
    }
    resp = asyncio.run(trading_routes.risk_check(_risk_check_request(), _risk_check_http(result)))

    detail = resp.checkpoints["kill_switch"].value
    assert "KILL_SWITCH_ACTIVE" in detail, (
        f"reason code dropped from checkpoint detail: {detail!r}"
    )


def test_risk_check_approved_empty_map_is_flagged_reported():
    """An approval with no failures is a real, reported empty result.

    The empty map is only honest when it is flagged as actually reported --
    that is what separates "the gate ran and found nothing" from "the gate
    told us nothing".
    """
    import asyncio

    from quant_nanggroe.api.routes import trading as trading_routes

    result = {"verdict": "APPROVED", "failed_checkpoints": []}
    resp = asyncio.run(trading_routes.risk_check(_risk_check_request(), _risk_check_http(result)))

    assert resp.checkpoints_reported is True
    assert resp.checkpoints == {}


def test_risk_check_error_is_not_an_empty_clean_result():
    """An errored check must be visibly distinct from a clean approval."""
    import asyncio

    from quant_nanggroe.api.routes import trading as trading_routes

    class _Boom:
        def check_trade(self, **kw):
            raise RuntimeError("gate exploded")

    class _Req:
        app = _StubApp(_Boom())

    resp = asyncio.run(trading_routes.risk_check(_risk_check_request(), _Req()))

    assert resp.verdict == "ERROR"
    assert resp.checkpoints_reported is False, (
        "an errored risk check reported checkpoints_reported=True; an empty "
        "map with that flag reads as 'everything passed'"
    )


def test_build_checkpoints_refuses_a_missing_gate_key():
    """A result with no failed_checkpoints key is unknown, not 'all passed'."""
    from quant_nanggroe.api.routes import trading as trading_routes

    with pytest.raises(KeyError):
        trading_routes._build_checkpoints({"verdict": "APPROVED"})


# ── Finding 4: a permission denial returned 200 OK ──


class _OrderReq:
    symbol = "EURUSD"
    direction = "BUY"
    quantity = 0.01
    price = 1.1
    stop_loss = 1.0
    take_profit = 1.2
    order_type = "MARKET"
    # Mirrors OrderRequest. `strategy` is optional and defaults to None, so an
    # unattributed order is the case these refusal tests exercise.
    strategy = None


class _HttpReq:
    class state:
        user_id = "probe"
        user_role = None


def _patch_order(monkeypatch, execution_manager):
    """Drive place_order with a stub execution manager -- never a broker.

    Also neutralizes the role gate: place_order imports require_role from
    security.auth at call time, so that is the name to patch. This keeps the
    test focused on transport of the refusal, not on auth.
    """
    import quant_nanggroe.security.auth as auth_mod

    monkeypatch.setattr(
        "quant_nanggroe.api.routes.trading._get_execution_manager",
        lambda req: execution_manager,
    )
    monkeypatch.setattr(auth_mod, "require_role", lambda *a, **k: None)


def _denying_em():
    """Execution manager shaped like the real one after it swallows a denial.

    engine/execution/manager.py:540-548 catches the raised
    TradingPermissionDenied, records EXECUTION_FAILED with the error type, and
    returns None -- so the route must recover the cause from the audit log.
    """

    class _EM:
        def __init__(self):
            self._audit = []

        async def execute_order(self, order):
            self._audit.append(
                {
                    "action": "EXECUTION_FAILED",
                    "order_id": order.id,
                    "error": "trading denied for 'ensemble': STRATEGY_NOT_IN_EVIDENCE",
                    "error_type": "TradingPermissionDenied",
                }
            )
            return None

        def get_audit_log(self):
            return list(self._audit)

    return _EM()


def _guard_blocked_em():
    """Execution manager blocked by an ordinary guard, not the permission gate."""

    class _EM:
        def __init__(self):
            self._audit = []

        async def execute_order(self, order):
            self._audit.append(
                {
                    "action": "GUARD_BLOCKED",
                    "order_id": order.id,
                    "guard": "MaxPositionGuard",
                }
            )
            return None

        def get_audit_log(self):
            return list(self._audit)

    return _EM()


def test_permission_denial_is_not_200(monkeypatch):
    """A constitutional refusal must not be reported as success.

    TradingPermissionDenied is a PermissionError, so the bare
    `except Exception` turned a denial into 200 OK with status="ERROR" --
    indistinguishable from a transient failure. It must be a 4xx.
    """
    import asyncio

    from fastapi import HTTPException

    from quant_nanggroe.api.routes import trading as trading_routes

    em = _denying_em()
    _patch_order(monkeypatch, em)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(trading_routes.place_order(_OrderReq(), _HttpReq()))

    assert 400 <= exc.value.status_code < 500, (
        f"permission denial returned {exc.value.status_code}, not a 4xx"
    )
    assert exc.value.status_code == 403
    assert "TradingPermissionDenied" in str(exc.value.detail)


def test_permission_denial_is_distinguishable_from_a_guard_block(monkeypatch):
    """The whole point of the gate: 'refused' must not read as 'something broke'.

    Both cases end with no fill, so the caller must be able to tell a
    constitutional refusal apart from an ordinary risk-guard rejection.
    """
    import asyncio

    from fastapi import HTTPException

    from quant_nanggroe.api.routes import trading as trading_routes

    codes = {}
    for label, em in (("denial", _denying_em()), ("guard", _guard_blocked_em())):
        _patch_order(monkeypatch, em)
        with pytest.raises(HTTPException) as exc:
            asyncio.run(trading_routes.place_order(_OrderReq(), _HttpReq()))
        codes[label] = exc.value.status_code

    assert codes["denial"] != codes["guard"], (
        "a permission denial and an ordinary guard block are indistinguishable "
        f"to the caller (both {codes['denial']})"
    )


def test_transient_failure_is_5xx_not_4xx(monkeypatch):
    """A broker/network failure must not masquerade as a constitutional refusal."""
    import asyncio

    from fastapi import HTTPException

    from quant_nanggroe.api.routes import trading as trading_routes

    class _EM:
        async def execute_order(self, order):
            raise ConnectionResetError("broker socket dropped")

        def get_audit_log(self):
            return []

    _patch_order(monkeypatch, _EM())

    with pytest.raises(HTTPException) as exc:
        asyncio.run(trading_routes.place_order(_OrderReq(), _HttpReq()))

    assert exc.value.status_code >= 500, (
        f"transient failure returned {exc.value.status_code}; a caller could "
        "read it as the constitutional gate refusing the trade"
    )


def test_direct_permission_denial_raises_before_generic_handler(monkeypatch):
    """When the denial is not swallowed upstream it still maps to 403."""
    import asyncio

    from fastapi import HTTPException

    from quant_nanggroe.api.routes import trading as trading_routes

    class _EM:
        async def execute_order(self, order):
            raise trading_routes.TradingPermissionDenied(
                "OOS_PROFIT_FACTOR_BELOW_MINIMUM", "ensemble"
            )

        def get_audit_log(self):
            return []

    _patch_order(monkeypatch, _EM())

    with pytest.raises(HTTPException) as exc:
        asyncio.run(trading_routes.place_order(_OrderReq(), _HttpReq()))

    assert exc.value.status_code == 403
    assert "OOS_PROFIT_FACTOR_BELOW_MINIMUM" in str(exc.value.detail)


def test_find_permission_denial_ignores_other_orders():
    """The audit scan must not attribute another order's denial to this one."""
    from quant_nanggroe.api.routes import trading as trading_routes

    em = _denying_em()
    em._audit.append(
        {
            "action": "EXECUTION_FAILED",
            "order_id": "some-other-order",
            "error_type": "TradingPermissionDenied",
            "error": "denied",
        }
    )
    assert trading_routes._find_permission_denial(em, "order-abc") is None


def test_create_app_refuses_repository_default_jwt_secret(monkeypatch):
    """The secret committed in .env must not be accepted as strong."""
    monkeypatch.setenv("QNAI_JWT_SECRET", "qna-local-jwt-secret-change-me")
    from quant_nanggroe.api.app import create_app

    with pytest.raises(RuntimeError, match="REFUSING TO BOOT"):
        create_app()
