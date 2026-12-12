"""CME FedWatch calculator tests — verified against CME worked example (Sep 2022).

Sources: CME Group, "Understanding the CME Group FedWatch Tool Methodology"
  (Arthur Lobao, 23 Jan 2025). Figures: ZQU2=97.4475, ZQV2=96.94.
"""
from __future__ import annotations

from datetime import date

import pytest

from quant_nanggroe.engine.macro.fedwatch import (
    DEFAULT_MEETINGS,
    FOMC_2026,
    FedWatchCalculator,
    FedWatchSnapshot,
    _needed_months,
    _validate_prices,
    get_fedwatch_summary,
    month_key,
    parse_month,
    probs_from_delta,
)


def test_sep_2022_worked_example():
    """CME article: ZQU2=97.4475, ZQV2=96.94, FOMC decision Sep 21 2022."""
    meetings = [date(2022, 9, 21), date(2022, 11, 3)]
    calc = FedWatchCalculator(meetings=meetings)
    # Oct 2022 non-FOMC anchor: avg = 100 - 96.94 = 3.06
    # Sep FOMC: end[Sep] = avg[Oct] = 3.06
    # start[Sep] = (avg[Sep]*30 - 9*3.06) / 21 = (2.5525*30 - 27.54) / 21 = (76.575 - 27.54) / 21 = 49.035 / 21 = 2.335
    # delta = 3.06 - 2.335 = 0.725 -> 72.5bp -> {50: 0.1, 75: 0.9}
    # Nov FOMC: start[Nov] = avg[Oct] = 3.06 (forward from anchor)
    # end[Nov] = (avg[Nov]*30 - 3*3.06) / 27 = (3.5517825*30 - 9.18) / 27 = (106.553475 - 9.18) / 27 = 97.373475 / 27 = 3.606425
    # delta = 3.606425 - 3.06 = 0.546425 -> 54.64bp -> {50: 0.8143, 75: 0.1857}
    prices = {"2022-09": 97.4475, "2022-10": 96.94, "2022-11": 96.4482175}
    snap = calc.calculate(prices, as_of=date(2022, 9, 1))
    assert snap is not None
    assert len(snap.meetings) == 2

    sep = snap.meetings[0]
    assert abs(sep.effr_start - 2.3350) < 1e-9
    assert abs(sep.effr_end - 3.06) < 1e-9
    assert abs(sep.expected_bp - 72.5) < 0.1
    assert abs(sep.probs[50] - 0.1) < 1e-9
    assert abs(sep.probs[75] - 0.9) < 1e-9

    nov = snap.meetings[1]
    assert abs(nov.effr_start - 3.06) < 1e-9
    assert abs(nov.effr_end - 3.606425) < 1e-6
    assert abs(nov.probs[50] - 0.8143) < 1e-4
    assert abs(nov.probs[75] - 0.1857) < 1e-4

    # Cumulative tree builds sequentially: after both meetings, cumulative = tree product
    # {100: 0.1*0.8143, 125: 0.9*0.8143+0.1*0.1857, 150: 0.9*0.1857}
    assert abs(nov.cumulative[100] - 0.08143) < 1e-4
    assert abs(nov.cumulative[125] - 0.75144) < 1e-4
    assert abs(nov.cumulative[150] - 0.16713) < 1e-4
    # Round to article display precision
    assert round(nov.cumulative[100], 3) == 0.081
    assert round(nov.cumulative[125], 3) == 0.751
    assert round(nov.cumulative[150], 3) == 0.167


def test_probs_delta_edge_cases():
    # No change
    assert probs_from_delta(0.0) == {0: 1.0}
    # Small hike < 25bp
    p = probs_from_delta(0.1)
    assert abs(p[0] - 0.6) < 1e-9
    assert abs(p[25] - 0.4) < 1e-9
    # Small cut < 25bp
    p = probs_from_delta(-0.1)
    assert abs(p[0] - 0.6) < 1e-9
    assert abs(p[-25] - 0.4) < 1e-9
    # Exact 25bp hike
    p = probs_from_delta(0.25)
    assert abs(p[25] - 1.0) < 1e-9
    # Exact 25bp cut
    p = probs_from_delta(-0.25)
    assert abs(p[-25] - 1.0) < 1e-9
    # Large hike 75bp
    p = probs_from_delta(0.75)
    assert abs(p[75] - 1.0) < 1e-9


