"""Negative controls for portfolio-level constraint checks (blueprint §8)."""

from __future__ import annotations

import pytest

from quant_nanggroe.risk.portfolio_constraints import (
    GROSS_EXPOSURE,
    LIQUIDITY,
    MISSING_EQUITY,
    NET_EXPOSURE,
    NO_CONSTRAINTS,
    STRATEGY_CONCENTRATION,
    SYMBOL_CONCENTRATION,
    PortfolioConstraintBreach,
    PortfolioConstraints,
    Position,
    assert_book,
    check_book,
)

LIMITS = PortfolioConstraints(
    gross_max=1.5,
    net_max_abs=1.0,
    per_symbol_max=0.5,
    per_strategy_max=0.5,
    liquidity_fraction_max=0.10,
)


def test_book_within_limits_has_no_violations():
    book = [Position("XAUUSD", "trend_a", 400.0), Position("EURUSD", "carry_b", 300.0)]
    report = check_book(book, equity=10_000.0, constraints=LIMITS)
    assert report.ok, report.codes()
    assert report.gross_fraction == pytest.approx(0.07)


def test_concentration_breach_reported():
    book = [Position("XAUUSD", "trend_a", 6_000.0)]
    report = check_book(book, equity=10_000.0, constraints=LIMITS)
    assert SYMBOL_CONCENTRATION in report.codes()
    assert report.symbol_fractions["XAUUSD"] == pytest.approx(0.6)


def test_breach_is_not_clamped():
    book = [Position("XAUUSD", "trend_a", 6_000.0)]
    report = check_book(book, equity=10_000.0, constraints=LIMITS)
    assert report.symbol_fractions["XAUUSD"] == pytest.approx(0.6)  # original size preserved
    violation = next(v for v in report.violations if v.code == SYMBOL_CONCENTRATION)
    assert violation.measured == pytest.approx(0.6)
    assert violation.limit == pytest.approx(0.5)


def test_strategy_concentration_across_symbols():
    book = [Position("XAUUSD", "mom", 3_000.0), Position("EURUSD", "mom", 3_000.0)]
    report = check_book(book, equity=10_000.0, constraints=LIMITS)
    assert STRATEGY_CONCENTRATION in report.codes()


def test_gross_exposure_breach():
    book = [Position("A", "s1", 8_000.0), Position("B", "s2", 8_000.0)]
    report = check_book(book, equity=10_000.0, constraints=LIMITS)
    assert GROSS_EXPOSURE in report.codes()


def test_net_exposure_breach_reports_signed_measure():
    book = [Position("A", "s1", 9_000.0), Position("B", "s2", 3_000.0), Position("C", "s3", -5_000.0)]
    limits = PortfolioConstraints(gross_max=5.0, net_max_abs=0.6, per_symbol_max=1.0, per_strategy_max=1.0)
    report = check_book(book, equity=10_000.0, constraints=limits)
    assert NET_EXPOSURE in report.codes()
    violation = next(v for v in report.violations if v.code == NET_EXPOSURE)
    assert violation.measured == pytest.approx(0.7)


def test_liquidity_participation_breach():
    book = [Position("XAUUSD", "s1", 500.0, liquidity=4_000.0)]
    report = check_book(book, equity=100_000.0, constraints=LIMITS)
    assert LIQUIDITY in report.codes()


def test_unmeasured_liquidity_is_not_silently_reported_ok():
    book = [Position("XAUUSD", "s1", 500.0, liquidity=0.0)]
    report = check_book(book, equity=100_000.0, constraints=LIMITS)
    assert LIQUIDITY in report.codes()


def test_missing_equity_fails_closed():
    report = check_book([Position("XAUUSD", "s1", 100.0)], equity=None, constraints=LIMITS)  # type: ignore[arg-type]
    assert MISSING_EQUITY in report.codes()


def test_no_constraints_is_a_violation():
    report = check_book([Position("XAUUSD", "s1", 100.0)], equity=10_000.0, constraints=None)
    assert NO_CONSTRAINTS in report.codes()


def test_assert_book_raises_with_full_report():
    with pytest.raises(PortfolioConstraintBreach) as excinfo:
        assert_book([Position("XAUUSD", "s1", 9_000.0)], equity=10_000.0, constraints=LIMITS)
    assert SYMBOL_CONCENTRATION in excinfo.value.report.codes()
