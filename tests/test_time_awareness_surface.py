"""Time awareness: the market calendar, the exit rules, and the entry gate.

Three things are asserted here, and each one is a property that would be
dangerous to lose:

  1. The calendar FAILS CLOSED. Every state it cannot confidently call "open"
     returns may_open=False. A calendar that guesses "probably fine" on an
     unlisted holiday is worse than no calendar, because it looks like one.

  2. R:R is measured against the position's OWN stop distance. Measuring
     against price makes the number meaningless -- the same 50-pip move is 1:2
     on a 50-pip stop and 1:0.5 on a 100-pip stop.

  3. Closes are NEVER blocked by the calendar. A position that cannot be
     closed when the market shuts becomes an overnight gap, which is strictly
     worse than the exposure the gate was protecting against. Every assertion
     about refusal below is paired with one asserting the close still passes.

There is no test asserting "the gate fires" here without a paired assertion
that the wiring discriminates -- a gate that refuses everything would satisfy
a refusal test perfectly while being an outage.
"""

from datetime import datetime, timezone

import pytest

from quant_nanggroe.engine.risk.exit_manager import (
    ExitAction,
    evaluate_exit,
    realised_rr,
)
from quant_nanggroe.engine.risk.trading_permission import (
    TradingPermissionDenied,
    enforce_session_gate,
)
from quant_nanggroe.utils.market_calendar import session_verdict

# A Wednesday, a Saturday, and a date the table does not cover.
WED_OPEN = datetime(2026, 10, 7, 14, 0, tzinfo=timezone.utc)
SATURDAY = datetime(2026, 10, 3, 14, 0, tzinfo=timezone.utc)
HOLIDAY = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
CLOSE_APPROACHING = datetime(2026, 10, 6, 20, 45, tzinfo=timezone.utc)
UNTABLED_YEAR = datetime(2029, 6, 3, 12, 0, tzinfo=timezone.utc)


# ── The calendar fails closed ────────────────────────────────────────────────

@pytest.mark.parametrize(
    "when,expected",
    [
        (SATURDAY, "weekend"),
        (HOLIDAY, "holiday"),
        (UNTABLED_YEAR, "unknown"),
    ],
)
def test_states_it_cannot_call_open_do_not_permit_opening(when, expected):
    """Anything short of confident "open" refuses new exposure."""
    verdict = session_verdict(when)
    assert verdict.state == expected
    assert verdict.may_open is False


def test_a_weekday_far_from_the_close_does_permit_opening():
    """The control: the calendar is not a blanket refusal."""
    assert session_verdict(WED_OPEN).may_open is True


def test_a_year_with_no_holiday_table_is_not_assumed_to_be_a_trading_day():
    """The direction that must never fail open.

    An unlisted year is the case where the calendar is least able to help and
    most tempted to default to "assume the usual". Assuming the usual means a
    real holiday is treated as a full trading day, with no symptom.
    """
    verdict = session_verdict(UNTABLED_YEAR)
    assert verdict.state == "unknown"
    assert verdict.may_open is False


# ── The entry gate refuses opening, and never refuses a close ────────────────

@pytest.mark.parametrize(
    "when",
    [SATURDAY, HOLIDAY, UNTABLED_YEAR, CLOSE_APPROACHING],
    ids=["weekend", "holiday", "untabled-year", "near-close"],
)
def test_new_risk_is_refused_when_the_venue_is_not_open(when):
    """No new exposure outside an open session -- and it really raises."""
    assert enforce_session_gate(now=when).allowed is False
    with pytest.raises(TradingPermissionDenied):
        enforce_session_gate(now=when).enforce()


@pytest.mark.parametrize(
    "when",
    [SATURDAY, HOLIDAY, UNTABLED_YEAR, CLOSE_APPROACHING],
    ids=["weekend", "holiday", "untabled-year", "near-close"],
)
def test_a_close_is_permitted_in_every_state_that_refuses_an_open(when):
    """The safety property. If this ever fails, positions cannot be exited.

    This is deliberately the same set of instants as the test above. The gate
    is only safe because refusal applies to opening and to nothing else.
    """
    assert enforce_session_gate(risk_reducing=True, now=when).allowed is True


def test_the_gate_admits_an_open_session():
    """Discrimination, not a blanket block."""
    assert enforce_session_gate(now=WED_OPEN).allowed is True


# ── R:R is measured against the stop, not the price ──────────────────────────

