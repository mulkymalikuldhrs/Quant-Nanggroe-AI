"""POST /api/brokers/{name}/modify must gate risk-increasing SL moves.

The endpoint previously called ``exchange.modify_position`` directly, so a
TRADER role could widen or remove a protective stop, or raise exposure, with
none of the RiskManager discipline a new entry goes through. These tests drive
the real route function and assert on the HTTP outcome and on whether the
broker's ``modify_position`` was reached.

Risk-reducing edits (tightening a stop, adding one, TP-only) must stay allowed
so the operator can cut risk even during a halt.
"""
from __future__ import annotations

import types

import pytest
from fastapi import HTTPException

from quant_nanggroe.api.routes import brokers as brokers_routes
from quant_nanggroe.types.positions import Position, PositionSide


class _Exchange:
    """Records modify_position calls; never reaches MT5."""

    def __init__(self, positions=None):
        self.positions = positions or []
        self.modify_calls = []

    async def get_positions(self):
        return list(self.positions)

    async def modify_position(self, ticket, stop_loss=None, take_profit=None):
        self.modify_calls.append(
            {"ticket": ticket, "stop_loss": stop_loss, "take_profit": take_profit}
        )
        return {"success": True, "comment": "done"}


class _RiskManager:
    def __init__(self, verdict):
        self.verdict = verdict
        self.calls = []

    def can_modify_position(self, **kw):
        self.calls.append(kw)
        return self.verdict


class _ExecutionManager:
    def __init__(self, risk_manager):
        self._risk_manager = risk_manager

    def get_risk_manager(self):
        return self._risk_manager


class _ExchangeManager:
    def __init__(self, name, exchange):
        self._registrations = {name: types.SimpleNamespace(name=name, exchange=exchange)}

    async def get_positions(self, name=None):
        return await self._registrations[name].exchange.get_positions()


class _App:
    def __init__(self, em, exec_em):
        self.state = types.SimpleNamespace(
            _services={"exchange_manager": em, "execution_manager": exec_em}
        )


class _Request:
    def __init__(self, em, exec_em):
        self.app = _App(em, exec_em)


def _position(side=PositionSide.LONG, stop_loss=1.10, ticket=555):
    return Position(
        symbol="EURUSD",
        side=side,
        quantity=1.0,
        entry_price=1.15,
        current_price=1.16,
        cost_basis=1.15,
        stop_loss=stop_loss,
        ticket=ticket,
    )


@pytest.fixture(autouse=True)
def _allow_any_role(monkeypatch):
    monkeypatch.setattr(
        "quant_nanggroe.security.auth.require_role", lambda *a, **k: None
    )
    # These tests exercise the RiskManager gate, not the separate live-trading
    # switch. The route now checks the switch first for a risk-increasing
    # stop; isolate that boundary so the risk verdict is what is measured.
    monkeypatch.setattr(
        "quant_nanggroe.api.routes.trading.require_live_exposure_enabled",
        lambda *a, **k: None,
    )


def _wire(monkeypatch, exchange, exec_em, name="mt5"):
    em = _ExchangeManager(name, exchange)
    monkeypatch.setattr(brokers_routes, "_get_em", lambda req: em)
    monkeypatch.setattr(brokers_routes, "_get_execution_manager", lambda req: exec_em)
    return em


async def test_widening_a_long_stop_is_vetoed_and_never_reaches_the_broker(monkeypatch):
    """A lower stop on a LONG widens the loss window -> gate must veto it."""
    exchange = _Exchange(positions=[_position(stop_loss=1.10)])
    rm = _RiskManager({"verdict": "VETOED", "reason": "KILL_SWITCH_ACTIVE"})
    _wire(monkeypatch, exchange, _ExecutionManager(rm))

    with pytest.raises(HTTPException) as ei:
        await brokers_routes.modify_position(
            "mt5", {"ticket": 555, "stop_loss": 1.05}, _Request(None, None)
        )

    assert ei.value.status_code == 403
    assert rm.calls and rm.calls[0]["new_stop"] == 1.05
    assert exchange.modify_calls == [], "the broker was reached despite a veto"


async def test_approved_risk_increase_reaches_the_broker(monkeypatch):
    exchange = _Exchange(positions=[_position(stop_loss=1.10)])
    rm = _RiskManager({"verdict": "APPROVED", "reason": "ok"})
    _wire(monkeypatch, exchange, _ExecutionManager(rm))

    await brokers_routes.modify_position(
        "mt5", {"ticket": 555, "stop_loss": 1.08}, _Request(None, None)
    )

    assert rm.calls and rm.calls[0]["new_stop"] == 1.08
    assert exchange.modify_calls[0]["stop_loss"] == 1.08


async def test_tightening_a_long_stop_skips_the_risk_gate(monkeypatch):
    """Raising a LONG stop cuts risk; the risk manager must not be consulted."""
    exchange = _Exchange(positions=[_position(stop_loss=1.10)])
    rm = _RiskManager({"verdict": "VETOED", "reason": "should not be called"})
    _wire(monkeypatch, exchange, _ExecutionManager(rm))

    await brokers_routes.modify_position(
        "mt5", {"ticket": 555, "stop_loss": 1.13}, _Request(None, None)
    )

    assert rm.calls == [], "a risk-reducing tightening was routed through the risk gate"
    assert exchange.modify_calls[0]["stop_loss"] == 1.13


async def test_tp_only_edit_needs_no_position_lookup_or_gate(monkeypatch):
    exchange = _Exchange(positions=[])  # no positions at all
    rm = _RiskManager({"verdict": "VETOED", "reason": "should not be called"})
    _wire(monkeypatch, exchange, _ExecutionManager(rm))

    await brokers_routes.modify_position(
        "mt5", {"ticket": 555, "take_profit": 1.30}, _Request(None, None)
    )

    assert rm.calls == []
    assert exchange.modify_calls[0]["take_profit"] == 1.30


async def test_risk_increase_without_a_risk_manager_fails_closed(monkeypatch):
    exchange = _Exchange(positions=[_position(stop_loss=1.10)])
    _wire(monkeypatch, exchange, _ExecutionManager(None))

    with pytest.raises(HTTPException) as ei:
        await brokers_routes.modify_position(
            "mt5", {"ticket": 555, "stop_loss": 1.05}, _Request(None, None)
        )

    assert ei.value.status_code == 503
    assert exchange.modify_calls == []


async def test_unknown_position_with_an_explicit_stop_is_refused(monkeypatch):
    exchange = _Exchange(positions=[])
    rm = _RiskManager({"verdict": "APPROVED", "reason": "ok"})
    _wire(monkeypatch, exchange, _ExecutionManager(rm))

    with pytest.raises(HTTPException) as ei:
        await brokers_routes.modify_position(
            "mt5", {"ticket": 999, "stop_loss": 1.05}, _Request(None, None)
        )

    assert ei.value.status_code == 409
    assert exchange.modify_calls == []


async def test_widening_a_short_stop_is_gated(monkeypatch):
    exchange = _Exchange(positions=[_position(side=PositionSide.SHORT, stop_loss=1.20)])
    rm = _RiskManager({"verdict": "VETOED", "reason": "DRAWDOWN_BREACH"})
    _wire(monkeypatch, exchange, _ExecutionManager(rm))

    with pytest.raises(HTTPException) as ei:
        await brokers_routes.modify_position(
            "mt5", {"ticket": 555, "stop_loss": 1.25}, _Request(None, None)
        )

    assert ei.value.status_code == 403
    assert rm.calls[0]["direction"] == "SHORT"
