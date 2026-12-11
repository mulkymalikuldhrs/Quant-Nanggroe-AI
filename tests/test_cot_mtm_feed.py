"""Open-position MTM must reach the kill switch every cycle.

Defect pinned: ``RiskManager.update_mtm`` existed but had no production
caller. The kill switch was fed only by ``update_pnl`` at trade close, so an
open position bleeding during a live move never moved equity/drawdown until
the loss was realized. The COT guard — the once-per-cycle broker-truth
position read on BOTH entry points — now feeds it.

The controls assert the opposite direction too: a flat book feeds a real 0.0
(not "unknown"), and an unreadable/non-finite profit is NOT fed as a clean
number.
"""
from __future__ import annotations

import types

import pytest

from quant_nanggroe.engine.persistence import MemoryBackend
from quant_nanggroe.engine.risk.cot_position_guard import scan_and_close_conflicts
from quant_nanggroe.engine.risk.kill_switch import KillSwitchLevel
from quant_nanggroe.engine.risk.manager import RiskManager


@pytest.fixture(autouse=True)
def isolated_state(tmp_path, monkeypatch):
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(tmp_path / "ks.json"))
    monkeypatch.setenv("PERSISTENCE_BACKEND", "memory")


class _Mt5:
    def __init__(self, positions):
        self.positions = positions

    def positions_get(self):
        if isinstance(self.positions, Exception):
            raise self.positions
        return self.positions


class _Em:
    def __init__(self, positions, risk_manager=None):
        self._mt5 = _Mt5(positions)
        self._risk_manager = risk_manager

    def get_mt5_connector(self):
        return self._mt5


def _pos(profit, symbol="UNMAPPED"):
    return types.SimpleNamespace(
        symbol=symbol, type=0, profit=profit, volume=0.1, ticket=1,
    )


class _Recorder:
    def __init__(self):
        self.calls: list[float] = []

    def update_mtm(self, value):
        self.calls.append(value)


def test_the_cycle_feeds_net_open_pnl_to_the_risk_manager():
    rm = _Recorder()
    scan_and_close_conflicts(_Em([_pos(10.0), _pos(-35.0)], rm))

    assert rm.calls == [-25.0]


def test_a_flat_book_feeds_a_real_zero():
    rm = _Recorder()
    scan_and_close_conflicts(_Em([], rm))

    assert rm.calls == [0.0], "flat is measured, not unknown"


def test_a_non_finite_profit_is_not_fed_as_a_clean_number():
    rm = _Recorder()
    scan_and_close_conflicts(_Em([_pos(float("inf"))], rm))

    assert rm.calls == []


def test_an_unreadable_profit_is_not_fed(monkeypatch):
    class _Bad:
        symbol = "UNMAPPED"
        type = 0
        volume = 0.1
        ticket = 1
        profit = "not-a-number"

    rm = _Recorder()
    scan_and_close_conflicts(_Em([_Bad()], rm))

    assert rm.calls == []


def test_unrealized_only_loss_trips_the_kill_switch_without_update_pnl():
    """The end-to-end control: a 2 % OPEN loss halts new risk."""
    rm = RiskManager(initial_equity=10_000.0, persistence=MemoryBackend())
    rm.state.peak_equity = 10_000.0
    rm.state.current_equity = 10_000.0
    rm.state.daily_pnl = 0.0
    rm.state.weekly_pnl = 0.0

    scan_and_close_conflicts(_Em([_pos(-200.0)], rm))

    assert rm.state.unrealized_pnl == -200.0
    assert rm.kill_switch.current_level is KillSwitchLevel.LEVEL_1
    assert rm.state.daily_pnl == 0.0, "no realized P&L was booked in this test"
