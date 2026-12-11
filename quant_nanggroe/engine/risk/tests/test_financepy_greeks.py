
import importlib.util

import pytest

import quant_nanggroe.engine.risk.financepy_greeks as financepy_greeks

_FINANCEPY_INSTALLED = importlib.util.find_spec("financepy") is not None


@pytest.fixture
def financepy_unavailable(monkeypatch):
    monkeypatch.setattr(
        financepy_greeks,
        "_financepy_symbols",
        lambda: (_ for _ in ()).throw(
            financepy_greeks.FinancePyGreeksError("FinancePy is not available.")
        ),
    )


def test_unavailable_financepy_raises(financepy_unavailable):
    with pytest.raises(financepy_greeks.FinancePyGreeksError):
        financepy_greeks.compute_greeks(100, 100, 1.0, 0.05, 0.0, 0.2)


def test_compute_greeks_invalid_option_type(monkeypatch):
    monkeypatch.setattr(financepy_greeks, "_FINANCEPY_CACHE", {
        "loaded": True,
        "error": None,
        "OptionTypes": type("OptionTypes", (), {
            "EUROPEAN_CALL": type("EC", (), {"value": 1})(),
            "EUROPEAN_PUT": type("EP", (), {"value": -1})(),
        }),
        "G_SMALL": 1e-10,
        "bs_delta": lambda *a, **k: 0.0,
        "bs_gamma": lambda *a, **k: 0.0,
        "bs_vega": lambda *a, **k: 0.0,
        "bs_theta": lambda *a, **k: 0.0,
        "bs_rho": lambda *a, **k: 0.0,
    })
    with pytest.raises(financepy_greeks.FinancePyGreeksError):
        financepy_greeks.compute_greeks(
            100, 100, 1.0, 0.05, 0.0, 0.2, option_type="invalid"
        )


def test_compute_greeks_shape(financepy_unavailable):
    # Expiry shortcut must not require FinancePy at all.
    result = financepy_greeks.compute_greeks(100, 100, 0.0, 0.05, 0.0, 0.2)
    assert set(result) == {"delta", "gamma", "vega", "theta", "rho"}


@pytest.mark.skipif(
    not _FINANCEPY_INSTALLED,
    reason="FinancePy not installed",
)
def test_compute_greeks_with_financepy():
    financepy_greeks._FINANCEPY_CACHE.clear()
    greeks = financepy_greeks.compute_greeks(100, 100, 1.0, 0.05, 0.0, 0.2)
    assert set(greeks) == {"delta", "gamma", "vega", "theta", "rho"}
    for name, value in greeks.items():
        assert isinstance(value, float), f"{name} should be float"
        assert value == value, f"{name} should not be NaN"
    assert 0.0 < greeks["delta"] < 1.0
    assert greeks["gamma"] > 0.0
    assert greeks["vega"] > 0.0


@pytest.mark.skipif(
    not _FINANCEPY_INSTALLED,
    reason="FinancePy not installed",
)
def test_put_greeks():
    financepy_greeks._FINANCEPY_CACHE.clear()
    greeks = financepy_greeks.compute_greeks(
        100, 100, 1.0, 0.05, 0.0, 0.2, option_type="put"
    )
    assert -1.0 < greeks["delta"] < 0.0
    assert greeks["gamma"] > 0.0
