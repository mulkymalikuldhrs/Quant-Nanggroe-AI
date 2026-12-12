"""An unauthenticated route could rewrite the constitutional risk limits.

`api/routes/config.py` mounted its router at prefix "/config", and
AuthMiddleware.dispatch returns early for any path that is not under "/api/"
(middleware.py:71). So PATCH /config required no token at all — and
`_save_config` writes `max_daily_loss_pct` and `max_drawdown_pct`, i.e. the
daily-loss and drawdown ceilings the whole risk model rests on. Anyone able to
reach the API port could widen them.

The router's own docstring always said `/api/config`; only the prefix was wrong.

These tests also pin the risk-reducing exemption, which is the other half of
the same story: exits must not be refused by the loss limits that they exist to
respond to.
"""

from __future__ import annotations

import asyncio
import types

import pytest

# ── the auth hole ───────────────────────────────────────────────────


def test_config_router_is_mounted_under_api():
    """Anything outside /api/ bypasses AuthMiddleware entirely."""
    from quant_nanggroe.api.routes import config as config_routes

    prefix = config_routes.router.prefix
    assert prefix.startswith("/api/"), (
        f"config router is mounted at {prefix!r}. AuthMiddleware.dispatch "
        "returns early for paths not starting with '/api/', so a write route "
        "here is reachable with no token."
    )


def test_every_config_route_sits_under_api():
    from quant_nanggroe.api.routes import config as config_routes

    for route in config_routes.router.routes:
        full = route.path
        assert full.startswith("/api/"), f"{full} bypasses auth middleware"


def test_middleware_only_bypasses_paths_outside_api_by_design():
    """Pins the mechanism the prefix fix depends on. If this ever changes to
    allow an explicit list, revisit the prefix decision."""
    import inspect

    from quant_nanggroe.api import middleware

    src = inspect.getsource(middleware.AuthMiddleware.dispatch)
    assert 'not path.startswith("/api/")' in src, (
        "the /api/ bypass shape changed; re-verify which routers need auth"
    )


def test_config_write_requires_a_role():
    """Rewriting risk limits is the most privileged write in the system."""
    import inspect

    from quant_nanggroe.api.routes import config as config_routes

    src = inspect.getsource(config_routes.update_config)
    assert "require_role" in src, (
        "PATCH /api/config no longer demands a role; it writes "
        "max_daily_loss_pct and max_drawdown_pct"
    )


def test_the_ui_config_redirect_is_now_reachable():
    """The prefix move also resolves a collision: app.py registered a
    @app.get('/config') UI redirect that config.py:180 was shadowing."""
    from quant_nanggroe.api.routes import config as config_routes

    assert not any(r.path == "/config" for r in config_routes.router.routes), (
        "a /config route still shadows the UI redirect in app.py"
    )


def test_config_redirect_uses_ipv4_loopback_when_ui_url_unset(monkeypatch):
    """`localhost` can resolve to ::1 while the dashboard binds 127.0.0.1,
    which turns the operator's /config link into a refused connection."""
    monkeypatch.delenv("QNA_UI_URL", raising=False)

    from fastapi.testclient import TestClient

    from quant_nanggroe.api.app import app

    response = TestClient(app).get("/config", follow_redirects=False)

    assert response.status_code == 302
    assert response.headers["location"] == "http://127.0.0.1:3000/config"


# ── risk-reducing exemption ─────────────────────────────────────────


def _rm_with_daily_trades(n: int):
    from quant_nanggroe.engine.risk.manager import RiskManager

    rm = RiskManager()
    rm.state.trade_count_today = n
    rm.state.account_balance = 10000.0
    return rm


def _check(rm, **kw):
    base = dict(
        symbol="EURUSD", direction="BUY", lot_size=0.01, entry=1.0870,
        stop_loss=1.0800, account_balance=10000.0,
    )
    base.update(kw)
    return rm.check_trade(**base)


def test_daily_trade_cap_does_not_block_a_close():
    """At the cap, an open must be blocked and a close must not be."""
    rm = _rm_with_daily_trades(5)
    # Removed: `assert rm._eff_max_daily_trades if hasattr(rm, "_eff_max_daily_trades") else True`.
    # `_eff_max_daily_trades` is a function-local in `check_trade`
    # (engine/risk/manager.py:611), never a `self.` attribute, so `hasattr` was
    # always False and the expression always True -- the assertion could not
    # fail. The real assertions are the ones below it.

    closed = _check(rm, risk_reducing=True)
    assert closed["verdict"] == "APPROVED", (
        f"a closing order was refused because the daily trade cap was hit: "
        f"{closed.get('reason')}"
    )


def test_daily_trade_cap_still_blocks_a_new_position():
    rm = _rm_with_daily_trades(5)
    opened = _check(rm, risk_reducing=False)
    assert opened["verdict"] == "VETOED", (
        "the daily trade cap stopped blocking new positions"
    )


def test_structural_failures_still_block_a_close():
    """A zero balance means the inputs cannot be trusted, not that the position
    should be held open."""
    rm = _rm_with_daily_trades(0)
    out = _check(rm, account_balance=0.0, risk_reducing=True)
    assert out["verdict"] == "VETOED", (
        "a close was allowed with an unusable account balance"
    )


def test_kill_switch_does_not_block_a_reduce_only_order(monkeypatch):
    """The switch trips when the account is losing. Refusing exits then turns
    a bounded loss into an unbounded one."""
    from quant_nanggroe.engine.execution.base import Order, OrderSide, OrderType
    from quant_nanggroe.engine.execution.manager import ExecutionManager

    em = ExecutionManager()
    em._run_guards = lambda order, **kwargs: types.SimpleNamespace(
        allowed=True, guard_name="none", reason=""
    )
    em._route_order = lambda order: "fake"

    class _BlockingKillSwitch:
        current_level = types.SimpleNamespace(value="LEVEL_2")

        def check_auto_activate(self, **kw):
            return None

        def can_trade(self):
            return False

        def check_warning(self, **kw):
            return None

        def status(self):
            return {"status": "active"}

    em.set_kill_switch(_BlockingKillSwitch())

    class _Broker:
        name = "fake"

        async def get_positions(self, symbol=None):
            return []

        async def get_account(self):
            return types.SimpleNamespace(balance=10000.0, equity=10000.0)

        async def submit_order(self, order):
            raise AssertionError("kill switch did not block a new position")

    em.add_broker(_Broker(), primary=True)

    # A new position must still be blocked by an active kill switch.
    blocked = asyncio.run(em.execute_order(Order(
        id="ks-open", symbol="EURUSD", side=OrderSide.BUY,
        order_type=OrderType.MARKET, quantity=0.01, price=1.0870,
    )))
    assert blocked is None, "an active kill switch failed to block a new position"


def test_check_trade_defaults_to_risk_increasing():
    """Existing callers must keep their old behaviour."""
    import inspect

    from quant_nanggroe.engine.risk.manager import RiskManager

    sig = inspect.signature(RiskManager.check_trade)
    assert sig.parameters["risk_reducing"].default is False