def test_fail_closed_empty_prices():
    calc = FedWatchCalculator()
    assert calc.calculate({}, as_of=date(2026, 9, 23)) is None


def test_fail_closed_invalid_prices():
    calc = FedWatchCalculator()
    # Out of bounds price
    assert calc.calculate({"2026-10": 50.0}, as_of=date(2026, 9, 23)) is None
    # Invalid month key
    assert calc.calculate({"2026-13": 96.0}, as_of=date(2026, 9, 23)) is None
    # All invalid
    assert calc.calculate({"bad": 96.0, "2026-10": 96.0, "2026-11": 150.0}, as_of=date(2026, 9, 23)) is None


def test_fomc_2026_dates_verified():
    """Federalreserve.gov: 8 decision days in 2026 (day 2 of meeting)."""
    assert len(FOMC_2026) == 8
    assert FOMC_2026[0] == date(2026, 1, 28)
    assert FOMC_2026[1] == date(2026, 3, 18)
    assert FOMC_2026[2] == date(2026, 4, 29)
    assert FOMC_2026[3] == date(2026, 6, 17)
    assert FOMC_2026[4] == date(2026, 7, 29)
    assert FOMC_2026[5] == date(2026, 9, 16)
    assert FOMC_2026[6] == date(2026, 10, 28)
    assert FOMC_2026[7] == date(2026, 12, 9)
    assert len(DEFAULT_MEETINGS) == 9  # 8 + Jan 2027


def test_validate_prices_filters():
    raw = {"2026-10": 96.5, "2026-11": 96.0, "bad": 96.0, "2026-13": 96.0, "2026-12": 150.0}
    out = _validate_prices(raw)
    assert (2026, 10) in out
    assert (2026, 11) in out
    assert (2026, 12) not in out  # 150 out of bounds
    assert len(out) == 2


def test_month_helpers():
    assert month_key(2026, 10) == "2026-10"
    assert parse_month("2026-10") == (2026, 10)
    assert parse_month("bad") is None
    assert parse_month("2026-13") is None


def test_needed_months():
    months = _needed_months(date(2026, 9, 23), n_meetings=4)
    # From Aug 2026 (as_of-1) through Feb 2027 (last future meeting+1 = Jan 2027 +1)
    # Future meetings from 2026-09-23: Oct 28, Dec 9, Jan 27 2027 (only 3 left in 2026+1)
    assert (2026, 8) in months
    assert (2026, 9) in months
    assert (2026, 10) in months
    assert (2026, 11) in months
    assert (2026, 12) in months
    assert (2027, 1) in months
    assert (2027, 2) in months  # hi = last meeting month + 1
    assert len(months) == 7


def test_summary_fail_closed_no_prices(monkeypatch):
    """get_fedwatch_summary returns None when snapshot unavailable."""
    monkeypatch.setattr(
        "quant_nanggroe.engine.macro.fedwatch.get_snapshot",
        lambda *a, **k: None,
    )
    assert get_fedwatch_summary("EURUSD") is None


def test_snapshot_next_meeting():
    snap = FedWatchSnapshot(
        generated_at="2026-09-23T00:00:00+00:00",
        anchor_month="2026-11",
        meetings=[],
        prices_used={},
    )
    assert snap.next_meeting is None
    # Add meetings past/future
    from quant_nanggroe.engine.macro.fedwatch import MeetingOutcome

    past = MeetingOutcome(
        meeting=date(2026, 9, 16),
        effr_start=4.0,
        effr_end=4.0,
        expected_bp=0.0,
        probs={0: 1.0},
    )
    future = MeetingOutcome(
        meeting=date(2026, 10, 28),
        effr_start=4.0,
        effr_end=4.25,
        expected_bp=25.0,
        probs={25: 1.0},
    )
    snap.meetings = [past, future]
    assert snap.next_meeting == future
