"""The live-cycle session/R:R exit wiring.

Step 1.2c sits inside the running candle cycle, so a bug here fires unattended,
every cycle, against a real position. The three properties pinned below are the
ones where being wrong costs money:

1. **The close side is the opposite of the position, always.** Deriving it from
   the sign of `rr` is a real defect, not a style choice: `realised_rr`
   normalises direction, so a short that moved 2R in its favour also reports
   `rr == +2.0`. Reading that as "sell" closes nothing and opens a long —
   turning an exit into fresh exposure.

2. **An unreachable broker is unknown, not flat.** Returning `[]` would let the
   cycle continue as though there were no position, and it would look identical
   to a genuinely flat account.

3. **Time outranks R:R.** A position up 3:1 at 20:55 and one down 2:1 are both
   unmanageable past the daily close, so both close.
"""

from __future__ import annotations

import types
from datetime import datetime, timezone

import pytest

import quant_nanggroe.utils.market_calendar as market_calendar
from quant_nanggroe.engine.agentic.autonomous import (
    AutonomousPipeline,
    _decision_side,
    _exit_priority,
)

WEDNESDAY_NOON = datetime(2026, 10, 7, 14, 0, tzinfo=timezone.utc)
TUESDAY_NEAR_CLOSE = datetime(2026, 10, 6, 20, 45, tzinfo=timezone.utc)


class _Position:
    def __init__(self, *, kind=0, entry=1.1000, current=1.1000, sl=1.0950,
                 symbol="EURUSD.vx", volume=0.5):
        self.ticket = 1
        self.symbol = symbol
        self.type = kind              # 0 = BUY, 1 = SELL
        self.price_open = entry
        self.price_current = current
        self.sl = sl
        self.volume = volume


class _Broker:
    def __init__(self, positions):
        self._positions = positions

    def positions_get(self):
        return self._positions


def _pipeline(broker):
    pipe = AutonomousPipeline.__new__(AutonomousPipeline)
    pipe._em = types.SimpleNamespace(get_mt5_connector=lambda: broker)
    return pipe


@pytest.fixture
def wednesday(monkeypatch):
    monkeypatch.setattr(market_calendar, "_resolve_now", lambda now=None: WEDNESDAY_NOON)


@pytest.fixture
def near_close(monkeypatch):
    monkeypatch.setattr(market_calendar, "_resolve_now", lambda now=None: TUESDAY_NEAR_CLOSE)


# ── The close side ──────────────────────────────────────────────────────────

class TestDecisionSide:
    def test_a_long_is_closed_with_a_sell(self):
        assert _decision_side(object(), "buy") == "sell"

    def test_a_short_is_closed_with_a_buy(self):
        """The defect this test exists for.

        A short that fell 2R in its favour reports rr == +2.0. Anything that
        infers "sell" from that sign closes nothing and opens a long.
        """
        assert _decision_side(object(), "sell") == "buy"

    def test_the_decision_itself_does_not_change_the_side(self):
        """The side depends on the position, never on the decision's payload."""
        class _D:
            action = "close_all"
            rr = 2.0
        assert _decision_side(_D(), "sell") == "buy"
        assert _decision_side(_D(), "buy") == "sell"


class TestExitPriority:
    def test_close_all_outranks_close_partial(self):
        class _D:
            def __init__(self, a): self.action = a
        assert _exit_priority(_D("close_all")) > _exit_priority(_D("close_partial"))

    def test_doing_nothing_ranks_last(self):
        class _D:
            action = "none"
        assert _exit_priority(_D()) == 0


# ── Broker truth ────────────────────────────────────────────────────────────

class TestBrokerTruth:
    def test_an_unreachable_broker_is_unknown_not_flat(self):
        """None, never [].

        An empty list reads as "flat", so the cycle would carry on managing a
        position it can no longer see.
        """
        assert _pipeline(None)._evaluate_open_position_exits("EURUSD", 1.1) is None


class TestSuffixMatching:
    def test_a_broker_suffixed_symbol_is_matched_by_its_bare_pair(self, wednesday):
        pipe = _pipeline(_Broker([_Position(current=1.1125)]))
        assert pipe._evaluate_open_position_exits("EURUSD", 1.1125) is not None

    def test_a_pair_not_on_the_book_matches_nothing(self, wednesday):
        pipe = _pipeline(_Broker([_Position(symbol="GBPUSD.vx")]))
        assert pipe._evaluate_open_position_exits("EURUSD", 1.1125) is None


# ── The R:R trigger ─────────────────────────────────────────────────────────

class TestRatioTrigger:
    def test_a_winning_long_banks_at_the_minimum_ratio(self, wednesday):
        # entry 1.1000, stop 1.0950 => risk 0.0050; price 1.1100 => reward 0.0100 = 2R.
        pipe = _pipeline(_Broker([_Position(current=1.1100)]))
        decision, side, reason = pipe._evaluate_open_position_exits("EURUSD", 1.1100)
        assert decision.action == "close_partial"
        assert decision.rr == pytest.approx(2.0)
        assert _decision_side(decision, side) == "sell"
        assert "EURUSD" in reason

    def test_a_losing_long_is_left_alone(self, wednesday):
        pipe = _pipeline(_Broker([_Position(current=1.1025)]))
        assert pipe._evaluate_open_position_exits("EURUSD", 1.1025) is None

    def test_a_winning_short_closes_with_a_buy(self, wednesday):
        # Short from 1.1000 with a 1.1050 stop: risk 0.0050; down to 1.0900 = 2R.
        pipe = _pipeline(_Broker([_Position(kind=1, current=1.0900, sl=1.1050)]))
        decision, side, _ = pipe._evaluate_open_position_exits("EURUSD", 1.0900)
        assert decision.action == "close_partial"
        assert decision.rr == pytest.approx(2.0)
        assert _decision_side(decision, side) == "buy", "a short must close with a buy"


class TestTimeOutranksRatio:
    def test_a_losing_long_closes_near_the_daily_close(self, near_close):
        """Under 1:1 on a ratio, but unmanageable past 21:00 UTC.

        This is the case the R:R rule alone would miss, and the one that
        matters at rollover.
        """
        pipe = _pipeline(_Broker([_Position(current=1.1025)]))
        decision, side, _ = pipe._evaluate_open_position_exits("EURUSD", 1.1025)
        assert decision.action == "close_all"
        assert decision.session_state == "closing_soon"
        assert _decision_side(decision, side) == "sell"