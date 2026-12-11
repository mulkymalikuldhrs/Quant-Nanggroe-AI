"""Pipeline evolution accepts measured journal closes, never entry fills."""

from quant_nanggroe.engine.agentic.autonomous import _confirmed_journal_close


def _payload(**updates):
    data = {
        "source": "canonical_mt5_journal",
        "trade_id": "deal-1",
        "strategy_name": "ensemble",
        "symbol": "EURUSD",
        "entry_price": 1.1,
        "exit_price": 1.11,
        "volume": 0.1,
        "side": "buy",
        "entry_time": "2026-10-10T10:00:00+00:00",
        "exit_time": "2026-10-10T11:00:00+00:00",
        "pnl": 10.0,
    }
    data.update(updates)
    return data


def test_pipeline_entry_fill_is_not_a_closed_trade():
    assert _confirmed_journal_close(None) is None
    assert _confirmed_journal_close({"exit_price": 0.0}) is None
    assert _confirmed_journal_close(_payload(source="execution_fill")) is None


def test_journal_close_requires_measured_exit_and_pnl():
    assert _confirmed_journal_close(_payload(exit_price=0.0)) is None
    assert _confirmed_journal_close(_payload(exit_time="")) is None
    assert _confirmed_journal_close(_payload(pnl=float("nan"))) is None


def test_measured_canonical_close_can_enter_lifecycle():
    trade = _confirmed_journal_close(_payload())
    assert trade is not None
    assert trade.is_closed()
    assert trade.pnl == 10.0
