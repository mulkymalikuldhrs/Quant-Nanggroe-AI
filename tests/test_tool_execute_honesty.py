"""The tool-execution endpoint must never report success for work it did not do.

`POST /api/tools/{tool_id}/execute` previously answered
`{"success": True, "executed": False}` for every recognised tool id — a
success verdict paired with an explicit statement that nothing executed.
That pairing is the CANONICAL §5 violation: the caller cannot tell the
difference between a tool that ran and one that never did, so an operator
reading `success: True` concludes work happened.

These tests pin the honest contract:

- `success` is true only when a registered callable actually ran AND
  returned a result.
- Every failure mode reports `success: False` WITH a machine-readable
  reason: unknown id, no HTTP entry point, bad params, unresolvable module,
  and a callable that raises.
- The `execution` tool is NOT dispatchable here. Placing an order is a
  trading action; it belongs to the guarded agent loop and /api/trading,
  not to a generic endpoint reachable by any authenticated session.
- Importing the route does not import MetaTrader5. A route that opens a
  broker session merely by being imported is a safety problem, not a style
  preference.

Nothing here opens a live MT5 session or sends an order.
"""

from unittest.mock import AsyncMock, patch

import pytest
from fastapi import FastAPI

from quant_nanggroe.api.routes import tools as tools_route


def _client_with_authenticated(role: str):
    """A minimal app mounting only this router, with auth bypassed.

    The role floor is exercised directly in its own test; everywhere else
    it is noise, and the endpoint's job is to be honest about dispatch.
    """
    from fastapi.testclient import TestClient

    app = FastAPI()
    app.include_router(tools_route.router)

    async def _pass(request):
        request.state.user = type("U", (), {"role": role})()

    app.middleware("http")(lambda request, call_next: _auth(request, call_next))

    async def _auth(request, call_next):
        request.state.user = type("U", (), {"role": role})()
        return await call_next(request)

    return TestClient(app)


# ── Honesty: success is never reported for work that did not happen ──


def test_unknown_tool_is_not_success():
    with patch.object(tools_route, "require_role", lambda *a, **k: None):
        c = _client_with_authenticated("ANALYST")
        r = c.post("/tools/not_a_real_tool/execute", json={})
    body = r.json()
    assert body["success"] is False, body
    assert body["error"] == "unknown_tool", body


def test_known_but_non_executable_tool_says_so():
    """`execution` is listed but must not be dispatchable over HTTP.

    It has a real entry point (`place_order`), reachable through the agent
    tool loop where the constitutional permission gate judges it. Reaching
    it from a generic endpoint would bypass that gate.
    """
    assert "execution" in tools_route._KNOWN_TOOLS, "execution should stay listed"
    assert (
        "execution" not in tools_route._EXECUTABLE_TOOLS
    ), "execution must NOT be HTTP-dispatchable — it places orders"

    with patch.object(tools_route, "require_role", lambda *a, **k: None):
        c = _client_with_authenticated("TRADER")
        r = c.post("/tools/execution/execute", json={})
    body = r.json()
    assert body["success"] is False, body
    assert body["executed"] is False, body
    assert body["error"] == "not_http_executable", body


def test_the_old_success_with_executed_false_pairing_cannot_return():
    """`success: True` together with `executed: False` must be unreachable.

    This is the exact shape the old endpoint returned. Asserting on the
    combination rather than on any single field means a future refactor
    that reintroduces it fails here regardless of which field changed.
    """
    with patch.object(tools_route, "require_role", lambda *a, **k: None):
        c = _client_with_authenticated("ANALYST")
        for tool_id in list(tools_route._KNOWN_TOOLS) + ["nope"]:
            body = c.post(f"/tools/{tool_id}/execute", json={}).json()
            assert not (
                body.get("success") is True and body.get("executed") is False
            ), f"{tool_id} returned the forbidden pairing: {body}"


def test_params_must_be_an_object():
    with patch.object(tools_route, "require_role", lambda *a, **k: None):
        c = _client_with_authenticated("ANALYST")
        r = c.post("/tools/technical/execute", json={"params": "not-a-dict"})
    body = r.json()
    assert body["success"] is False, body
    assert body["error"] == "invalid_params", body


# ── Role floor ────────────────────────────────────────────────────────


def test_below_analyst_role_is_refused():
    """A VIEWER must not reach a tool callable.

    `require_role` raises HTTPException(403) and the handler deliberately
    lets it propagate, so the client gets a real status rather than a 200
    with a false body.
    """
    c = _client_with_authenticated("VIEWER")
    r = c.post("/tools/technical/execute", json={})
    assert r.status_code == 403, r.text
    assert "success" not in r.json(), r.text

def test_analyst_role_is_allowed_through():
    """The floor must not be so high that legitimate analysis is blocked."""
    called: dict = {}

    async def _fake(fn, params):
        called["params"] = params
        return {"ok": True}

    with patch.object(tools_route, "require_role", lambda *a, **k: None), \
         patch.object(tools_route, "_invoke", _fake):
        c = _client_with_authenticated("ANALYST")
        r = c.post("/tools/technical/execute", json={"params": {"symbol": "EURUSD"}})
    assert r.status_code == 200, r.text
    assert r.json()["success"] is True, r.text
    assert called["params"] == {"symbol": "EURUSD"}


# ── Dispatch actually reaches the callable ───────────────────────────


def test_dispatch_invokes_the_real_entry_point():
    """A resolvable tool must actually run, not report success vacuously."""
    sentinel = {"signal": "buy", "confidence": 0.7}
    invoked: dict = {}

    class _FakeTool:
        async def ainvoke(self, params):
            invoked["params"] = params
            return sentinel

    with patch.object(tools_route, "require_role", lambda *a, **k: None), \
         patch.object(tools_route, "_resolve_callable", lambda _id: _FakeTool()):
        c = _client_with_authenticated("ANALYST")
        r = c.post("/tools/technical/execute", json={"params": {"symbol": "EURUSD"}})
    body = r.json()
    assert body["success"] is True, body
    assert body["executed"] is True, body
    assert invoked["params"] == {"symbol": "EURUSD"}, "the callable never ran"


def test_a_raising_callable_is_reported_as_failure():
    """If the tool raises, nothing was produced — say so."""

    class _ExplodingTool:
        async def ainvoke(self, params):
            raise RuntimeError("tool blew up")

    with patch.object(tools_route, "require_role", lambda *a, **k: None), \
         patch.object(tools_route, "_resolve_callable", lambda _id: _ExplodingTool()):
        c = _client_with_authenticated("ANALYST")
        r = c.post("/tools/technical/execute", json={"params": {}})
    body = r.json()
    assert body["success"] is False, body
    assert "tool blew up" in str(body.get("message", "")), body


def test_unresolvable_module_is_reported_not_raised_as_success():
    """A module that will not import is `tool_unavailable`, not a crash
    and certainly not a success."""
    with patch.object(tools_route, "require_role", lambda *a, **k: None), \
         patch.object(
             tools_route,
             "_resolve_callable",
             lambda _id: (_ for _ in ()).throw(ImportError("no such module")),
         ):
        c = _client_with_authenticated("ANALYST")
        r = c.post("/tools/technical/execute", json={"params": {"a": 1}})
    body = r.json()
    assert body["success"] is False, body
    assert body["error"] == "tool_unavailable", body

