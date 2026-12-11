"""POST /api/brokers/{name}/order must reach the enforced execution path.

The handler called `em.execute_order(order)` on the object returned by
`_get_em`, which is an `ExchangeManager`. `execute_order` lives on
`ExecutionManager`. So the call raised AttributeError, the handler's
`except Exception` turned it into HTTP 502 "MT5 order failed", and the 403
veto branch immediately below was unreachable.

Two distinct failures, both of them a protection that read as present:
  - the error text blamed the broker for a program bug
  - a caller could never receive the constitutional 403 that says the kill
    switch or RiskManager stopped the order

These tests drive the real route function and assert on the HTTP outcome.
"""
import pytest
from fastapi import HTTPException

from quant_nanggroe.api.routes import brokers as brokers_routes


class _Exchange:
    def __init__(self, login):
        self.login = login


class _Registration:
    def __init__(self, name, login=111):
        self.name = name
        self.exchange = _Exchange(login)
        self.connected = True


class _RecordingExecutionManager:
    """Stands in for the wired ExecutionManager."""

    def __init__(self, fill=None):
        self._fill = fill
        self.calls = []
        self._brokers = {}
        # The route rejects an unregistered account with 404 before it does
        # anything else, so the stand-in must present a registration whose
        # exchange reports a positive login.
        self._registrations = {"mt5": _Registration("mt5")}

    def get_broker(self, name):
        return self._brokers.get(name)

    def add_broker(self, broker, primary=False):
        self._brokers[broker.name] = broker

    async def execute_order(self, order):
        self.calls.append(order)
        return self._fill


class _App:
    def __init__(self, em):
        self.state = type("S", (), {})()
        self.state._services = {"execution_manager": em}


class _Request:
    def __init__(self, em):
        self.app = _App(em)


def _payload(**over):
    base = {"symbol": "AAPL", "side": "buy", "order_type": "market",
            "quantity": 1, "price": 100.0}
    base.update(over)
    return base


@pytest.fixture(autouse=True)
def _allow_any_role(monkeypatch):
    """The role gate is covered elsewhere; this file is about routing."""
    monkeypatch.setattr(
        "quant_nanggroe.security.auth.require_role", lambda *a, **k: None
    )


@pytest.fixture(autouse=True)
def _isolate_kill_switch(monkeypatch, tmp_path):
    """Never let the live level_3 halt leak into these tests."""
    state = tmp_path / "ks_state.json"
    state.write_text('{"status": "inactive", "current_level": "none"}', encoding="utf-8")
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(state))


async def test_order_route_reaches_the_execution_manager(monkeypatch):
    """The route must hand the order to a real execution pipeline."""
    em = _RecordingExecutionManager(fill={"id": "fill-1", "status": "filled"})
    monkeypatch.setattr(brokers_routes, "_get_em", lambda req: em)
    monkeypatch.setattr(brokers_routes, "_get_execution_manager", lambda req: em)

    await brokers_routes.place_order("mt5", _payload(), _Request(em))

    assert len(em.calls) == 1, (
        "the order never reached the execution manager -- the route called a "
        "method the object does not have, so every order 502'd"
    )


async def test_an_order_the_risk_pipeline_vetoes_returns_403(monkeypatch):
    """execute_order returns None on a veto; that must be a 403, not a 502."""
    em = _RecordingExecutionManager(fill=None)
    monkeypatch.setattr(brokers_routes, "_get_em", lambda req: em)
    monkeypatch.setattr(brokers_routes, "_get_execution_manager", lambda req: em)

    with pytest.raises(HTTPException) as exc:
        await brokers_routes.place_order("mt5", _payload(), _Request(em))

    assert exc.value.status_code == 403, (
        "a vetoed order must report 403 so the caller can tell a "
        f"constitutional refusal from a broker fault; got {exc.value.status_code}"
    )
    assert len(em.calls) == 1, "the veto must come from the pipeline, not from a crash"


