"""The size gate must measure the existing book, not only the new order."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from quant_nanggroe.engine.execution import order_gateway
from quant_nanggroe.engine.execution.order_gateway import OrderGatewayRefused
from quant_nanggroe.engine.risk.checks import RiskCheckGate, _normalize_positions


def _position(**overrides):
    data = {
        "symbol": "EURUSD",
        "quantity": 10.0,
        "entry_price": 1.09,
        "current_price": 1.10,
        "market_value": 1_100_000.0,
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def test_existing_book_blocks_a_small_new_order() -> None:
    gate = RiskCheckGate()
    result = gate.evaluate(
        symbol="EURUSD",
        direction="BUY",
        lot_size=0.01,
        entry=1.10,
        stop_loss=1.08,
        account_balance=100_000.0,
        positions=[_position()],
    )

    assert result["approved"] is False
    assert any("leverage" in reason.lower() for reason in result["reasons"])


def test_unmeasured_contract_size_blocks_instead_of_reading_zero() -> None:
    normalized = _normalize_positions([_position(market_value=None, contract_size=None)])

    assert normalized["EURUSD"]["notional"] == float("inf")

    gate = RiskCheckGate()
    result = gate.evaluate(
        symbol="EURUSD",
        direction="BUY",
        lot_size=0.01,
        entry=1.10,
        stop_loss=1.08,
        account_balance=100_000.0,
        positions=[_position(market_value=None, contract_size=None)],
    )

    assert result["approved"] is False


def test_gateway_reads_broker_book_before_sizing(monkeypatch) -> None:
    captured: dict = {}

    class _Risk:
        def check_trade(self, **kwargs):
            captured.update(kwargs)
            return {"verdict": "APPROVED"}

    class _Broker:
        def get_positions(self):
            return [_position()]

        def order_send(self, request):
            return {"retcode": 10009}

    monkeypatch.setattr(order_gateway, "_gate_kill_switch", lambda *a, **k: None)
    monkeypatch.setattr(order_gateway, "_gate_permission", lambda *a, **k: None)

    order_gateway.send_order_request(
        _Broker(),
        {"symbol": "EURUSD", "volume": 0.01, "type": 0},
        direction="BUY",
        entry=1.10,
        stop_loss=1.08,
        account_balance=100_000.0,
        contract_size=100_000.0,
        risk_manager=_Risk(),
        account_login=1,
    )

    assert captured["positions"]
    assert captured["positions"][0].symbol == "EURUSD"


def test_unreadable_book_refuses_opening_order(monkeypatch) -> None:
    class _Broker:
        def get_positions(self):
            raise RuntimeError("terminal detached")

        def order_send(self, request):
            raise AssertionError("must not send")

    monkeypatch.setattr(order_gateway, "_gate_kill_switch", lambda *a, **k: None)
    monkeypatch.setattr(order_gateway, "_gate_permission", lambda *a, **k: None)

    with pytest.raises(OrderGatewayRefused, match="POSITION_BOOK_UNREADABLE"):
        order_gateway.send_order_request(
            _Broker(),
            {"symbol": "EURUSD", "volume": 0.01, "type": 0},
            direction="BUY",
            entry=1.10,
            stop_loss=1.08,
            account_balance=100_000.0,
            contract_size=100_000.0,
            risk_manager=object(),
            account_login=1,
        )
