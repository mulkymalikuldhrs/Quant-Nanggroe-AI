
import importlib.util

import pytest

import quant_nanggroe.engine.risk.financepy_pricing as financepy_pricing

_FINANCEPY_INSTALLED = importlib.util.find_spec("financepy") is not None


@pytest.fixture
def financepy_unavailable(monkeypatch):
    monkeypatch.setattr(
        financepy_pricing,
        "_financepy_symbols",
        lambda: (_ for _ in ()).throw(
            financepy_pricing.FinancePyPricingError("FinancePy is not available.")
        ),
    )


def test_unavailable_financepy_raises(financepy_unavailable):
    with pytest.raises(financepy_pricing.FinancePyPricingError):
        financepy_pricing.european_option_price(100, 100, 1.0, 0.05, 0.0, 0.2)


def test_european_option_price_invalid_option_type(monkeypatch):
    monkeypatch.setattr(financepy_pricing, "_FINANCEPY_CACHE", {
        "loaded": True,
        "error": None,
        "OptionTypes": type("OptionTypes", (), {
            "EUROPEAN_CALL": type("EC", (), {"value": 1})(),
            "EUROPEAN_PUT": type("EP", (), {"value": -1})(),
        }),
        "G_SMALL": 1e-10,
        "bs_value": lambda *a, **k: 0.0,
    })
    with pytest.raises(financepy_pricing.FinancePyPricingError):
        financepy_pricing.european_option_price(
            100, 100, 1.0, 0.05, 0.0, 0.2, option_type="invalid"
        )


def test_european_option_price_at_expiry(financepy_unavailable):
    # Expiry shortcut must not require FinancePy at all.
    price = financepy_pricing.european_option_price(
        110, 100, 0.0, 0.05, 0.0, 0.2, option_type="call"
    )
    assert price == pytest.approx(10.0)


@pytest.mark.skipif(
    not _FINANCEPY_INSTALLED,
    reason="FinancePy not installed",
)
def test_european_option_price_with_financepy():
    financepy_pricing._FINANCEPY_CACHE.clear()
    price = financepy_pricing.european_option_price(
        100, 100, 1.0, 0.05, 0.0, 0.2, option_type="call"
    )
    assert isinstance(price, float)
    assert price > 0.0


@pytest.mark.skipif(
    not _FINANCEPY_INSTALLED,
    reason="FinancePy not installed",
)
def test_implied_volatility_roundtrip():
    financepy_pricing._FINANCEPY_CACHE.clear()
    market_price = financepy_pricing.european_option_price(
        100, 100, 1.0, 0.05, 0.0, 0.25, option_type="call"
    )
    iv = financepy_pricing.implied_volatility(
        100, 100, 1.0, 0.05, 0.0, market_price, option_type="call"
    )
    assert iv == pytest.approx(0.25, rel=1e-3)
