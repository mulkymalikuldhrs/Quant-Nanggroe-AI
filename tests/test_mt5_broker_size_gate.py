"""Negative controls for the MT5 connector's terminal size gate.

``MT5Broker.place_order`` is a public boundary: any caller can construct one.
These tests drive it against an in-memory terminal double and prove that an
opening order reaches the real ``send_order_request`` -> ``_gate_size`` ->
``RiskManager.check_trade`` path, that a veto stops ``order_send``, and that a
risk-reducing order still bypasses the opening-size gate.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from quant_nanggroe.connectors.mt5_broker import MT5Broker


class _Switch:
    def can_trade(self) -> bool:
        return True

    def can_hold_positions(self) -> bool:
        return True


class _FakeMT5:
    TRADE_ACTION_DEAL = 0
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1
    ORDER_TIME_GTC = 0
    ORDER_FILLING_FOK = 0
    ORDER_FILLING_IOC = 1
    ORDER_FILLING_RETURN = 2
    TRADE_RETCODE_DONE = 10009

    def __init__(self) -> None:
        self.sent: list[dict] = []
        self.positions: list = []
        self._account = SimpleNamespace(
            login=5000001,
            server="MetaQuotes-Demo",
            trade_mode=0,  # ACCOUNT_TRADE_MODE_DEMO
            balance=1000.0,
            equity=1000.0,
            margin_free=1000.0,
        )
        self._symbol = SimpleNamespace(
            name="EURUSD",
            trade_mode=4,
            filling_mode=1,
            trade_contract_size=100000.0,
            volume_min=0.01,
            volume_max=500.0,
            volume_step=0.01,
        )

    def account_info(self):
        return self._account

    def symbol_info(self, _symbol):
        return self._symbol

    def symbol_info_tick(self, _symbol):
        return SimpleNamespace(ask=1.09, bid=1.08)

    def symbol_select(self, _symbol, _enable):
        return True

    def positions_get(self):
        return list(self.positions)

    def order_send(self, request):
        self.sent.append(dict(request))
        return SimpleNamespace(retcode=self.TRADE_RETCODE_DONE, order=42)


@pytest.fixture()
def broker() -> MT5Broker:
    b = MT5Broker(login=5000001, server="MetaQuotes-Demo")
    b._mt5 = _FakeMT5()
    b.connected = True
    b._available_symbols = {"eurusd": ("EURUSD", 4)}
    b.kill_switch = _Switch()
    return b


@pytest.fixture()
def open_transport_gates(monkeypatch):
    monkeypatch.setattr(
        "quant_nanggroe.connectors.mt5_broker.configure_kill_switch_file",
        lambda *a, **k: None,
        raising=False,
    )
    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.order_gateway.enforce_permission_gate",
        lambda *a, **k: None,
    )
    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.order_gateway._gate_admission",
        lambda *a, **k: None,
    )
    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.order_gateway._gate_kill_switch",
        lambda *a, **k: None,
    )
    monkeypatch.setattr(
        "quant_nanggroe.engine.execution.order_gateway._resolve_kill_switch",
        lambda *a, **k: _Switch(),
    )
    # `_gate_size(None, ...)` resolves the sanctioned ExecutionManager's
    # per-account RiskManager instead of building a fresh book. That wiring
    # has its own coverage; here it must hand back the same RiskManager class
    # these tests monkeypatch.
    from quant_nanggroe.engine.execution import builder as builder_mod
    from quant_nanggroe.engine.risk.manager import RiskManager

    class _ExecutionManager:
        def get_risk_manager_for(self, _login):
            return RiskManager(account="test")

    monkeypatch.setattr(
        builder_mod, "get_execution_manager_if_built", lambda: _ExecutionManager()
    )


class _Order:
    def __init__(self, *, reduce_only: bool = False, side: str = "buy"):
        self.symbol = "EURUSD"
        self.side = side
        self.quantity = 0.01
        self.order_type = "market"
        self.price = 1.09
        self.stop_loss = 1.08
        self.take_profit = None
        self.strategy = "test_strategy"
        self.metadata = {"reduce_only": True} if reduce_only else {}


def test_size_veto_stops_order_send(broker, open_transport_gates, monkeypatch):
    from quant_nanggroe.engine.execution.order_gateway import OrderGatewayRefused
    from quant_nanggroe.engine.risk.manager import RiskManager

    monkeypatch.setattr(
        "quant_nanggroe.engine.risk.trading_permission.enforce_trading_permission",
        lambda *a, **k: None,
    )
    monkeypatch.setattr(
        RiskManager,
        "check_trade",
        lambda *a, **k: {"verdict": "VETOED", "reason": "TEST_OVERSIZE"},
    )
    with pytest.raises(OrderGatewayRefused) as exc:
        broker.place_order(_Order())
    assert "RISK_VETOED" in str(exc.value)
    assert "TEST_OVERSIZE" in str(exc.value)
    assert broker._mt5.sent == []


def test_reduce_only_skips_the_size_gate(broker, open_transport_gates, monkeypatch):
    from quant_nanggroe.engine.risk.manager import RiskManager

    monkeypatch.setattr(
        "quant_nanggroe.engine.risk.trading_permission.enforce_trading_permission",
        lambda *a, **k: None,
    )

    def _must_not_run(*args, **kwargs):
        raise AssertionError("size gate ran for a risk-reducing order")

    monkeypatch.setattr(RiskManager, "check_trade", _must_not_run)
    broker._mt5.positions = [
        SimpleNamespace(
            ticket=1,
            symbol="EURUSD",
            type=0,
            volume=0.01,
            sl=0.0,
            price_open=1.09,
            price_current=1.09,
            profit=0.0,
        )
    ]
    ticket = broker.place_order(_Order(reduce_only=True, side="sell"))
    assert ticket == "42"
    assert len(broker._mt5.sent) == 1