def test_the_same_price_move_is_a_different_ratio_under_a_different_stop():
    """The definition `TradingProfile.rr_target` already uses.

    50 pips of gain is 1:1 against a 50-pip stop and 1:2 against a 25-pip
    stop. Measuring against entry price would report one number for both and
    make the take-profit rule meaningless.
    """
    tight = realised_rr(side="buy", entry_price=1.1000,
                        current_price=1.1050, stop_price=1.0950)
    wider = realised_rr(side="buy", entry_price=1.1000,
                        current_price=1.1050, stop_price=1.0900)
    assert tight == pytest.approx(1.0)
    assert wider == pytest.approx(0.5)
    assert tight > wider


def test_a_short_is_measured_in_its_own_direction():
    """A short that moved down by 50 pips has realised 1:1, not -1:1."""
    assert realised_rr(side="sell", entry_price=1.1000,
                       current_price=1.0950, stop_price=1.1050) == pytest.approx(1.0)


def test_an_unmeasurable_ratio_is_none_and_never_zero():
    """None means NOT MEASURED. Zero would claim the trade is flat.

    A position with no stop has no defined risk, so no ratio can be stated
    about it. Reporting 0.0 would say "this is breakeven", which is a claim
    the system has not measured and cannot support.
    """
    assert realised_rr(side="buy", entry_price=1.1000,
                       current_price=1.1125, stop_price=1.1000) is None


def test_an_unmeasured_position_is_never_told_to_close_for_its_ratio():
    """The fail-closed consequence of the rule above."""
    decision = evaluate_exit(
        side="buy", entry_price=1.1000, current_price=1.1125,
        stop_price=1.1000, now=WED_OPEN,
    )
    assert decision.measured is False
    assert decision.act is False
    assert decision.action == ExitAction.NONE


# ── The exit rules discriminate ──────────────────────────────────────────────

def test_a_banked_trade_is_partial_closed_mid_session():
    """R:R at or above the threshold banks it."""
    decision = evaluate_exit(
        side="buy", entry_price=1.1000, current_price=1.1125,
        stop_price=1.0950, now=WED_OPEN,
    )
    assert decision.action == ExitAction.CLOSE_PARTIAL
    assert decision.act is True
    assert decision.rr == pytest.approx(2.5)


def test_a_trade_exactly_at_the_threshold_is_banked():
    """Binary floating point makes this 1.9999999999999556, not 2.0.

    This is the single most obvious case -- a trade that hit its target
    precisely -- and it is precisely the case a bare `rr >= min_rr` declines.
    A log of rounded ratios would never reveal it.
    """
    decision = evaluate_exit(
        side="buy", entry_price=1.1000, current_price=1.1100,
        stop_price=1.0950, now=WED_OPEN,
    )
    assert decision.rr >= 1.9999
    assert decision.action == ExitAction.CLOSE_PARTIAL


def test_a_trade_below_the_threshold_is_left_alone():
    """The control for the two above: the rule discriminates."""
    decision = evaluate_exit(
        side="buy", entry_price=1.1000, current_price=1.1025,
        stop_price=1.0950, now=WED_OPEN,
    )
    assert decision.action == ExitAction.NONE
    assert decision.act is False


@pytest.mark.parametrize(
    "when", [SATURDAY, HOLIDAY, UNTABLED_YEAR],
    ids=["weekend", "holiday", "untabled-year"],
)
def test_a_position_is_closed_out_across_a_boundary_the_venue_will_not_price(when):
    """Time outranks R:R. A losing trade is still closed if the venue shuts.

    Time is evaluated first deliberately: a position that is up 3:1 at 20:55
    and a position that is down 2:1 are both unmanageable past 21:00, and
    letting a good ratio override the clock would leave both open.
    """
    decision = evaluate_exit(
        side="buy", entry_price=1.1000, current_price=1.1010,
        stop_price=1.0950, now=when,
    )
    assert decision.action == ExitAction.CLOSE_ALL
    assert decision.act is True


def test_the_exit_decision_places_no_order():
    """It decides; the broker adapter acts.

    A module that computes a ratio in a scheduler thread has no account, no
    retry policy and no fail-closed gate. Calling its output a close is how a
    position ends up unmanaged while a log claims it was handled.
    """
    from quant_nanggroe.engine.risk import exit_manager

    source = inspect_source(exit_manager)
    for verb in ("place_order", "order_send", "close_position", "requests.post"):
        assert verb not in source, (
            f"exit_manager must not call {verb}; it advises, the adapter acts"
        )


def inspect_source(module) -> str:
    import inspect

    return inspect.getsource(module)