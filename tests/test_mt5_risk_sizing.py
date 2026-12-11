"""MT5 sizing must use broker-native loss/margin data and round volume down."""
from types import SimpleNamespace

import pytest

from quant_nanggroe.connectors.mt5_broker import MT5Broker
from quant_nanggroe.engine.risk.checks import RiskCheckGate
from quant_nanggroe.engine.risk.constants import MAX_RISK_PER_TRADE


class FakeMT5:
    ORDER_TYPE_BUY = 0
    ORDER_TYPE_SELL = 1

    def __init__(self, *, equity=10_000.0, margin_free=10_000.0, stop_pnl=-1_000.0):
        self.equity = equity
        self.margin_free = margin_free
        self.stop_pnl = stop_pnl
        self.info = SimpleNamespace(
            trade_contract_size=100_000.0,
            trade_mode=4,
            volume_min=0.01,
            volume_max=100.0,
            volume_step=0.01,
        )

    def symbol_info(self, symbol):
        return self.info

    def symbol_info_tick(self, symbol):
        return SimpleNamespace(bid=1.0850, ask=1.0852, last=1.0851, volume=10)

    def account_info(self):
        return SimpleNamespace(equity=self.equity, balance=self.equity, margin_free=self.margin_free)

    def order_calc_profit(self, order_type, symbol, volume, price_open, price_close):
        return self.stop_pnl * volume

    def order_calc_margin(self, order_type, symbol, volume, price):
        return volume * 1_000.0


def make_broker(fake_mt5):
    broker = MT5Broker.__new__(MT5Broker)
    broker.connected = True
    broker._mt5 = fake_mt5
    broker.resolve_symbol = lambda symbol: symbol
    return broker


def test_volume_clamp_rounds_down_and_never_increases_risk():
    info = SimpleNamespace(volume_min=0.01, volume_step=0.01, volume_max=1.0)

    assert MT5Broker._clamp_volume(0.015, info) == pytest.approx(0.01)
    assert MT5Broker._clamp_volume(5.0, info) == pytest.approx(1.0)
    with pytest.raises(RuntimeError, match="below broker minimum"):
        MT5Broker._clamp_volume(0.009, info)


def test_volume_clamp_fails_closed_when_symbol_specifications_are_missing():
    with pytest.raises(RuntimeError, match="specifications unavailable"):
        MT5Broker._clamp_volume(0.1, None)


def test_contract_size_and_executable_quote_come_from_live_symbol_info():
    broker = make_broker(FakeMT5())

    assert broker.get_contract_size("EURUSD") == pytest.approx(100_000.0)
    assert broker.get_current_price("EURUSD", "buy") == pytest.approx(1.0852)
    assert broker.get_current_price("EURUSD", "sell") == pytest.approx(1.0850)


def test_position_size_uses_account_currency_stop_loss_and_broker_volume_step():
    fake = FakeMT5(equity=10_000.0, margin_free=10_000.0, stop_pnl=-1_000.0)
    broker = make_broker(fake)
    risk_pct = min(0.005, float(MAX_RISK_PER_TRADE))
    expected_raw = (10_000.0 * risk_pct) / 1_000.0
    expected = int(expected_raw / 0.01) * 0.01

    volume = broker.calculate_position_size(
        "EURUSD", "buy", 1.0852, 1.0800, risk_pct
    )

    assert volume == pytest.approx(expected)
    assert volume <= expected_raw + 1e-10


def test_position_size_rejects_risk_budget_below_minimum_volume():
    broker = make_broker(FakeMT5(equity=1_000.0, stop_pnl=-1_000.0))

    with pytest.raises(RuntimeError, match="below broker minimum"):
        broker.calculate_position_size(
            "EURUSD", "buy", 1.0852, 1.0800, 0.001
        )


def test_position_size_reduces_volume_to_available_margin():
    broker = make_broker(FakeMT5(equity=10_000.0, margin_free=30.0, stop_pnl=-1_000.0))
    risk_pct = min(0.005, float(MAX_RISK_PER_TRADE))

    volume = broker.calculate_position_size(
        "EURUSD", "buy", 1.0852, 1.0800, risk_pct
    )

    assert volume == pytest.approx(0.03)


def test_position_size_rejects_invalid_stop_direction_and_unavailable_pnl():
    broker = make_broker(FakeMT5())

    with pytest.raises(ValueError, match="BUY stop loss"):
        broker.calculate_position_size("EURUSD", "buy", 1.0852, 1.0900, 0.005)

    broker._mt5.stop_pnl = None
    with pytest.raises(RuntimeError, match="could not calculate one-lot loss"):
        broker.calculate_position_size("EURUSD", "buy", 1.0852, 1.0800, 0.005)


def test_risk_gate_uses_symbol_specific_contract_size():
    gate = RiskCheckGate()

    gold = gate.evaluate(
        symbol="XAUUSD",
        direction="BUY",
        lot_size=0.1,
        entry=2_000.0,
        stop_loss=1_990.0,
        account_balance=10_000.0,
        contract_size=100.0,
    )
    unit_contract = gate.evaluate(
        symbol="BTCUSD",
        direction="BUY",
        lot_size=0.1,
        entry=2_000.0,
        stop_loss=1_990.0,
        account_balance=10_000.0,
        contract_size=1.0,
    )

    assert gold["proposed_risk_pct"] == pytest.approx(200.0)
    assert unit_contract["proposed_risk_pct"] == pytest.approx(2.0)
