"""Tests for ``quant_nanggroe.engine.pricing.financepy_pricer``.

These tests exercise the adapter boundary. FinancePy itself is an
optional dependency and is GPL-3.0 licensed; tests do not import it
unless the real package is installed.
"""

from __future__ import annotations

import importlib.util

import pytest

from quant_nanggroe.engine.pricing.financepy_pricer import (
    FinancepyPricer,
    FinancepyPricerError,
)

FINANCEPY_AVAILABLE = importlib.util.find_spec("financepy") is not None


def test_financepy_pricer_exposes_static_methods():
    assert callable(FinancepyPricer.price_vanilla)
    assert callable(FinancepyPricer.price_fixed_income)
    assert callable(FinancepyPricer.price_fx)


def test_financepy_pricer_fails_closed_when_dependency_missing():
    if FINANCEPY_AVAILABLE:
        pytest.skip("FinancePy installed; dependency-gate path not reachable.")
    with pytest.raises(FinancepyPricerError):
        FinancepyPricer.price_vanilla(
            option_type="call",
            strike=100.0,
            expiry="2026-01-01",
            valuation_date="2025-01-01",
        )
    with pytest.raises(FinancepyPricerError):
        FinancepyPricer.price_fixed_income(
            valuation_date="2025-01-01",
            maturity="2030-01-01",
            coupon=0.05,
        )
    with pytest.raises(FinancepyPricerError):
        FinancepyPricer.price_fx(
            spot=1.1,
            domestic_rate=0.01,
            foreign_rate=0.02,
            expiry="2026-01-01",
            valuation_date="2025-01-01",
        )
