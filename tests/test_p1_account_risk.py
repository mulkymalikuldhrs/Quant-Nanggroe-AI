"""P1-08 — the terminal size gate must use the order's OWN account RiskManager.

The defect this pins: ``_gate_size`` resolved the default book via
``build_execution_manager().get_risk_manager()``, and it did so by *building*
the ExecutionManager from inside the order path (MT5 wiring, broker creation,
kill-switch-file configuration as side effects). A request carrying the login
of broker account B was therefore sized against account A's equity/drawdown.

The fix has three parts, each pinned here:

1. ``builder.get_execution_manager_if_built()`` is a pure read; the order path
   never constructs the manager.
2. ``ExecutionManager.get_risk_manager_for(login)`` returns only the manager
   registered for that positive login and never falls back to the default
   (another account's) book.
3. ``_gate_size`` refuses when no authority can be resolved: a positive login
   with no registration, an unbuilt manager, or an opening order with no
   identity at all. No fresh/sentinel ``RiskManager`` is ever built.

No real MT5 session is involved.
"""
from __future__ import annotations

import pytest

from quant_nanggroe.engine.execution import builder
from quant_nanggroe.engine.execution.order_gateway import (
    OrderGatewayRefused,
    _gate_size,
    send_order_request,
)

ACCOUNT = 111
OTHER_ACCOUNT = 222

REQUEST = {"action": 1, "symbol": "EURUSD", "volume": 0.01, "type": 0}
GATE_KWARGS = dict(
    strategy="ensemble",
    direction="BUY",
    entry=1.10,
    stop_loss=1.09,
    take_profit=None,
    account_balance=10_000.0,
)


class _RecordingRiskManager:
    """Records the inputs the size gate asked about; allows by default."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.calls: list[dict] = []

    def check_trade(self, **kwargs):
        self.calls.append(kwargs)
        return {"verdict": "APPROVED", "reason": "", "failed_checkpoints": []}


class _FakeExecutionManager:
    """The narrow surface the gateway is allowed to use."""

    def __init__(self, managers=None, default=None) -> None:
        self._managers = dict(managers or {})
        self._default = default
        self.asked_for: list[int] = []
        self.default_calls = 0

    def get_risk_manager_for(self, account_login: int = 0):
        login = int(account_login or 0)
        self.asked_for.append(login)
        if login <= 0:
            return self._default
        return self._managers.get(login)

    def get_risk_manager(self):
        self.default_calls += 1
        return self._default


@pytest.fixture
def build_calls(monkeypatch):
    """Fail the test if the order path calls ``build_execution_manager``."""
    calls: list[tuple] = []

    def _forbidden(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError(
            "build_execution_manager must never run from the order path"
        )

    monkeypatch.setattr(builder, "build_execution_manager", _forbidden)
    return calls


class _PermissiveKillSwitch:
    def can_trade(self) -> bool:
        return True

    def can_hold_positions(self) -> bool:
        return True


class _RecordingBroker:
    def __init__(self) -> None:
        self.requests: list[dict] = []

    def order_send(self, request):
        self.requests.append(request)
        return type("R", (), {"retcode": 10009, "comment": "Done"})()


def _allow_edge_and_admission(monkeypatch) -> None:
    """Isolate the size gate; the edge/admission gates have their own tests."""
    import quant_nanggroe.engine.execution.order_gateway as gw
    import quant_nanggroe.engine.risk.trading_permission as tp

    monkeypatch.setattr(gw, "_gate_admission", lambda *a, **k: None)
    monkeypatch.setattr(tp, "enforce_trading_permission", lambda *a, **k: None)


def test_registered_account_manager_is_selected(monkeypatch, build_calls):
    """A positive login gates against THAT account's book, not the default."""
    account_rm = _RecordingRiskManager("account")
    default_rm = _RecordingRiskManager("default")
    em = _FakeExecutionManager({ACCOUNT: account_rm}, default=default_rm)
    monkeypatch.setattr(builder, "_em_singleton", em)

    _gate_size(None, REQUEST, account_login=ACCOUNT, **GATE_KWARGS)

    assert len(account_rm.calls) == 1
    assert account_rm.calls[0]["symbol"] == "EURUSD"
    assert default_rm.calls == [], "another account's book was consulted"
    assert em.asked_for == [ACCOUNT]
    assert em.default_calls == 0
    assert build_calls == [], "the order path built an ExecutionManager"