async def test_a_programming_error_does_not_report_as_a_broker_fault(monkeypatch):
    """The defect presented as a broker outage. It must not do that again."""

    class _Broken:
        async def execute_order(self, order):
            raise AttributeError("'ExchangeManager' object has no attribute 'execute_order'")

    broken = _Broken()
    broken._registrations = {"mt5": _Registration("mt5")}
    broken._brokers = {}
    broken.get_broker = lambda name: broken._brokers.get(name)
    broken.add_broker = lambda broker, primary=False: broken._brokers.__setitem__(broker.name, broker)
    monkeypatch.setattr(brokers_routes, "_get_em", lambda req: broken)
    monkeypatch.setattr(brokers_routes, "_get_execution_manager", lambda req: broken)

    with pytest.raises(HTTPException) as exc:
        await brokers_routes.place_order("mt5", _payload(), _Request(None))

    assert exc.value.status_code == 500, (
        "an AttributeError is a program defect and must surface as 500, not "
        f"be laundered into a 502 'broker failed' (got {exc.value.status_code})"
    )
    # The 500 detail MAY name the method -- that is what makes it debuggable.
    # What it must not do is blame the broker.
    assert "MT5 order failed" not in exc.value.detail, (
        "the detail must not blame the broker for a defect in this process; "
        f"got {exc.value.detail!r}"
    )


async def test_market_order_without_price_reaches_the_manager_for_quote(monkeypatch):
    """A MARKET order delegates quote resolution; it is not a 400 here.

    The route cannot quote a symbol, and the manager must resolve the quote
    before any guard measures notional. Refusing it at the route would keep
    the order from ever reaching that measurement.
    """
    em = _RecordingExecutionManager(fill={"id": "fill-1", "status": "filled"})
    monkeypatch.setattr(brokers_routes, "_get_em", lambda req: em)
    monkeypatch.setattr(brokers_routes, "_get_execution_manager", lambda req: em)

    await brokers_routes.place_order("mt5", _payload(price=None), _Request(em))

    assert len(em.calls) == 1
    assert em.calls[0].price is None, "quote resolution belongs to the manager"
    assert em.calls[0].account_login == 111


async def test_a_priced_non_market_order_without_price_is_refused(monkeypatch):
    """LIMIT/STOP cannot be submitted without their trigger price."""
    em = _RecordingExecutionManager(fill={"id": "fill-1", "status": "filled"})
    monkeypatch.setattr(brokers_routes, "_get_em", lambda req: em)
    monkeypatch.setattr(brokers_routes, "_get_execution_manager", lambda req: em)

    with pytest.raises(HTTPException) as exc:
        await brokers_routes.place_order(
            "mt5", _payload(price=None, type="limit"), _Request(em)
        )

    assert exc.value.status_code == 400
    assert em.calls == [], "an unmeasurable order must never be submitted"


async def test_unverified_account_identity_is_refused(monkeypatch):
    """An account label without a broker login must not reach the manager."""
    em = _RecordingExecutionManager(fill={"id": "fill-1", "status": "filled"})
    em._registrations["mt5"] = _Registration("mt5", login=0)
    monkeypatch.setattr(brokers_routes, "_get_em", lambda req: em)
    monkeypatch.setattr(brokers_routes, "_get_execution_manager", lambda req: em)

    with pytest.raises(HTTPException) as exc:
        await brokers_routes.place_order("mt5", _payload(), _Request(em))

    assert exc.value.status_code == 409
    assert em.calls == [], "an unidentified order must never be submitted"

async def test_the_route_does_not_use_the_exchange_manager(monkeypatch):
    """The defect itself:  has no .

    The other tests stub , so they would still pass if
    the route called  again. This one makes the two resolvers return
    DIFFERENT objects with different capabilities, so only correct routing can
    succeed.
    """
    class _ExchangeManagerLookalike:
        # Exactly the shape of the real ExchangeManager: registrations, and
        # NO execute_order.
        _registrations = {"mt5": _Registration("mt5")}
        _brokers = {}

    execution = _RecordingExecutionManager(fill={"id": "fill-1"})
    lookalike = _ExchangeManagerLookalike()

    monkeypatch.setattr(brokers_routes, "_get_em", lambda req: lookalike)
    monkeypatch.setattr(
        brokers_routes, "_get_execution_manager", lambda req: execution
    )

    result = await brokers_routes.place_order("mt5", _payload(), _Request(None))

    assert result == {"id": "fill-1"}, (
        "the order did not complete -- the route resolved the ExchangeManager, "
        "which has no execute_order, instead of the ExecutionManager"
    )
    assert len(execution.calls) == 1
