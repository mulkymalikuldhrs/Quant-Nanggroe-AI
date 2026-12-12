"""End-to-end tests for the FinancePy lazy-import path.

FinancePy is NOT installed in this environment. These tests prove the
lazy `_FINANCEPY_CACHE` / `_financepy_symbols()` mechanism works by
priming the SAME internal cache dict the require function returns,
with recording fakes for every `bs_*` callable, then driving the real
public functions (`compute_greeks`, `european_option_price`,
`american_option_price`, `implied_volatility`) end-to-end.

Because the public functions read callables from the cache dict
(e.g. `syms["bs_delta"](...)`), the primed cache drives the real code
path exactly as the real import would.
"""

from __future__ import annotations

from typing import Any

import pytest

import quant_nanggroe.engine.risk.financepy_greeks as greeks_mod
import quant_nanggroe.engine.risk.financepy_pricing as pricing_mod

S, K, T, R, Q, V = 100.0, 100.0, 1.0, 0.05, 0.0, 0.2


class _FakeOptionType:
    def __init__(self, value: int) -> None:
        self.value = value


class _FakeOptionTypes:
    EUROPEAN_CALL = _FakeOptionType(1)
    EUROPEAN_PUT = _FakeOptionType(-1)


class _RecordingFake:
    """Callable that records its positional args and returns a fixed value."""

    def __init__(self, ret: float = 0.42) -> None:
        self.ret = ret
        self.calls: list[tuple[Any, ...]] = []

    def __call__(self, *args: Any) -> float:
        self.calls.append(args)
        return self.ret


@pytest.fixture
def greeks_fakes(monkeypatch):
    """Prime the greeks module's real cache with recording fakes."""
    fake_delta = _RecordingFake(0.5)
    fake_gamma = _RecordingFake(0.02)
    fake_vega = _RecordingFake(0.25)
    fake_theta = _RecordingFake(-0.01)
    fake_rho = _RecordingFake(0.1)
    monkeypatch.setattr(
        greeks_mod,
        "_FINANCEPY_CACHE",
        {
            "loaded": True,
            "error": None,
            "bs_delta": fake_delta,
            "bs_gamma": fake_gamma,
            "bs_vega": fake_vega,
            "bs_theta": fake_theta,
            "bs_rho": fake_rho,
            "OptionTypes": _FakeOptionTypes,
            "G_SMALL": 1e-10,
        },
    )
    return {
        "delta": fake_delta,
        "gamma": fake_gamma,
        "vega": fake_vega,
        "theta": fake_theta,
        "rho": fake_rho,
    }


@pytest.fixture
def pricing_fakes(monkeypatch):
    """Prime the pricing module's real cache with recording fakes."""
    fake_bs_value = _RecordingFake(10.5)
    fake_implied_vol = _RecordingFake(0.25)
    fake_baw = _RecordingFake(11.0)
    monkeypatch.setattr(
        pricing_mod,
        "_FINANCEPY_CACHE",
        {
            "loaded": True,
            "error": None,
            "bs_value": fake_bs_value,
            "bs_implied_volatility": fake_implied_vol,
            "baw_value": fake_baw,
            "OptionTypes": _FakeOptionTypes,
            "G_SMALL": 1e-10,
        },
    )
    return {
        "bs_value": fake_bs_value,
        "bs_implied_volatility": fake_implied_vol,
        "baw_value": fake_baw,
    }


# ───────────────────────── greeks lazy path ─────────────────────────


def test_greeks_lazy_path_call(greeks_fakes):
    result = greeks_mod.compute_greeks(S, K, T, R, Q, V, "call")

    assert set(result) == {"delta", "gamma", "vega", "theta", "rho"}
    assert result == {
        "delta": 0.5,
        "gamma": 0.02,
        "vega": 0.25,
        "theta": -0.01,
        "rho": 0.1,
    }

    # All five fakes invoked exactly once, with spot/tenor/strike passed through.
    for fake in greeks_fakes.values():
        assert len(fake.calls) == 1, f"fake not invoked: {fake}"
        args = fake.calls[0]
        assert args[0] == S
        assert args[1] == T  # tenor passed through (T > G_SMALL)
        assert args[2] == K
        assert args[3] == R
        assert args[4] == Q
        assert args[5] == V  # vol passed through (V > G_SMALL)
        assert args[6] == _FakeOptionTypes.EUROPEAN_CALL.value


def test_greeks_lazy_path_put(greeks_fakes):
    result = greeks_mod.compute_greeks(S, K, T, R, Q, V, "put")

    assert set(result) == {"delta", "gamma", "vega", "theta", "rho"}

    for fake in greeks_fakes.values():
        assert len(fake.calls) == 1
        assert fake.calls[0][6] == _FakeOptionTypes.EUROPEAN_PUT.value


def test_greeks_lazy_path_tracks_multiple_calls(greeks_fakes):
    greeks_mod.compute_greeks(S, K, T, R, Q, V, "call")
    greeks_mod.compute_greeks(S, K, T, R, Q, V, "put")
    for fake in greeks_fakes.values():
        assert len(fake.calls) == 2


# ──────────────────────── pricing lazy path ─────────────────────────


def test_european_price_lazy_path(pricing_fakes):
    price = pricing_mod.european_option_price(S, K, T, R, Q, V, "call")

    assert price == pytest.approx(10.5)
    fake = pricing_fakes["bs_value"]
    assert len(fake.calls) == 1
    args = fake.calls[0]
    assert args[0] == S
    assert args[1] == T
    assert args[2] == K
    assert args[3] == R
    assert args[4] == Q
    assert args[5] == V
    assert args[6] == _FakeOptionTypes.EUROPEAN_CALL.value


def test_implied_volatility_lazy_path(pricing_fakes):
    iv = pricing_mod.implied_volatility(S, K, T, R, Q, 10.5, "put")

    assert iv == pytest.approx(0.25)
    fake = pricing_fakes["bs_implied_volatility"]
    assert len(fake.calls) == 1
    args = fake.calls[0]
    assert args[0] == S
    assert args[1] == T
    assert args[2] == K
    assert args[3] == R
    assert args[4] == Q
    assert args[5] == 10.5  # market price passed through
    assert args[6] == _FakeOptionTypes.EUROPEAN_PUT.value


def test_american_price_lazy_path(pricing_fakes):
    price = pricing_mod.american_option_price(S, K, T, R, Q, V, "call")

    assert price == pytest.approx(11.0)
    fake = pricing_fakes["baw_value"]
    assert len(fake.calls) == 1
    args = fake.calls[0]
    assert args[0] == S
    assert args[1] == T
    assert args[2] == K
    assert args[3] == R
    assert args[4] == Q
    assert args[5] == V
    assert args[6] == _FakeOptionTypes.EUROPEAN_CALL.value


def test_american_price_lazy_path_put(pricing_fakes):
    pricing_mod.american_option_price(S, K, T, R, Q, V, "put")
    fake = pricing_fakes["baw_value"]
    assert len(fake.calls) == 1
    assert fake.calls[0][6] == _FakeOptionTypes.EUROPEAN_PUT.value


def test_pricing_lazy_path_reuses_primed_cache(pricing_fakes):
    # Two sequential calls must both resolve through the primed cache,
    # proving the require function returns the same primed dict.
    pricing_mod.european_option_price(S, K, T, R, Q, V)
    pricing_mod.european_option_price(S, K, T, R, Q, V)
    assert len(pricing_fakes["bs_value"].calls) == 2