def test_unregistered_positive_login_refuses(monkeypatch, build_calls):
    """No registration for a named account is a refusal, never a fallback."""
    default_rm = _RecordingRiskManager("default")
    em = _FakeExecutionManager({ACCOUNT: _RecordingRiskManager("account")},
                               default=default_rm)
    monkeypatch.setattr(builder, "_em_singleton", em)

    with pytest.raises(
        OrderGatewayRefused, match=rf"RISK_AUTHORITY_MISSING.*{OTHER_ACCOUNT}"
    ):
        _gate_size(None, REQUEST, account_login=OTHER_ACCOUNT, **GATE_KWARGS)

    assert default_rm.calls == [], "unregistered login fell back to the default book"
    assert em.default_calls == 0
    assert build_calls == []


def test_no_built_execution_manager_refuses(monkeypatch, build_calls):
    """No manager was built: refuse, and do NOT build one as a side effect."""
    monkeypatch.setattr(builder, "_em_singleton", None)

    with pytest.raises(OrderGatewayRefused, match="RISK_AUTHORITY_UNAVAILABLE"):
        _gate_size(None, REQUEST, account_login=ACCOUNT, **GATE_KWARGS)

    assert build_calls == [], "the order path constructed an ExecutionManager"


def test_login_zero_refuses_instead_of_default_book(monkeypatch, build_calls):
    """NEGATIVE CONTROL: an unidentified opening order must not use the
    builder's unfunded sentinel RiskManager."""
    default_rm = _RecordingRiskManager("default")
    em = _FakeExecutionManager(default=default_rm)
    monkeypatch.setattr(builder, "_em_singleton", em)

    with pytest.raises(OrderGatewayRefused, match="RISK_AUTHORITY_UNRESOLVED"):
        _gate_size(None, REQUEST, account_login=0, **GATE_KWARGS)

    assert default_rm.calls == [], "login 0 was gated against the default book"
    assert em.default_calls == 0
    assert em.asked_for == []
    assert build_calls == []


def test_injected_risk_manager_wins_without_touching_the_builder(
    monkeypatch, build_calls
):
    """Explicit injection is used as-is, even for a positive login."""
    injected = _RecordingRiskManager("injected")
    default_rm = _RecordingRiskManager("default")
    em = _FakeExecutionManager({ACCOUNT: _RecordingRiskManager("account")},
                               default=default_rm)
    monkeypatch.setattr(builder, "_em_singleton", em)

    _gate_size(injected, REQUEST, account_login=OTHER_ACCOUNT, **GATE_KWARGS)

    assert len(injected.calls) == 1
    assert em.asked_for == []
    assert em.default_calls == 0
    assert build_calls == []


def test_send_order_request_forwards_account_login(monkeypatch, build_calls):
    """The public send path threads the order's login into the size gate."""
    _allow_edge_and_admission(monkeypatch)
    account_rm = _RecordingRiskManager("account")
    default_rm = _RecordingRiskManager("default")
    em = _FakeExecutionManager({ACCOUNT: account_rm}, default=default_rm)
    monkeypatch.setattr(builder, "_em_singleton", em)
    broker = _RecordingBroker()

    send_order_request(
        broker,
        REQUEST,
        strategy="ensemble",
        entry=1.10,
        stop_loss=1.09,
        account_balance=10_000.0,
        kill_switch=_PermissiveKillSwitch(),
        account_login=ACCOUNT,
    )

    assert len(account_rm.calls) == 1
    assert default_rm.calls == []
    assert broker.requests == [REQUEST]
    assert build_calls == []


def test_manager_public_accessor_never_falls_back_for_positive_login():
    """Direct contract of ``ExecutionManager.get_risk_manager_for``."""
    from quant_nanggroe.engine.execution.manager import ExecutionManager

    em = ExecutionManager()
    default_rm = object()
    account_rm = object()
    em.set_risk_manager(default_rm)
    em.register_account_risk_manager(ACCOUNT, account_rm)

    assert em.get_risk_manager_for(ACCOUNT) is account_rm
    assert em.get_risk_manager_for(str(ACCOUNT)) is account_rm
    assert em.get_risk_manager_for(OTHER_ACCOUNT) is None
    assert em.get_risk_manager_for(0) is default_rm
